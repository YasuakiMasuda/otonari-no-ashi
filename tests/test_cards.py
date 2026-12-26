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
    ok = set()
    for f in ("facts", "summary"):
        ok |= check_numbers.allowed(json.loads((PUBLIC / f"{f}.json").read_text(encoding="utf-8")))
    assert [b for f in check_numbers.FILES for b in check_numbers.check(f, (ROOT / f).read_text(encoding="utf-8"), ok)] == []


@pytest.mark.parametrize("text,bad", [
    ("5,706人", 0), ("５，７０６人", 0), ("5,707人", 1), ("5,706分", 1), ("20.8%", 0), ("20.9%", 1), ("10〜20分", 0), ("10〜21分", 1),
    ("`5,707人` https://example.com/999", 0),
])
def test_check_finds_wrong_numbers(text, bad):
    ok = check_numbers.allowed({"elderly_pop_over_threshold": 5706, "elderly_share_over_threshold": 0.208, "bands": ["10分", "20分"]})
    assert len(check_numbers.check("x.md", text, ok)) == bad
