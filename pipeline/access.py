"""病院・バス停までの所要時間と、市全体の集計。"""
import json

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from .config import INTERIM, PROCESSED, PUBLIC


def snap(G, points):
    """各点の最寄りノードと、そこまでの直線距離（m）。Gと点は同じ平面直角座標。"""
    ids = np.array(list(G.nodes))
    xy = np.array([(G.nodes[n]["x"], G.nodes[n]["y"]) for n in ids])
    dist, i = cKDTree(xy).query(np.column_stack([points.x, points.y]))
    return ids[i], dist


def cost_to_facilities(G, facility_nodes, weight):
    """全ノード → 最寄り施設の最小コスト。施設に「向かう」向きを測るため、グラフを反転して施設側から探索する。"""
    return nx.multi_source_dijkstra_path_length(G.reverse(copy=False), set(facility_nodes), weight=weight)


def nearest_source(G, sources, weight):
    """cost_to_facilities に加えて、どの施設ノードが最寄りかも返す。({ノード: 距離}, {ノード: 施設ノード})"""
    ids = list(G.nodes)
    pos = {n: i for i, n in enumerate(ids)}
    # 並行する道は最短のものを使う（疎行列は重複を合計してしまうため先にまとめる）
    best = {}
    for u, v, w in G.edges(data=weight):
        k = (pos[v], pos[u])  # 反転
        best[k] = min(w, best.get(k, np.inf))
    r, c = zip(*best)
    m = csr_matrix((list(best.values()), (r, c)), shape=(len(ids), len(ids)))
    d, _, s = dijkstra(m, indices=[pos[n] for n in sorted(set(sources))], min_only=True, return_predecessors=True)
    return dict(zip(ids, d)), {n: ids[k] if k >= 0 else None for n, k in zip(ids, s)}


def walk_minutes(path_m, snap_m, speed):
    """道のり + 重心から道路までの直線距離 → 分。"""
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


def _load(kind, crs):
    return ox.project_graph(ox.load_graphml(INTERIM / f"{kind}.graphml"), to_crs=crs)


def compute(cfg):
    crs, speed = cfg["region"]["projected_crs"], cfg["walk_speed_m_per_min"]["elderly"]
    read = lambda n: gpd.read_file(INTERIM / f"{n}.geojson").to_crs(crs)
    mesh, med, stops = read("mesh_population"), read("medical"), read("stop_groups")
    center = mesh.centroid
    car, walk = _load("drive", crs), _load("walk", crs)
    car_node, car_snap = snap(car, center)
    walk_node, walk_snap = snap(walk, center)

    def times(facilities):
        """(車の分, 徒歩の道のりm)。車には、重心から道路までの分を加えない。"""
        c = cost_to_facilities(car, snap(car, facilities.geometry)[0], "travel_time")
        w = cost_to_facilities(walk, snap(walk, facilities.geometry)[0], "length")
        return np.array([c[n] for n in car_node]) / 60, np.array([w[n] for n in walk_node])

    car_min, walk_path = times(med[med["used"]])
    out = mesh[["mesh_id", "geometry"]].copy()
    out["pop_total"] = mesh["pop_total"].round(1)
    out["pop_65plus"] = mesh["pop_65plus"].round(1)
    out["car_min_to_hospital"] = car_min.round(1)
    out["walk_only_min_to_hospital"] = walk_minutes(walk_path, walk_snap, speed).round(1)
    out["gap_min"] = (out["walk_only_min_to_hospital"] - out["car_min_to_hospital"]).round(1)
    out["walk_only_dist_m"] = (walk_path + walk_snap).round(0)
    out["car_snap_dist_m"] = car_snap.round(0)
    out["walk_snap_dist_m"] = walk_snap.round(0)
    out["snap_dist_m"] = out[["car_snap_dist_m", "walk_snap_dist_m"]].max(axis=1)
    out["low_confidence"] = out["snap_dist_m"] > cfg["access"]["low_confidence_snap_m"]

    # 最寄りのバス停（平日に乗車できる便がある停留所のみ）
    s = stops[stops["trips_weekday"] > 0].copy()
    s["node"] = snap(walk, s.geometry)[0]
    trips = s.groupby("node")["trips_weekday"].max()
    d, src = nearest_source(walk, s["node"], "length")
    out["nearest_bus_stop_walk_min"] = walk_minutes(np.array([d[n] for n in walk_node]), walk_snap, speed).round(1)
    out["bus_trips_per_weekday"] = [int(trips[src[n]]) for n in walk_node]

    summary = summarize(cfg, out, s, center)
    alt_car, alt_walk = times(med)
    summary["sensitivity_medical_exclusion"] = {
        "note": "65歳以上人口で重み付けした平均所要時間（分）。除外あり＝公開している値",
        "car": {"excluded": summary["weighted_mean_min"]["car"],
                "not_excluded": round(weighted_mean(pd.Series(alt_car), out["pop_65plus"]), 1)},
        "walk_only": {"excluded": summary["weighted_mean_min"]["walk_only"],
                      "not_excluded": round(weighted_mean(pd.Series(walk_minutes(alt_walk, walk_snap, speed)), out["pop_65plus"]), 1)},
    }
    return out.to_crs(4326), summary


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


def save(cfg, out, summary):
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
        (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    import sys

    from .config import load_config

    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    out, summary = compute(cfg)
    save(cfg, out, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
