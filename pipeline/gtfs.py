"""GTFSの読み込み、代表平日の決定、停留所の統合、乗車できる便数。"""
import datetime as dt
import zipfile
from collections import Counter

import geopandas as gpd
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
TABLES = ["feed_info", "stops", "trips", "stop_times", "calendar", "calendar_dates"]


def read_feed(path):
    with zipfile.ZipFile(path) as z:
        return {t: pd.read_csv(z.open(f"{t}.txt"), dtype=str, encoding="utf-8-sig") for t in TABLES}


def _date(s):
    return dt.datetime.strptime(s, "%Y%m%d").date()


def validity(feed):
    i = feed["feed_info"].iloc[0]
    return _date(i["feed_start_date"]), _date(i["feed_end_date"])


def active_services(calendar, calendar_dates, day):
    """その日に運行する service_id。calendar に calendar_dates の追加(1)・削除(2)を反映する。"""
    key = day.strftime("%Y%m%d")
    c = calendar[(calendar["start_date"] <= key) & (calendar["end_date"] >= key) & (calendar[DAYS[day.weekday()]] == "1")]
    x = calendar_dates[calendar_dates["date"] == key]
    added = set(x.loc[x["exception_type"] == "1", "service_id"])
    removed = set(x.loc[x["exception_type"] == "2", "service_id"])
    return (set(c["service_id"]) | added) - removed


def active_trips(feed, day):
    s = active_services(feed["calendar"], feed["calendar_dates"], day)
    return set(feed["trips"].loc[feed["trips"]["service_id"].isin(s), "trip_id"])


def representative_weekday(feeds, start, end):
    """期間内の月〜金で、運行する便の組合せが最も多い日の最初の日。(日付, 同じ組合せの日数, 平日数)"""
    days = [start + dt.timedelta(i) for i in range((end - start).days + 1)]
    days = [d for d in days if d.weekday() < 5]
    pattern = {d: tuple(frozenset(active_trips(f, d)) for f in feeds) for d in days}
    best, n = Counter(pattern.values()).most_common(1)[0]
    return next(d for d in days if pattern[d] == best), n, len(days)


def boardable(stop_times, trips):
    """乗車できる (便, 停留所) の組。降車専用（pickup_type=1）は除き、同じ便は1回だけ数える。"""
    s = stop_times[stop_times["trip_id"].isin(trips) & (stop_times["pickup_type"].fillna("0") != "1")]
    return s[["trip_id", "stop_id"]].drop_duplicates()


def group_stops(stops, distance_m, merge=True):
    """同名かつ distance_m 以内の停留所に同じ番号を付ける。stops は平面直角座標（m）。"""
    n = len(stops)
    if not merge:
        return list(range(n))
    names = stops["stop_name"].tolist()
    pairs = cKDTree(list(zip(stops.geometry.x, stops.geometry.y))).query_pairs(distance_m)
    pairs = [(i, j) for i, j in pairs if names[i] == names[j]]
    i, j = zip(*pairs) if pairs else ((), ())
    return connected_components(coo_matrix(([1] * len(pairs), (i, j)), shape=(n, n)), directed=False)[1].tolist()


def load_gtfs(cfg, paths, city):
    """(停留所, 停留所グループ, 記録用の情報) を返す。座標は EPSG:4326。"""
    crs = cfg["region"]["projected_crs"]
    feeds = {k: read_feed(p) for k, p in paths.items()}
    spans = {k: validity(f) for k, f in feeds.items()}
    start, end = max(s for s, _ in spans.values()), min(e for _, e in spans.values())
    day = dt.date.fromisoformat(cfg["gtfs"]["representative_weekday"])
    if not start <= day <= end:
        raise ValueError(f"代表日 {day} がGTFSの共通の有効期間（{start}〜{end}）の外です")
    typical, n_same, n_all = representative_weekday(list(feeds.values()), start, end)
    is_typical = all(active_trips(f, day) == active_trips(f, typical) for f in feeds.values())

    stops, rides = [], []
    for k, f in feeds.items():
        s = f["stops"]
        s = s[s["location_type"].fillna("0") == "0"].copy()
        s["feed"], s["stop_uid"] = k, k + ":" + s["stop_id"]
        stops.append(s)
        r = boardable(f["stop_times"], active_trips(f, day))
        rides.append(pd.DataFrame({"trip": k + ":" + r["trip_id"], "stop_uid": k + ":" + r["stop_id"]}))
    s = pd.concat(stops, ignore_index=True)
    rides = pd.concat(rides, ignore_index=True)

    s = gpd.GeoDataFrame(
        s[["stop_uid", "feed", "stop_id", "stop_name"]],
        geometry=gpd.points_from_xy(s["stop_lon"].astype(float), s["stop_lat"].astype(float)),  # 経度, 緯度の順
        crs=4326,
    ).to_crs(crs)
    s["group_id"] = group_stops(s, cfg["gtfs"]["merge_distance_m"], cfg["gtfs"]["merge_stops"])
    s["trips_weekday"] = s["stop_uid"].map(rides["stop_uid"].value_counts()).fillna(0).astype(int)

    s["in_city"] = s.within(city)

    # 同じ便がグループ内の複数の停留所に停まっても1便と数える
    r = rides.merge(s[["stop_uid", "group_id"]], on="stop_uid")
    s["x"], s["y"] = s.geometry.x, s.geometry.y
    g = s.groupby("group_id").agg(
        stop_name=("stop_name", "first"), n_stops=("stop_uid", "size"),
        feeds=("feed", lambda v: ",".join(sorted(set(v)))), x=("x", "mean"), y=("y", "mean"), in_city=("in_city", "any"),
    )
    g["trips_weekday"] = r.groupby("group_id")["trip"].nunique().reindex(g.index).fillna(0).astype(int)
    g = gpd.GeoDataFrame(g.drop(columns=["x", "y"]), geometry=gpd.points_from_xy(g.x, g.y), crs=crs).reset_index()

    info = {
        "feeds": [
            {"id": k, "file": paths[k].name, "start": a.isoformat(), "end": b.isoformat(),
             "version": feeds[k]["feed_info"].iloc[0]["feed_version"]}
            for k, (a, b) in spans.items()
        ],
        "representative_weekday": day.isoformat(),
        "is_most_common_pattern": is_typical,
        "weekdays_with_most_common_pattern": n_same,
        "weekdays_in_period": n_all,
        "trips_on_that_day": {k: len(active_trips(f, day)) for k, f in feeds.items()},
    }
    return s.drop(columns=["x", "y"]).to_crs(4326), g.to_crs(4326), info
