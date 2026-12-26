"""行きにくさが重なる地区（クラスタ）の集計と、文章で使う数字の一覧（facts.json）。

地区 = 「徒歩のみで閾値超」かつ「最寄りのバス停まで直線で一定距離超」のメッシュが、辺または角で接するまとまり。
"""
import geopandas as gpd
import numpy as np
import osmnx as ox
import shapely
import yaml
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .config import INTERIM, RAW, ROOT

PLACES = "places"


def build_places(area, crs):
    """OSMの地名（大字にあたる quarter と、集落の hamlet）。地区の名前を付けるために使う。"""
    ox.settings.cache_folder = RAW / "osm_cache"
    poly = gpd.GeoSeries([area], crs=crs).to_crs(4326).iloc[0]
    g = ox.features_from_polygon(poly, {"place": ["quarter", "hamlet"]}).to_crs(crs)
    g = g[g["name"].notna()].reset_index()
    g["geometry"] = g.representative_point()
    g = g.sort_values(["name", "place", "id"])[["name", "place", "geometry"]].to_crs(4326)
    g.to_file(INTERIM / f"{PLACES}.geojson", driver="GeoJSON")


def label(mesh, limit_min, radius_m):
    """条件に合うメッシュに、つながりごとの番号（0〜）を付ける。合わないものは -1。mesh は平面直角座標。"""
    out = np.full(len(mesh), -1)
    hit = np.flatnonzero((mesh["walk_only_min_to_hospital"] > limit_min) & (mesh["bus_stop_straight_m"] > radius_m))
    if len(hit) == 0:
        return out
    c = mesh.geometry.iloc[hit].centroid
    # 500mメッシュは縦横が約460〜580m。斜め隣は約740m、1つ飛ばしは900m以上離れる
    i, j = cKDTree(np.column_stack([c.x, c.y])).query_pairs(850, output_type="ndarray").T
    near = coo_matrix((np.ones(len(i)), (i, j)), shape=(len(hit),) * 2)
    out[hit] = connected_components(near, directed=False)[1]
    return out


def _nearest_name(places, point):
    return places.loc[places.distance(point).idxmin(), "name"]


def city_area(cfg, m):
    """各メッシュ（重心）が、市の5地区のどれに入るか。境界の外に出た重心は、最も近い地区に入れる。"""
    areas = gpd.read_file(INTERIM / "city_areas.geojson").to_crs(m.crs)
    points = gpd.GeoDataFrame(geometry=m.geometry.centroid, crs=m.crs)
    j = gpd.sjoin_nearest(points, areas)
    return j[~j.index.duplicated()]["city_area"].reindex(m.index).to_numpy()


def best_single_stop(g, candidates, radius_m):
    """試算：車も通れる道の上に停留所を1か所足したとき、直線の圏内に入る65歳以上人口の最大値（メッシュの重心で数える）。"""
    c = g.geometry.centroid
    p = candidates[shapely.contains_xy(g.union_all(), candidates)]
    inside = cKDTree(np.column_stack([c.x, c.y])).query_ball_point(p, radius_m)
    pop = g["pop_65plus"].to_numpy()
    return max((float(pop[i].sum()) for i in inside), default=0.0)


