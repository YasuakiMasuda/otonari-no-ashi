"""歩行用の道路網から林道・山道などを除いた場合の感度確認： python -m tools.sensitivity_walk

公開している値は変えない。種別で道を除くため道路網を作り直すので、「除外なし」も公開値とはわずかに違う。地区A〜Dの範囲も、いまのメッシュに固定して比べる。
結果は docs/data/sensitivity_walk.json に保存する。
"""
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd

from pipeline.access import to_nearest, walk_minutes, weighted_mean
from pipeline.area import load_area
from pipeline.config import INTERIM, PUBLIC, RAW, load_config
from pipeline.fetch import fetch_all
from pipeline.roads import Roads, _tags

ROADS_ONLY = ["path", "track", "steps", "footway", "pedestrian", "cycleway", "bridleway", "corridor"]
VARIANTS = {
    "除外なし（比較用）": [],  # 種別ごとに道を分けてまとめ直すため、公開値とわずかに違う
    "農道・林道（track）を除く": ["track"],
    "農道・林道・山道・階段を除く": ["track", "path", "steps", "bridleway"],
    "車道のみ（住宅道路以上）": ROADS_ONLY,
}
ROUTES = ["524070102", "524060101", "524070041"]  # 照合の5番、10番、7番


def graph(exclude):
    """交差点をまとめる前の道で種別を判定して除き、その後まとめる。取得済みのOSMデータを使う。"""
    cfg = load_config()
    crs = cfg["region"]["projected_crs"]
    _, area = load_area(cfg, fetch_all(cfg)["boundary"])
    ox.settings.cache_folder = RAW / "osm_cache"
    poly = gpd.GeoSeries([area], crs=crs).to_crs(4326).iloc[0]
    G = ox.graph_from_polygon(poly, network_type="walk", simplify=False, retain_all=True)
    G.remove_edges_from([(u, v, k) for u, v, k, d in G.edges(keys=True, data=True) if _tags(d["highway"]) & set(exclude)])
    G = ox.truncate.largest_component(G, strongly=True)
    return ox.project_graph(ox.simplify_graph(G, edge_attrs_differ=["highway"]), to_crs=crs)


def routes(G, center, med, roads, walk_node, mesh_id):
    """照合地点の経路を、道路種別ごとの距離に分ける。両端を最寄りの交差点に置いた概算。"""
    _, facility, _ = to_nearest(roads, walk_node, med, add_link=True)
    out = {}
    for m in ROUTES:
        i = mesh_id.index(m)
        h = med.geometry.iloc[facility[i]]
        a, b = ox.distance.nearest_nodes(G, [center.x[i], h.x], [center.y[i], h.y])
        path, km = nx.shortest_path(G, a, b, weight="length"), Counter()
        for u, v in zip(path, path[1:]):
            d = min(G[u][v].values(), key=lambda d: d["length"])
            km[d["highway"]] += d["length"]
        out[m] = {"destination": med["name"].iloc[facility[i]], "by_highway_m": {k: round(x) for k, x in km.most_common()}}
    return out


def run(item):
    name, exclude = item
    cfg = load_config()
    crs, speed, limit = cfg["region"]["projected_crs"], cfg["walk_speed_m_per_min"]["elderly"], cfg["threshold_min"]
    G = graph(exclude)
    roads = Roads(G, "length", cfg["access"]["snap_step_m"])
    m = gpd.read_file(PUBLIC / "mesh_metrics.geojson").to_crs(crs)
    med = gpd.read_file(INTERIM / "medical.geojson").to_crs(crs)
    med = med[med["used"]].reset_index(drop=True)
    c, pop = m.geometry.centroid, m["pop_65plus"]
    node, snap = roads.snap(c)
    d, _, _ = to_nearest(roads, node, med, add_link=True)
    t = pd.Series(walk_minutes(d, snap, speed)).round(1)
    over = pop[t > limit].sum()
    res = {
        "excluded_types": exclude,
        "elderly_pop_over_threshold": round(float(over)), "share_over_threshold": round(float(over / pop.sum()), 3),
        "walk_only_mean_min": round(weighted_mean(t, pop), 1),
        "districts": {k: {"pop_65plus_over_threshold": round(float(pop[g & (t > limit)].sum())),
                          "walk_only_mean_min": round(weighted_mean(t[g], pop[g]), 1)}
                      for k in sorted(set(m["district"].dropna()) - {""}) for g in [m["district"] == k]},
        "spot_walk_m": {k: round(float(d[i] + snap[i])) for k in ROUTES for i in [list(m["mesh_id"]).index(k)]},
        "routes": routes(G, c, med, roads, node, list(m["mesh_id"])),
    }
    return name, res


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with ProcessPoolExecutor(4) as ex:
        out = dict(ex.map(run, VARIANTS.items()))
    (PUBLIC / "sensitivity_walk.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
