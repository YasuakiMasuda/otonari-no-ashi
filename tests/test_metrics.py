"""mesh_metrics と集計値の受入条件。"""
import json

import geopandas as gpd
import pytest

from pipeline.config import PUBLIC


@pytest.fixture(scope="module")
def metrics():
    p = PUBLIC / "mesh_metrics.geojson"
    if not p.exists():
        pytest.skip("mesh_metrics.geojson がありません。先に python -m pipeline.run を実行してください")
    return gpd.read_file(p)


@pytest.fixture(scope="module")
def summary():
    p = PUBLIC / "summary.json"
    if not p.exists():
        pytest.skip("summary.json がありません")
    return json.loads(p.read_text(encoding="utf-8"))


def test_every_populated_mesh_has_metrics(metrics, layer):
    assert set(metrics.mesh_id) == set(layer("mesh_population").mesh_id)
    cols = ["car_min_to_hospital", "walk_only_min_to_hospital", "gap_min", "snap_dist_m"]
    assert metrics[cols].notna().all().all()


def test_ranges(metrics):
    assert metrics.car_min_to_hospital.between(0, 60).all()
    assert metrics.walk_only_min_to_hospital.between(0, 600).all()
    assert (metrics.gap_min - (metrics.walk_only_min_to_hospital - metrics.car_min_to_hospital)).abs().max() < 0.11


def test_walk_time_matches_distance(metrics, cfg):
    v = cfg["walk_speed_m_per_min"]["elderly"]
    assert (metrics.walk_only_dist_m / v - metrics.walk_only_min_to_hospital).abs().max() < 0.06


def test_walk_is_not_shorter_than_straight_line(metrics, layer, cfg):
    crs = cfg["region"]["projected_crs"]
    m = layer("medical")
    med = m[m.used].to_crs(crs)
    c = metrics.to_crs(crs).centroid
    straight = c.apply(lambda p: med.distance(p).min())
    # 施設は最寄りの交差点に紐づけるため、その分（最大でも約300m）だけ短くなりうる
    assert (metrics.walk_only_dist_m - straight).min() > -300


def test_low_confidence_flag(metrics, cfg):
    assert (metrics.low_confidence == (metrics.snap_dist_m > cfg["access"]["low_confidence_snap_m"])).all()
    assert metrics.low_confidence.any()


def test_summary_matches_metrics(metrics, summary):
    pop = metrics.pop_65plus
    assert summary["pop_65plus"] == pytest.approx(pop.sum(), abs=1)
    for key, col in (("car", "car_min_to_hospital"), ("walk_only", "walk_only_min_to_hospital")):
        assert sum(summary["pop_65plus_by_band"][key].values()) == pytest.approx(pop.sum(), abs=3)
    over = pop[metrics.walk_only_min_to_hospital > summary["threshold_min"]].sum()
    assert summary["elderly_pop_over_threshold"] == pytest.approx(over, abs=1)


def test_bus_columns(metrics, summary):
    assert (metrics.nearest_bus_stop_walk_min >= 0).all()
    assert (metrics.bus_trips_per_weekday > 0).all()
    cov = summary["bus_coverage_straight_500m"]
    assert cov["any"] >= cov["trips_8plus"] >= cov["trips_30plus"] > 0
