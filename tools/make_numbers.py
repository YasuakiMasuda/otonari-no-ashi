"""説明資料で使う数字の一覧を作る： python -m tools.make_numbers

docs/deck_numbers.json（値・表示・出どころ）と docs/numbers_map.md（丸めの対応表）を、docs/data/ の集計値から作る。
"""
import json
import re

import yaml

from pipeline.config import PUBLIC, ROOT
from tools.check_numbers import FILES, TRIAL_SHARE, visible_text

JSON_OUT, MD_OUT = ROOT / "docs" / "deck_numbers.json", ROOT / "docs" / "numbers_map.md"
INT = ("整数", lambda v, u: f"{v:,}{u}")
ONE = ("小数第1位", lambda v, u: f"{v:.1f}{u}")
PCT = ("%の小数第1位（元の値は小数第3位まで）", lambda v, u: f"{v * 100:.1f}{u}")
PCT0 = ("%の整数", lambda v, u: f"{v * 100:.0f}{u}")
TEXT = ("なし", lambda v, u: str(v))
NAMES = {"car": "車で", "walk_only": "徒歩のみ", "gap": "差（徒歩のみ−車）"}
BANDS = {"0-10": "10分まで", "10-20": "10分超〜20分", "20-30": "20分超〜30分", "30+": "30分超"}


def items(data):
    """(項目, ファイル, 値の場所, 単位, 丸め)。値そのものは書かない。場所の中の (a, b) は a÷b。"""
    s = lambda label, path, unit, r: (label, "summary", path, unit, r)
    out = [
        s("65歳以上人口（市全体）", ["pop_65plus"], "人", INT),
        s("計算したメッシュ", ["meshes"], "メッシュ", INT),
        s("徒歩のみ30分超の65歳以上人口", ["elderly_pop_over_threshold"], "人", INT),
        s("徒歩のみ30分超の割合", ["elderly_share_over_threshold"], "%", PCT),
        *[s(f"平均 {n}", ["weighted_mean_min", k], "分", ONE) for k, n in NAMES.items()],
        s("平均どうしの引き算（徒歩のみ−車）", ["walk_mean_minus_car_mean_min"], "分", ONE),
        *[s(f"{NAMES[m]} {b}", ["pop_65plus_by_band", m, k], "人", INT) for m in ("car", "walk_only") for k, b in BANDS.items()],
        s("バス停から直線500m以内（全停留所）", ["bus_coverage_straight_500m", "any"], "%", PCT),
        s("同（平日8便以上、両方向合計）", ["bus_coverage_straight_500m", "trips_8plus"], "%", PCT),
        s("同（平日30便以上、両方向合計）", ["bus_coverage_straight_500m", "trips_30plus"], "%", PCT),
        s("使った医療機関（市内）", ["sensitivity_medical", "published", "facilities_in_city"], "施設", INT),
        ("最寄りの候補に入れた医療機関（市内＋市外）", "medical_area", ["facilities_used"], "施設", INT),
        ("最寄りの候補に入れた市外の医療機関（市の境界から直線5km以内）", "medical_area", ["facilities_outside"], "施設", INT),
        ("徒歩のみで、最寄りが市外の施設になる65歳以上人口", "medical_area", ["outside_nearest", "walk_only", "pop_65plus"], "人", INT),
        ("車で、最寄りが市外の施設になる65歳以上人口", "medical_area", ["outside_nearest", "car", "pop_65plus"], "人", INT),
        s("徒歩に加えた紐づけ分の平均", ["snap", "walk_added_min"], "分", ("小数第2位", lambda v, u: f"{v:.2f}{u}")),
        ("行きにくさが重なる65歳以上人口（市全体）", "facts", ["all_districts", "pop_65plus"], "人", INT),
        ("同じく割合", "facts", ["all_districts", "share_of_city_65plus"], "%", PCT),
        ("カードの4地区の合計", "facts", ["all_districts", "cards_pop_65plus"], "人", INT),
    ]
    for i, d in enumerate(data["facts"]["districts"]):
        for label, key, unit, r in (("名前", "name", "", TEXT), ("65歳以上人口", "pop_65plus", "人", INT), ("市全体に占める割合", "share_of_city_65plus", "%", PCT),
                                    ("徒歩のみの平均", "walk_only_mean_min", "分", ONE), ("車の平均", "car_mean_min", "分", ONE),
                                    ("最寄りのバス停まで徒歩の平均", "bus_stop_walk_mean_min", "分", ONE), ("最寄りの停留所まで直線（いちばん近い場所）", "bus_stop_straight_nearest_km", "km", ONE),
                                    ("平日の便数の最小（両方向合計）", "trips_lowest", "便", INT), ("平日の便数の最大（両方向合計）", "trips_highest", "便", INT),
                                    ("試算：停留所を1か所足したとき500m圏に入る65歳以上人口の最大", "trial_one_stop_pop_65plus", "人", INT),
                                    ("試算：停留所を1か所足したときに届く割合（上の人数÷地区の65歳以上人口）", TRIAL_SHARE, "%", PCT0)):
            out.append((f"地区{d['id']} {label}", "facts", ["districts", i, key], unit, r))
    p = lambda label, key, unit, r: (f"照合 {label}", "spot_check", [key], unit, r)
    out += [p("地点の数", "points", "", TEXT), p("徒歩が合格した地点", "walk_ok_points", "", TEXT), p("徒歩が外れた地点", "walk_ng_points", "", TEXT),
            *[(f"照合 徒歩：{k}番の計算した距離÷地図アプリの距離", "spot_check", ["walk_ng_calc_over_map", k], "", TEXT) for k in data["spot_check"]["walk_ng_calc_over_map"]],
            p("車：地図アプリのほうが長い地点", "car_map_longer_points", "", TEXT), p("車：長い分の最小", "car_map_longer_least_min", "分", ONE),
            p("車：長い分の最大", "car_map_longer_most_min", "分", ONE), p("車：地図アプリのほうが短い地点", "car_map_shorter_points", "", TEXT),
            p("車：短い分の最大", "car_map_shorter_most_min", "分", ONE)]
    for v in data["sensitivity_walk"]:
        out += [(f"感度確認（{v}）30分超の65歳以上人口", "sensitivity_walk", [v, "elderly_pop_over_threshold"], "人", INT),
                (f"感度確認（{v}）割合", "sensitivity_walk", [v, "share_over_threshold"], "%", PCT),
                (f"感度確認（{v}）徒歩のみの平均", "sensitivity_walk", [v, "walk_only_mean_min"], "分", ONE)]
    return out


