"""OpenStreetMapの道路網（車・徒歩）。"""
import geopandas as gpd
import osmnx as ox

from .config import INTERIM, RAW


def build_network(kind, area, crs):
    """範囲内の道路網を保存する。どこからも往復できない孤立部分は除く（到達不能を防ぐため）。"""
    ox.settings.cache_folder = RAW / "osm_cache"
    poly = gpd.GeoSeries([area], crs=crs).to_crs(4326).iloc[0]
    G = ox.graph_from_polygon(poly, network_type=kind, retain_all=True)
    n = len(G)
    G = ox.truncate.largest_component(G, strongly=True)
    if kind == "drive":
        # 1本にまとめた道は種別を複数持ち、並び順が実行ごとに変わる。osmnxは先頭の種別で速度を決めるため、固定する
        for *_, d in G.edges(data=True):
            if isinstance(d.get("highway"), list):
                d["highway"] = sorted(d["highway"])
        G = ox.add_edge_travel_times(ox.add_edge_speeds(G))  # travel_time は秒
    ox.save_graphml(G, INTERIM / f"{kind}.graphml")
    return {"nodes": len(G), "edges": G.number_of_edges(), "nodes_dropped_as_isolated": n - len(G)}