def district_facts(cfg, metrics, road_points):
    """(地区ごとの集計の一覧, 全体の集計, メッシュごとの地区記号)。65歳以上人口の多い順に A, B, C … と呼ぶ。"""
    crs = cfg["region"]["projected_crs"]
    m = metrics.to_crs(crs).reset_index(drop=True)
    places = gpd.read_file(INTERIM / f"{PLACES}.geojson").to_crs(crs)
    m["k"] = label(m, cfg["threshold_min"], cfg["bus_service"]["stop_radius_m"])
    m["city_area"] = city_area(cfg, m)
    med = gpd.read_file(INTERIM / "medical.geojson").to_crs(crs)
    welfare = med[med["excluded_reason"] == "福祉施設内"]
    hit = m[m["k"] >= 0]
    order = hit.groupby("k")["pop_65plus"].sum().sort_values(ascending=False)
    total = m["pop_65plus"].sum()
    rows, ids = [], {}
    for i, k in enumerate(order.index[: cfg["districts"]["cards"]]):
        g = hit[hit["k"] == k]
        w, c = g["pop_65plus"], g.geometry.centroid
        mean = lambda col: float((g[col] * w).sum() / w.sum())
        middle = gpd.points_from_xy([(c.x * w).sum() / w.sum()], [(c.y * w).sum() / w.sum()])[0]
        name = _nearest_name(places, middle)
        around = [_nearest_name(places, c[j]) for j in w.sort_values(ascending=False).index]
        ids[k] = chr(65 + i)
        o = g[~g["city_area"].isin(cfg["region"]["demand_taxi_areas"])]
        stops = g.groupby("nearest_bus_stop")["pop_65plus"].sum().sort_values(ascending=False)
        main = g[g["nearest_bus_stop"] == stops.index[0]].iloc[0]
        rows.append({
            "id": ids[k], "name": f"{name}付近", "main_places": [p for p in dict.fromkeys(around) if p != name][:4],
            "meshes": len(g), "pop_65plus": round(float(w.sum())), "pop_total": round(float(g["pop_total"].sum())),
            "share_of_city_65plus": round(float(w.sum() / total), 3),
            "car_mean_min": round(mean("car_min_to_hospital"), 1),
            "walk_only_mean_min": round(mean("walk_only_min_to_hospital"), 1),
            "walk_only_max_min": round(float(g["walk_only_min_to_hospital"].max()), 1),
            "bus_stop_walk_mean_min": round(mean("nearest_bus_stop_walk_min"), 1),
            "bus_stop_walk_nearest_min": round(float(g["nearest_bus_stop_walk_min"].min()), 1),
            "bus_stop_walk_nearest_about_min": round(float(g["nearest_bus_stop_walk_min"].min())),
            "trial_one_stop_pop_65plus": round(best_single_stop(g, road_points, cfg["bus_service"]["stop_radius_m"])),
            "bus_stop_straight_nearest_km": round(float(g["bus_stop_straight_m"].min()) / 1000, 1),
            "city_areas": {a: {"meshes": len(x), "pop_65plus": round(float(x["pop_65plus"].sum()))} for a, x in g.groupby("city_area")},
            "outside_demand_taxi_area": {"meshes": len(o), "pop_65plus": round(float(o["pop_65plus"].sum()))},
            "welfare_facilities": list(welfare.loc[welfare.within(g.union_all()), "name"]),
            "main_bus_stop": stops.index[0], "main_bus_stop_trips": int(main["bus_trips_per_weekday"]),
            "trips_lowest": int(g["bus_trips_per_weekday"].min()), "trips_highest": int(g["bus_trips_per_weekday"].max()),
            "pop_65plus_near_stop": round(float(w[g["bus_stop_straight_m"] <= cfg["bus_service"]["stop_radius_m"]].sum())),
            "low_confidence_meshes": int(g["low_confidence"].sum()),
        })
    covered = sum(r["pop_65plus"] for r in rows)
    whole = {"clusters": len(order), "meshes": len(hit), "pop_65plus": round(float(hit["pop_65plus"].sum())),
             "share_of_city_65plus": round(float(hit["pop_65plus"].sum() / total), 3),
             "cards_pop_65plus": covered}
    return rows, whole, m["k"].map(ids).fillna("").to_numpy()


def method_facts(cfg):
    """文章に出てくる条件の数字。設定ファイルから作る。"""
    a, b, v = cfg["access"], cfg["bus_service"], cfg["walk_speed_m_per_min"]
    lo, hi = b["min_trips"]
    return {
        "mesh": "500m",
        "walk_speed": f"分速{v['elderly']}m",
        "walk_speed_general": f"{v['general']}m",  # いまの文章では使っていない（データ凍結のため残す）
        "trial": "1か所",
        "threshold": f"{cfg['threshold_min']}分",
        "bands": [f"{x}分" for x in (0, *a["time_bands_min"], *a["map_bands_min"])],
        "stop_radius": f"{b['stop_radius_m']}m",
        "stop_sizes": [f"{lo - 1}便", f"{lo}〜{hi - 1}便", f"{hi}便"],
        "snap_step": f"{a['snap_step_m']}m",
        "service_road_speed": f"時速{a['service_road_kmh']}km",
        "low_confidence": f"{a['low_confidence_snap_m']}m",
        "buffer": f"{cfg['region']['buffer_m'] // 1000}km",
        "small_population": "5人",  # 地図でこれ未満の人数は「5人未満」と表示する
        "gap_basis": "1分",
        "representative_weekday": cfg["gtfs"]["representative_weekday"],
        "spot_check": "10地点",
        "cards": f"{cfg['districts']['cards']}地区",
    }


def build_facts(cfg, metrics, road_points):
    rows, whole, ids = district_facts(cfg, metrics, road_points)
    external = yaml.safe_load((ROOT / "config" / "external_facts.yaml").read_text(encoding="utf-8"))
    return {
        "note": "提案カード・README・画面の文章で使ってよい数字の一覧。地区の名前は、OSMの最寄りの地名による目安。平均は65歳以上人口で重み付け",
        "all_districts": whole, "districts": rows, "method": method_facts(cfg), "external": external,
    }, ids
