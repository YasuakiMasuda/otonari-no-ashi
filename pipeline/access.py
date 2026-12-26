"""病院・バス停までの所要時間と、市全体の集計。"""
import json
import re
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .config import INTERIM, PROCESSED, PUBLIC
from .districts import build_facts
from .roads import Roads


def walk_minutes(path_m, snap_m, speed):
    """道のり + 紐づけの直線距離 → 分。"""
    return (path_m + snap_m) / speed


def pop_by_band(minutes, pop, bands):
    """所要時間の階級別人口。境界の値は短いほうの階級に入れる（10分ちょうどは〜10分）。"""
    edges = [-np.inf, *bands, np.inf]
    labels = [f"{a}-{b}" for a, b in zip([0, *bands], bands)] + [f"{bands[-1]}+"]
    s = pop.groupby(pd.cut(minutes, edges, labels=labels), observed=False).sum()
    return {k: float(v) for k, v in s.items()}


def weighted_mean(values, weights):
    total = weights.sum()
    return float((values * weights).sum() / total) if total > 0 else None


def load_roads(cfg):
    """(車, 徒歩) の道路網。"""
    crs, step = cfg["region"]["projected_crs"], cfg["access"]["snap_step_m"]
    with ProcessPoolExecutor(2) as ex:
        return tuple(ex.map(Roads.load, ("drive", "walk"), (crs, crs), (step, step)))


def to_nearest(roads, origin_nodes, facilities, add_link):
    """各地点から最寄り施設までの (コスト, 施設の行番号, その施設の紐づけ距離m)。add_link なら紐づけ距離もコストに含める。"""
    nodes, link = roads.snap(facilities.geometry)
    d, src = roads.nearest(nodes, link if add_link else None)
    k = src[origin_nodes]
    return d[origin_nodes], k, link[k]


def is_internal_medicine(departments):
    """内科系の標榜があるか。P04の診療科目は「内　胃　循」のような全角空白区切り（内＝内科）。心療内科だけの施設は含めない。"""
    def check(text):
        words = re.split(r"[\s\u3000]+", text)
        return any(w == "内" or ("内科" in w and "心療" not in w) for w in words)

    return departments.fillna("").map(check)


def _dist(x):
    return {"median": round(float(np.median(x))), "p90": round(float(np.percentile(x, 90))), "max": round(float(np.max(x)))}


def compute(cfg):
    crs, speed = cfg["region"]["projected_crs"], cfg["walk_speed_m_per_min"]["elderly"]
    read = lambda n: gpd.read_file(INTERIM / f"{n}.geojson").to_crs(crs)
    mesh, med, stops = read("mesh_population"), read("medical"), read("stop_groups")
    center = mesh.centroid
    car, walk = load_roads(cfg)
    car_node, car_snap = car.snap(center)
    walk_node, walk_snap = walk.snap(center)

    def times(facilities):
        """(車の走行時間 分, 徒歩の道のりm〔施設側の紐づけ距離を含む〕, 施設側の紐づけ距離m)。"""
        c, _, _ = to_nearest(car, car_node, facilities, add_link=False)
        w, _, link = to_nearest(walk, walk_node, facilities, add_link=True)
        return c / 60, w, link

    used = med[med["used"]]
    car_min, walk_path, hospital_snap = times(used)
    out = mesh[["mesh_id", "geometry"]].copy()
    out["pop_total"] = mesh["pop_total"].round(1)
    out["pop_65plus"] = mesh["pop_65plus"].round(1)
    out["car_min_to_hospital"] = car_min.round(1)
    out["walk_only_min_to_hospital"] = walk_minutes(walk_path, walk_snap, speed).round(1)
    out["gap_min"] = (out["walk_only_min_to_hospital"] - out["car_min_to_hospital"]).round(1)
    out["walk_only_dist_m"] = (walk_path + walk_snap).round(0)
    out["snap_dist_m"] = (walk_snap + hospital_snap).round(0)  # 徒歩に加算した直線距離（重心側＋施設側）
    out["car_snap_dist_m"] = car_snap.round(0)  # 車の時間には加えない
    out["low_confidence"] = out[["snap_dist_m", "car_snap_dist_m"]].max(axis=1) > cfg["access"]["low_confidence_snap_m"]

    # 最寄りのバス停（平日に乗車できる便がある停留所のみ）
    s = stops[stops["trips_weekday"] > 0].reset_index(drop=True)
    d, k, _ = to_nearest(walk, walk_node, s, add_link=True)
    out["nearest_bus_stop_walk_min"] = walk_minutes(d, walk_snap, speed).round(1)
    out["nearest_bus_stop"] = s["stop_name"].to_numpy()[k]
    out["bus_trips_per_weekday"] = s["trips_weekday"].to_numpy()[k].astype(int)
    straight = cKDTree(np.column_stack([s.geometry.x, s.geometry.y])).query(np.column_stack([center.x, center.y]))[0]
    out["bus_stop_straight_m"] = straight.round(0)

    summary = summarize(cfg, out, s, center)
    pop = out["pop_65plus"]
    snap_min = weighted_mean(out["snap_dist_m"], pop) / speed
    summary["snap"] = {
        "note": "道路に紐づけた直線距離（m）。walk_added_min は徒歩に加えた分の平均（分、65歳以上人口で重み付け）",
        "mesh_walk": _dist(walk_snap), "mesh_car": _dist(car_snap),
        "hospital_walk": _dist(walk.snap(used.geometry)[1]), "bus_stop_walk": _dist(walk.snap(s.geometry)[1]),
        "walk_added_min": round(snap_min, 2),
        "gap_without_snap_min": round(summary["weighted_mean_min"]["gap"] - snap_min, 1),
    }

    def case(facilities):
        c, w, _ = times(facilities)
        w = pd.Series(walk_minutes(w, walk_snap, speed))
        return {"facilities": len(facilities), "facilities_in_city": int(facilities["in_city"].sum()),
                "car_mean_min": round(weighted_mean(pd.Series(c), pop), 1), "walk_only_mean_min": round(weighted_mean(w, pop), 1),
                "elderly_pop_over_threshold": round(float(pop[w.round(1) > cfg["threshold_min"]].sum()))}

    summary["sensitivity_medical"] = {
        "published": case(used),
        "without_exclusion": case(med),
        "internal_medicine_only": case(used[is_internal_medicine(used["departments"])]),
    }
    out = out.to_crs(4326)
    facts, out["district"] = build_facts(cfg, out, walk.stop_candidates())
    return out, summary, facts


