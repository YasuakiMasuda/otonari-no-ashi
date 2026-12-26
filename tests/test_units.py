"""実データなしで確認できる計算ルール。"""
import datetime as dt

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

from pipeline import gtfs, medical, mesh


def test_mesh_code_to_bounds():
    # 5339-46-11 は3次メッシュ。末尾 1=南西 2=南東 3=北西 4=北東
    w, s, e, n = mesh.bounds("533946111")
    assert (w, s) == pytest.approx((139 + 6 * 7.5 / 60 + 45 / 3600, 35 + 1 / 3 + 4 * 5 / 60 + 30 / 3600))
    assert (e - w, n - s) == pytest.approx((22.5 / 3600, 15 / 3600))
    assert mesh.bounds("533946114")[:2] == pytest.approx((e, n))


@pytest.mark.parametrize("bad", ["53394611", "533946115", "533986111", "abcdefghi"])
def test_mesh_code_rejects_invalid(bad):
    with pytest.raises(ValueError):
        mesh.bounds(bad)


CAL = pd.DataFrame(
    [["wk", *"1111100", "20270101", "20270131"], ["old", *"1111111", "20260101", "20261231"]],
    columns=["service_id", *gtfs.DAYS, "start_date", "end_date"],
)
CD = pd.DataFrame(
    [["wk", "20270111", "2"], ["hol", "20270111", "1"]], columns=["service_id", "date", "exception_type"]
)


def test_active_services_uses_calendar_and_exceptions():
    assert gtfs.active_services(CAL, CD, dt.date(2027, 1, 12)) == {"wk"}
    assert gtfs.active_services(CAL, CD, dt.date(2027, 1, 11)) == {"hol"}  # 祝日の入れ替え
    assert gtfs.active_services(CAL, CD, dt.date(2027, 1, 16)) == set()  # 土曜


def test_representative_weekday_is_most_common_pattern():
    feed = {
        "calendar": CAL,
        "calendar_dates": CD,
        "trips": pd.DataFrame({"trip_id": ["a", "b"], "service_id": ["wk", "hol"]}),
    }
    day, n_same, n_all = gtfs.representative_weekday([feed], dt.date(2027, 1, 11), dt.date(2027, 1, 31))
    assert day == dt.date(2027, 1, 12)
    assert (n_same, n_all) == (14, 15)


def _stops(rows):
    df = pd.DataFrame(rows, columns=["stop_uid", "stop_name", "x"])
    return gpd.GeoDataFrame(df, geometry=[Point(x, 0) for x in df.x], crs=6677)


def test_group_stops_needs_same_name_and_proximity():
    s = _stops([("c:1", "駅前", 0), ("l:1", "駅前", 40), ("c:2", "駅前", 500), ("c:3", "公園", 10)])
    g = gtfs.group_stops(s, 50, merge=True)
    assert g[0] == g[1]
    assert len(set(g)) == 3
    assert len(set(gtfs.group_stops(s, 50, merge=False))) == 4


def test_departures_ignore_dropoff_only_and_count_a_trip_once():
    st = pd.DataFrame(
        [["t1", "A", "0"], ["t1", "B", "1"], ["t2", "A", "0"], ["t2", "A", "0"], ["t3", "A", "0"]],
        columns=["trip_id", "stop_id", "pickup_type"],
    )
    got = gtfs.boardable(st, {"t1", "t2"})
    assert sorted(map(tuple, got[["trip_id", "stop_id"]].values)) == [("t1", "A"), ("t2", "A")]


def test_excluded_reason():
    names = pd.Series(["特別養護老人ホ−ム 上総園診療所", "君津市国保小櫃診療所", "日本製鉄 医務室", None])
    got = medical.excluded_reason(names, {"福祉施設内": ["老人ホ"], "企業内": ["日本製鉄"]})
    assert got.tolist() == ["福祉施設内", "", "企業内", ""]
