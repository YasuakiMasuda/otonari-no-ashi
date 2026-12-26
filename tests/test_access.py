"""指標計算のルール（実データなし）。"""
import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, Point

from pipeline import access
from pipeline.roads import Roads


@pytest.fixture
def graph():
    # 1 → 2 → 3 は一方通行、3 → 1 は遠回り。病院はノード3
    G = nx.MultiDiGraph(crs="epsg:6677")
    for n, x in ((1, 0), (2, 600), (3, 1200)):
        G.add_node(n, x=x, y=0)
    G.add_edge(1, 2, length=600.0)
    G.add_edge(1, 2, length=900.0)  # 並行する長い道は使わない
    G.add_edge(2, 3, length=600.0)
    G.add_edge(3, 1, length=5000.0, geometry=LineString([(1200, 0), (600, -900), (0, 0)]))
    return G


def _pts(*xy):
    return gpd.GeoSeries([Point(p) for p in xy], crs=6677)


def test_cost_is_measured_toward_the_facility(graph):
    cost, _ = Roads(graph, "length", 1e9).nearest([2])  # 番号2 = ノード3
    assert list(cost) == pytest.approx([1200, 600, 0], abs=1e-6)  # 逆向き（病院→自宅）なら先頭は 5000 になる


def test_snap_uses_the_middle_of_a_road(graph):
    r = Roads(graph, "length", 25)
    nodes, dist = r.snap(_pts((300, 30), (1190, 0)))
    assert dist[0] == pytest.approx(30)  # 交差点（x=0, 600）なら約300m離れる
    assert dist[1] <= 12.5
    assert r.nearest([2])[0][nodes[0]] == pytest.approx(900)


def test_two_way_road_shares_its_points():
    """往復の道の途中に紐づけても、端まで行って引き返す経路にならない。"""
    G = nx.MultiDiGraph(crs="epsg:6677")
    G.add_node("a", x=0, y=0)
    G.add_node("b", x=100, y=0)
    G.add_edge("a", "b", length=100.0, geometry=LineString([(0, 0), (50, 0), (100, 0)]))
    G.add_edge("b", "a", length=100.0, geometry=LineString([(100, 0), (50, 0), (0, 0)]))
    r = Roads(G, "length", 25)
    nodes, _ = r.snap(_pts((25, 0), (75, 0)))
    assert r.nearest([nodes[0]])[0][nodes[1]] == pytest.approx(50, abs=1)
    assert r.nearest([nodes[1]])[0][nodes[0]] == pytest.approx(50, abs=1)


def test_does_not_snap_to_footpath_or_motorway():
    G = nx.MultiDiGraph(crs="epsg:6677")
    for n, x, y in ((1, 0, 0), (2, 100, 0), (3, 0, 40), (4, 100, 40), (5, 0, -40), (6, 100, -40)):
        G.add_node(n, x=x, y=y)
    G.add_edge(1, 2, length=100.0, highway="path")
    G.add_edge(3, 4, length=100.0, highway=["residential", "service"])
    G.add_edge(5, 6, length=100.0, highway="motorway")
    assert Roads(G, "length", 25).snap(_pts((50, 0)))[1][0] == pytest.approx(40)


def test_facility_link_is_added_and_decides_the_nearest(graph):
    d, src = Roads(graph, "length", 1e9).nearest([1, 2], [700, 50])
    assert d[0] == pytest.approx(1250) and src[0] == 1  # 600+700 より 1200+50 が近い
    assert d[2] == pytest.approx(50)


def test_matches_networkx_on_a_random_graph():
    G = nx.MultiDiGraph(nx.gnp_random_graph(60, 0.08, seed=1, directed=True), crs="epsg:6677")
    for i, (_, d) in enumerate(G.nodes(data=True)):
        d.update(x=float(i * 37 % 100), y=float(i * 91 % 100))
    for i, (*_, d) in enumerate(G.edges(data=True)):
        d["length"] = float(1 + i * 17 % 50)
    want = nx.multi_source_dijkstra_path_length(G.reverse(copy=False), {3, 40}, weight="length")
    got = Roads(G, "length", 5).nearest([3, 40])[0]
    assert [got[n] for n in want] == pytest.approx(list(want.values()), abs=1e-6)
    assert all(np.isinf(got[n]) for n in set(G) - set(want))


def test_internal_medicine_by_department_code():
    s = pd.Series(["内\u3000胃", "眼", "心療内科\u3000精", "消化器内科 外", None])
    assert list(access.is_internal_medicine(s)) == [True, False, False, True, False]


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
    dist, src = Roads(graph, "length", 1e9).nearest([1, 2])
    assert dist[0] == pytest.approx(600) and src[0] == 0
    assert src[2] == 1