def build():
    data = {f: json.loads((PUBLIC / f"{f}.json").read_text(encoding="utf-8")) for f in ("summary", "facts", "spot_check", "sensitivity_walk", "medical_area")}
    texts = {f: visible_text(f, (ROOT / f).read_text(encoding="utf-8")) for f in FILES}
    cards = yaml.safe_load((ROOT / "cards" / "cards.yaml").read_text(encoding="utf-8"))
    # 近くに停留所がない地区では、遠くの停留所まで歩く時間を資料に使わない（直線距離のkmを使う）
    hidden = {("districts", i, "bus_stop_walk_mean_min") for i, d in enumerate(data["facts"]["districts"]) if not cards[d["id"]]["stops_in_data"]}
    rows = []
    for label, file, path, unit, (rule, show) in items(data):
        v = data[file]
        for k in path:
            v = round(v[k[0]] / v[k[1]], 3) if isinstance(k, tuple) else v[k]
        display = show(v, unit)
        where = [f for f, t in texts.items() if re.search(rf"(?<![\d.,]){re.escape(display)}", t)]
        rows.append({"label": label, "value": v, "unit": unit, "display": display, "rounding": rule,
                     "source": f"docs/data/{file}.json: {' > '.join(' ÷ '.join(k) if isinstance(k, tuple) else str(k) for k in path)}",
                     "use_in_deck": tuple(path) not in hidden, "same_text_found_in": where})
    return rows


def render_json(rows):
    note = "説明資料で使う数字。display をそのまま写す。use_in_deck が false のものは資料に使わない。docs/data/ から機械的に作成"
    return json.dumps({"note": note, "numbers": rows}, ensure_ascii=False, indent=2)


def render_md(rows):
    table = "\n".join(f"| {r['label']}{'' if r['use_in_deck'] else '（**資料では使わない**）'} | {r['display']} | {r['rounding']} | `{r['source'].removeprefix('docs/data/')}` | {'、'.join(f.removeprefix('docs/') for f in r['same_text_found_in']) or '—'} |" for r in rows)
    return f"""# 数字と丸めの対応表

`python -m tools.make_numbers` で作る。手で直さない。資料では「表示」をそのまま使う。

- 元の値は、メッシュごとに小数第1位へ丸めた地図の値から集計している。人口は、合計したあとで整数に丸める。このため、階級ごとの人数の合計は、全体と1〜2人ずれることがある。
- 差の平均は、各メッシュの差の平均。平均どうしの引き算とは、丸めで0.1分ずれる。
- 地図の見出しと吹き出しは、集計値をさらに整数へ丸めて「約」を付ける（例：差の平均は「約19分」）。
- 「同じ表記がある場所」は、文字列が一致したファイル。画面の app.js は実行時に値を入れるため、ここには出ない。

| 項目 | 表示 | 丸め | 値の場所（docs/data/） | 同じ表記がある場所 |
|---|---|---|---|---|
{table}
"""


def main():
    rows = build()
    JSON_OUT.write_text(render_json(rows), encoding="utf-8")
    MD_OUT.write_text(render_md(rows), encoding="utf-8")
    print(f"{JSON_OUT.name}、{MD_OUT.name}：{len(rows)}件")


if __name__ == "__main__":
    main()