def summarize(cfg, out, stops, center):
    """公開する集計値。丸めた後の mesh_metrics から計算し、地図の値と一致させる。"""
    pop, bands, limit = out["pop_65plus"], cfg["access"]["time_bands_min"], cfg["threshold_min"]
    cols = {"car": "car_min_to_hospital", "walk_only": "walk_only_min_to_hospital", "gap": "gap_min"}
    total = pop.sum()
    over = pop[out["walk_only_min_to_hospital"] > limit].sum()

    def coverage(s):
        near = cKDTree(np.column_stack([s.geometry.x, s.geometry.y])).query(np.column_stack([center.x, center.y]))[0]
        return round(float(pop[near <= cfg["bus_service"]["stop_radius_m"]].sum() / total), 3)

    r = cfg["bus_service"]["stop_radius_m"]
    return {
        "region": cfg["region"]["name"],
        "population_basis": "2025年推計（2020年国勢調査ベース）",
        "representative_weekday": cfg["gtfs"]["representative_weekday"],
        "meshes": len(out),
        "pop_65plus": round(float(total)),
        "walk_speed_m_per_min": cfg["walk_speed_m_per_min"]["elderly"],
        "threshold_min": limit,
        "elderly_pop_over_threshold": round(float(over)),
        "elderly_share_over_threshold": round(float(over / total), 3),
        "pop_65plus_by_band": {
            k: {b: round(v) for b, v in pop_by_band(out[c], pop, bands).items()}
            for k, c in cols.items() if k != "gap"
        },
        "weighted_mean_min": {k: round(weighted_mean(out[c], pop), 1) for k, c in cols.items()},
        # 平均どうしの引き算。gap（各メッシュの差の平均）とは丸めで0.1分ずれることがある
        "walk_mean_minus_car_mean_min": round(round(weighted_mean(out[cols["walk_only"]], pop), 1) - round(weighted_mean(out[cols["car"]], pop), 1), 1),
        "mesh_quantiles_min": {
            k: {q: round(float(out[c].quantile(p)), 1) for q, p in (("min", 0), ("p25", .25), ("median", .5), ("p75", .75), ("max", 1))}
            for k, c in cols.items()
        },
        "low_confidence": {"meshes": int(out["low_confidence"].sum()), "pop_65plus": round(float(pop[out["low_confidence"]].sum()))},
        f"bus_coverage_straight_{r}m": {
            "any": coverage(stops),
            **{f"trips_{t}plus": coverage(stops[stops["trips_weekday"] >= t]) for t in cfg["bus_service"]["min_trips"]},
        },
    }


def save(cfg, out, summary, facts):
    medical = gpd.read_file(INTERIM / "medical.geojson")
    stops = gpd.read_file(INTERIM / "stop_groups.geojson")
    layers = {
        "mesh_metrics": out,
        "hospitals": medical[medical["used"]][["name", "class", "geometry"]],
        "bus_stops": stops[stops["trips_weekday"] > 0][["stop_name", "trips_weekday", "geometry"]],
    }
    for folder in (PROCESSED, PUBLIC):
        folder.mkdir(parents=True, exist_ok=True)
        for name, g in layers.items():
            g.to_file(folder / f"{name}.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
        for name, data in (("summary", summary), ("facts", facts)):
            (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    import sys

    from .config import load_config

    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    out, summary, facts = compute(cfg)
    save(cfg, out, summary, facts)
    print(json.dumps({"summary": summary, "districts": facts["districts"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
