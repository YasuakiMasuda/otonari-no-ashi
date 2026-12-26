"""指標計算のルール（実データなし）。"""
import geopandas as gpd
import networkx as nx
import pandas as pd
import pytest
from shapely.geometry import Point

from pipeline import access


@pytest.fixture
def graph():
    # 1 → 2 → 3 は一方通行、3 → 1 は遠回り。病院はノード3
    G = nx.MultiDiGraph(crs="epsg:6677")
    for n, x in ((1, 0), (2, 600), (3, 1200)):
        G.add_node(n, x=x, y=0)
    G.add_edge(1, 2, length=600.0)
    G.add_edge(1, 2, length=900.0)  # 並行する長い道は使わない
    G.add_edge(2, 3, length=600.0)
    G.add_edge(3, 1, length=5000.0)
    return G


def _pts(*xy):
    return gpd.GeoSeries([Point(p) for p in xy], crs=6677)


def test_cost_is_measured_toward_the_facility(graph):
    cost = access.cost_to_facilities(graph, [3], "length")
    assert cost == {3: 0, 2: 600, 1: 1200}  # 逆向き（病院→自宅）なら 1 は 5000 になる


def test_snap_returns_node_and_straight_distance(graph):
    nodes, dist = access.snap(graph, _pts((0, 30), (1190, 0)))
    assert list(nodes) == [1, 3]
    assert list(dist) == pytest.approx([30, 10])


def test_walk_adds_snap_distance_and_converts_to_minutes():
    # 道のり1200m + 重心から道路まで60m = 1260m。分速60mで21分
    assert access.walk_minutes(1200, 60, 60) == pytest.approx(21)


def test_bands_cover_everyone_once():
    pop = pd.Series([1.0, 2.0, 4.0, 8.0, 16.0])
    minutes = pd.Series([0, 10, 10.1, 30, 30.1])
    assert access.pop_by_band(minutes, pop, [10, 20, 30]) == {
        "0-10": 3.0, "10-20": 4.0, "20-30": 8.0, "30+": 16.0,
    }


def test_weighted_mean_handles_zero_population():
    assert access.weighted_mean(pd.Series([10, 40]), pd.Series([3, 1])) == pytest.approx(17.5)
    assert access.weighted_mean(pd.Series([10]), pd.Series([0])) is None


def test_nearest_source_prefers_shortest_walk(graph):
    dist, src = access.nearest_source(graph, [2, 3], "length")
    assert dist[1] == 600 and src[1] == 2
    assert dist[3] == 0 and src[3] == 3
