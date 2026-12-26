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
    # 施設側・重心側の紐づけ距離も加えるので、直線より短くはならない（道の途中の点の間隔ぶんの丸めだけ許す）
    assert (metrics.walk_only_dist_m - straight).min() > -5


def test_car_is_never_faster_than_a_fast_straight_drive(metrics, layer, cfg):
    """車が、敷地の裏の道などへの誤った紐づけで極端に短くならない（時速120kmの直線を下限とする）。"""
    crs = cfg["region"]["projected_crs"]
    m = layer("medical")
    med = m[m.used].to_crs(crs)
    straight = metrics.to_crs(crs).centroid.apply(lambda p: med.distance(p).min())
    drivable = straight - metrics.car_snap_dist_m - 200  # 200m: 施設側の紐づけ距離の上限
    assert (metrics.car_min_to_hospital + 0.05 >= drivable / 2000).all()


def test_known_hospital_behind_a_cliff(metrics):
    """千葉芙蓉病院の西側。直線は約175mだが、間が斜面なので北東の入口まで回る。車0.1分は誤り。"""
    r = metrics[metrics.mesh_id == "524070041"].iloc[0]
    assert r.car_min_to_hospital > 1.5
    assert 1000 < r.walk_only_dist_m < 1300


def test_low_confidence_flag(metrics, cfg):
    assert (metrics.low_confidence == (metrics[["snap_dist_m", "car_snap_dist_m"]].max(axis=1) > cfg["access"]["low_confidence_snap_m"])).all()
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


def test_gap_basis_stays_valid(summary):
    """徒歩だけに加えた紐づけ分が平均1分を超えたら、gap の基準を見直す。"""
    assert summary["snap"]["walk_added_min"] <= 1
    for k in ("mesh_walk", "mesh_car", "hospital_walk", "bus_stop_walk"):
        assert summary["snap"][k]["median"] <= summary["snap"][k]["p90"] <= summary["snap"][k]["max"]
