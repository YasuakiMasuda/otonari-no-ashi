"""地区のまとまり、提案カード、数値検査。"""
import json

import geopandas as gpd
import pytest

from pipeline import districts, mesh
from pipeline.config import PUBLIC, ROOT
from tools import check_numbers, make_cards


@pytest.fixture(scope="module")
def facts():
    return json.loads((PUBLIC / "facts.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def metrics():
    return gpd.read_file(PUBLIC / "mesh_metrics.geojson")


def test_label_joins_corners_but_not_gaps():
    from shapely.geometry import box

    # (列, 行) : (0,0)と(1,1)は角で接する。(3,1)は1つ空く。(1,0)は条件に合わない
    cells = [(0, 0), (1, 1), (3, 1), (1, 0)]
    g = gpd.GeoDataFrame({"walk_only_min_to_hospital": [31, 40, 50, 30], "bus_stop_straight_m": [501, 900, 900, 900]},
                         geometry=[box(x * 568, y * 462, (x + 1) * 568, (y + 1) * 462) for x, y in cells], crs=6677)
    k = districts.label(g, 30, 500)
    assert k[0] == k[1] != k[2] and k[2] >= 0 and k[3] == -1
    assert mesh.bounds("523977834")  # 実データのメッシュコードと同じ桁数


def test_districts_match_the_map(facts, metrics, cfg):
    hit = metrics[(metrics.walk_only_min_to_hospital > cfg["threshold_min"])
                  & (metrics.bus_stop_straight_m > cfg["bus_service"]["stop_radius_m"])]
    assert facts["all_districts"]["pop_65plus"] == pytest.approx(hit.pop_65plus.sum(), abs=1)
    rows = facts["districts"]
    assert len(rows) == cfg["districts"]["cards"]
    assert [r["pop_65plus"] for r in rows] == sorted((r["pop_65plus"] for r in rows), reverse=True)
    for r in rows:
        g = metrics[metrics.district == r["id"]]
        assert set(g.mesh_id) <= set(hit.mesh_id)
        assert len(g) == r["meshes"] and r["pop_65plus"] == pytest.approx(g.pop_65plus.sum(), abs=1)
        assert r["walk_only_mean_min"] == pytest.approx((g.walk_only_min_to_hospital * g.pop_65plus).sum() / g.pop_65plus.sum(), abs=0.06)


def test_cards_page_is_up_to_date():
    assert (ROOT / "docs" / "cards.html").read_text(encoding="utf-8") == make_cards.render(*make_cards.load())


def test_card_text_has_no_digits_and_follows_wording_rules():
    text = (ROOT / "cards" / "cards.yaml").read_text(encoding="utf-8")
    body = "\n".join(line for line in text.split("\n") if not line.startswith("#"))
    assert not [t for t in check_numbers.tokens(body) if t not in {("0", "人"), ("65", "歳")}]
    for word in ("取り残", "増やせ", "増やすべき", "交通手段がない", "基幹的公共交通"):
        assert word not in body


def test_all_numbers_in_documents_are_known():
    ok = check_numbers.load_allowed()
    assert [b for f in check_numbers.FILES for b in check_numbers.check(f, (ROOT / f).read_text(encoding="utf-8"), ok)] == []


@pytest.mark.parametrize("text,bad", [
    ("5,706人", 0), ("５，７０６人", 0), ("5,707人", 1), ("5,706分", 1), ("20.8%", 0), ("20.9%", 1), ("10〜20分", 0), ("10〜21分", 1),
    ("`5,707人` https://example.com/999", 0),
])
def test_check_finds_wrong_numbers(text, bad):
    ok = check_numbers.allowed({"elderly_pop_over_threshold": 5706, "elderly_share_over_threshold": 0.208, "bands": ["10分", "20分"]})
    assert len(check_numbers.check("x.md", text, ok)) == bad


@pytest.mark.parametrize("text,bad", [
    ("8地点が合格、2地点（5番・10番）が外れた", 0), ("合格 8地点／外れ 2地点", 0), ("照合で外れた2地点", 0),
    ("7地点が合格、3地点（5番・7番・10番）が外れた", 2), ("合格：７地点", 1), ("照合で外れた3地点", 1),
    ("9地点が合格", 1),  # 車の件数にある「9地点」でも、意味が違えば通さない
])
def test_spot_check_counts_are_checked_by_meaning(text, bad):
    assert len(check_numbers.check_claims("x.md", text, {"walk_ok_points": "8地点", "walk_ng_points": "2地点"})) == bad


def test_documents_and_generated_files_match_the_spot_check():
    spot = json.loads((PUBLIC / "spot_check.json").read_text(encoding="utf-8"))
    for f in check_numbers.CLAIM_FILES:
        assert check_numbers.check_claims(f, check_numbers.visible_text(f, (ROOT / f).read_text(encoding="utf-8")), spot) == []
    assert check_numbers.stale() == []


def test_stale_deck_numbers_are_detected(monkeypatch):
    from tools import make_numbers

    # 照合の件数だけが変わり、一覧を作り直していない状態
    render = make_numbers.render_json
    monkeypatch.setattr(make_numbers, "render_json", lambda rows: render(rows).replace("8地点", "9地点"))
    assert len(check_numbers.stale()) == 1


def test_every_mesh_has_a_city_area(facts):
    for r in facts["districts"]:
        assert sum(a["meshes"] for a in r["city_areas"].values()) == r["meshes"]
        assert set(r["city_areas"]) <= {"君津", "小糸", "清和", "小櫃", "上総"}
        assert r["pop_65plus_near_stop"] == 0
        assert 0 < r["trial_one_stop_pop_65plus"] <= r["pop_65plus"]


def test_deck_numbers_are_up_to_date():
    from tools import make_numbers

    saved = json.loads(make_numbers.JSON_OUT.read_text(encoding="utf-8"))["numbers"]
    assert saved == make_numbers.build()
    ok = check_numbers.load_allowed()
    assert [r for r in saved if check_numbers.check_text("x", r["display"], ok)] == []
    # 近くに停留所がない地区（A・C）の、停留所まで歩く平均だけは資料で使わない
    assert [r["label"] for r in saved if not r["use_in_deck"]] == ["地区A 最寄りのバス停まで徒歩の平均", "地区C 最寄りのバス停まで徒歩の平均"]


def test_spot_check_judgement():
    import pandas as pd

    from tools.make_spot_check import add_result

    nan = float("nan")
    df = pd.DataFrame({"calc_car_min": [1.0] * 5, "map_car_min": [2, 2, 2, 2, nan], "calc_walk_dist_m": [1000, 1000, 300, 1000, 1000],
                       "map_walk_dist_km": [1.0, 2.0, 0.4, 1.1, nan]})
    r = add_result(df)
    # ±30%で合格／外れ、500m未満は±100m、未記入は空
    assert list(r["walk_judgement"]) == ["OK", "外れ", "OK", "OK", ""]
    assert r["car_diff_min"].iloc[0] == -1


def test_medical_area_matches_published_facilities():
    s = json.loads((PUBLIC / "summary.json").read_text(encoding="utf-8"))
    a = json.loads((PUBLIC / "medical_area.json").read_text(encoding="utf-8"))
    p = s["sensitivity_medical"]["published"]
    assert (a["facilities_used"], a["facilities_in_city"]) == (p["facilities"], p["facilities_in_city"])
    assert a["facilities_outside"] == a["facilities_used"] - a["facilities_in_city"] > 0
    for v in a["outside_nearest"].values():
        assert 0 < v["pop_65plus"] < s["pop_65plus"] and 0 < v["nearest_outside_meshes"] < s["meshes"]


def test_cards_give_only_straight_distance_to_far_stops():
    page = (ROOT / "docs" / "cards.html").read_text(encoding="utf-8")
    assert "道路を歩くと" not in page and page.count("いちばん近い停留所まで、直線で約") == 2


def test_sensitivity_baseline_is_close_to_published_values():
    s = json.loads((PUBLIC / "summary.json").read_text(encoding="utf-8"))
    v = json.loads((PUBLIC / "sensitivity_walk.json").read_text(encoding="utf-8"))
    base = v["除外なし（比較用）"]  # 道路網の作り方が違うため、わずかな差は許す
    assert base["elderly_pop_over_threshold"] == pytest.approx(s["elderly_pop_over_threshold"], rel=0.01)
    assert base["walk_only_mean_min"] == pytest.approx(s["weighted_mean_min"]["walk_only"], abs=0.15)
