"""取得・前処理した実データの受入条件（docs/region_decision.md と同じ条件）。"""
import datetime as dt
import json

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pytest

from pipeline import mesh
from pipeline.config import INTERIM


@pytest.fixture(scope="module")
def manifest():
    p = INTERIM / "manifest.json"
    if not p.exists():
        pytest.skip("manifest.json がありません。先に python -m pipeline.run を実行してください")
    return json.loads(p.read_text(encoding="utf-8"))


def test_feeds_valid_through_review_period(manifest, cfg):
    limit = dt.date.fromisoformat(cfg["region"]["feed_must_be_valid_until"])
    assert len(manifest["gtfs"]["feeds"]) == 2
    for f in manifest["gtfs"]["feeds"]:
        assert dt.date.fromisoformat(f["end"]) >= limit


def test_representative_day_is_weekday_inside_both_feeds(manifest, cfg):
    day = dt.date.fromisoformat(cfg["gtfs"]["representative_weekday"])
    assert day.weekday() < 5
    assert manifest["gtfs"]["representative_weekday"] == day.isoformat()
    # 最も多い運行パターンの日であること（祝日・年末年始なら別パターンになる）
    assert manifest["gtfs"]["is_most_common_pattern"]
    for f in manifest["gtfs"]["feeds"]:
        assert f["start"] <= day.isoformat() <= f["end"]


def test_stop_counts(layer):
    s = layer("stops")
    assert s.stop_uid.is_unique
    assert s.feed.value_counts().to_dict() == {"local": 489, "community": 166}
    assert (s.trips_weekday >= 0).all() and s.trips_weekday.sum() > 0
    g = layer("stop_groups")
    assert 100 <= len(g) < len(s)
    assert set(g.group_id) == set(s.group_id)
    # グループの便数は、構成する停留所の最大以上・合計以下
    agg = s.groupby("group_id").trips_weekday.agg(["max", "sum"]).loc[g.group_id]
    assert (g.trips_weekday.values >= agg["max"].values).all()
    assert (g.trips_weekday.values <= agg["sum"].values).all()


def test_merged_stops_stay_close(layer, cfg):
    s = layer("stops").to_crs(cfg["region"]["projected_crs"])
    assert (s.groupby("group_id").stop_name.nunique() == 1).all()
    for _, m in s.groupby("group_id"):
        x0, y0, x1, y1 = m.total_bounds
        assert max(x1 - x0, y1 - y0) < 200, m.stop_name.iloc[0]  # 連鎖で広がりすぎない


def test_medical(layer, cfg):
    m = layer("medical")
    assert set(m["class"]) <= {1, 2}
    assert (m.in_city & m.used).sum() >= 10
    assert (m.in_city & (m["class"] == 1)).sum() == 4  # JMAPの病院数と一致
    assert ((m.excluded_reason != "") == ~m.used).all()
    assert (~m.used & m.in_city).any()


def test_population_mesh(layer, cfg):
    p = layer("mesh_population")
    assert p.mesh_id.is_unique and p.mesh_id.str.len().eq(9).all()
    assert (p.pop_total > 0).all()
    assert (p.pop_65plus >= 0).all() and (p.pop_65plus <= p.pop_total + 1e-6).all()
    assert 500 <= len(p) <= 538
    # 2020年国勢調査の君津市人口は約8.2万人。2025年推計はそれより少し少ない
    assert 70_000 < p.pop_total.sum() < 82_000
    # メッシュコードから作った矩形が、配布データの矩形と一致
    for code, geom in zip(p.mesh_id, p.geometry):
        assert mesh.bounds(code) == pytest.approx(geom.bounds, abs=1e-6)


@pytest.mark.parametrize("name", ["stops", "stop_groups", "medical", "mesh_population"])
def test_coordinates_are_lon_lat_near_kimitsu(layer, name):
    g = layer(name)
    assert g.crs.to_epsg() == 4326
    x0, y0, x1, y1 = g.total_bounds
    assert 139.7 < x0 <= x1 < 140.3 and 35.0 < y0 <= y1 < 35.5


@pytest.mark.parametrize("kind", ["drive", "walk"])
def test_network_is_connected_and_covers_facilities(layer, cfg, kind):
    path = INTERIM / f"{kind}.graphml"
    if not path.exists():
        pytest.skip(f"{path.name} がありません。先に python -m pipeline.run を実行してください")
    G = ox.load_graphml(path)
    assert nx.is_strongly_connected(G)
    lengths = [d["length"] for *_, d in G.edges(data=True)]
    assert min(lengths) >= 0
    if kind == "drive":
        assert min(d["travel_time"] for *_, d in G.edges(data=True)) >= 0
    Gp = ox.project_graph(G, to_crs=cfg["region"]["projected_crs"])
    m = layer("medical")
    pts = m[m.used & m.in_city].to_crs(cfg["region"]["projected_crs"]).geometry
    _, dist = ox.distance.nearest_nodes(Gp, pts.x, pts.y, return_dist=True)
    assert max(dist) < 500  # m。施設が道路網から離れすぎていない


def test_raw_data_is_not_tracked():
    import subprocess

    out = subprocess.run(["git", "ls-files", "data/raw", "data/interim"], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""
