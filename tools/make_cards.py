"""提案カードのページと地図を作る： python -m tools.make_cards

文章は cards/cards.yaml、数字は docs/data/facts.json だけから取る。ここにも cards.yaml にも数字を書かない。
"""
import json
import logging
from html import escape

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import yaml

from pipeline.config import PUBLIC, ROOT, load_config

OUT = ROOT / "docs" / "cards.html"
MAP = ROOT / "docs" / "images" / "districts.png"


def fmt(v):
    return f"{v:,}" if isinstance(v, int) else str(v)


def cite(fact):
    page = f" {fact['page']}ページ" if "page" in fact else ""
    return f'{escape(fact["text"])}<cite>出典：<a href="{escape(fact["url"])}">{escape(fact["source"])}{page}</a></cite>'


def extra(d, c, t):
    """集計値から決まる注記（きみぴょん号の区域、福祉施設）と、市の地区区分の内訳。"""
    notes, o = [t(c["data_note"])], d["outside_demand_taxi_area"]
    if c.get("demand_taxi"):
        notes.append(f"きみぴょん号の運行区域（小櫃・上総地区）の外にあるメッシュが{o['meshes']}つ（65歳以上 約{o['pop_65plus']}人）あり、そこには下のきみぴょん号の説明は当てはまらない。"
                     if o["meshes"] else "この地区は、すべてきみぴょん号の運行区域（小櫃・上総地区）の中にある。")
    if d["welfare_facilities"]:
        notes.append("地区の中に、入所型の福祉施設がある。65歳以上人口には、施設の入所者を含む可能性がある。")
    areas = sorted(d["city_areas"].items(), key=lambda i: -i[1]["meshes"])
    return "".join(f"<p>{n}</p>" for n in notes), "、".join(f"{a}（{x['meshes']}メッシュ）" for a, x in areas)


def card(d, c, facts, spot):
    ext = facts["external"]
    values = {k: fmt(v) for k, v in d.items() if not isinstance(v, list)} | {"radius": facts["method"]["stop_radius"].rstrip("m")}
    t = lambda s: escape(s.format(**values))
    li = lambda items: "".join(f"<li>{x}</li>" for x in items)
    notes, areas = extra(d, c, t)
    share = f"{d['share_of_city_65plus'] * 100:.1f}"
    if c["stops_in_data"]:
        stops = (f"<dt>最寄りのバス停まで 徒歩</dt><dd>平均{values['bus_stop_walk_mean_min']}分<small>いちばん近い場所で{values['bus_stop_walk_nearest_min']}分</small></dd>"
                 f"<dt>最寄りのバス停の便数</dt><dd>平日{values['trips_lowest']}〜{values['trips_highest']}便<small>両方向合計。場所によって最寄りのバス停が違う</small></dd>")
    else:
        stops = (f"<dt>バスデータの停留所</dt><dd>この地区とその周りにはない<small>いちばん近い停留所まで、直線で約{values['bus_stop_straight_nearest_km']}km（道路を歩くと約{values['bus_stop_walk_nearest_about_min']}分が目安）</small></dd>")
    options = "".join(
        f"<li><strong>{t(o['do'])}</strong><p>制約：{cite(ext[o['limit']]) if o['limit'] else ''}{t(o['note'])}</p></li>" for o in c["options"])
    return f"""
<article id="{d['id']}">
  <h2><span class="mark">{d['id']}</span>{escape(d['name'])}<small>（地名は目安）</small></h2>
  <p class="aim">{t(c['title'])}</p>
  <p>含まれる主な地名：{escape('、'.join(d['main_places']))}<br>市の地区区分：{areas}</p>
  <h3>いまの数字</h3>
  <dl>
    <dt>65歳以上人口</dt><dd>{values['pop_65plus']}人<small>市全体の{share}%</small></dd>
    <dt>病院・診療所まで 徒歩のみ</dt><dd>平均{values['walk_only_mean_min']}分<small>目安</small></dd>
    <dt>病院・診療所まで 車で</dt><dd>平均{values['car_mean_min']}分<small>走行時間のみ。{spot['points']}の照合では、地図アプリのほうが{spot['car_map_longer_points']}で{spot['car_map_longer_least_min']}〜{spot['car_map_longer_most_min']}分長かった</small></dd>
    {stops}
  </dl>
  {notes}
  <h3>すでにある手段と計画</h3>
  <ul>{li(cite(ext[k]) for k in c['existing'])}</ul>
  <h3>検討する選択肢と、その制約</h3>
  <ul>{options}</ul>
  <h3>導入の前後で測る指標</h3>
  <ul>{li(t(x) for x in c['measure'])}</ul>
  <p class="trial"><strong>試算</strong>：この地区に停留所を1か所足すと、直線{values['radius']}m圏に入る65歳以上人口は最大で約{values['trial_one_stop_pop_65plus']}人。路線として成り立つかは未検討。</p>
</article>"""


def render(facts, cards, spot):
    w, m, rows = facts["all_districts"], facts["method"], facts["districts"]
    body = "".join(card(d, cards[d["id"]], facts, spot) for d in rows)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>提案カード｜おとなりの足</title>
<meta name="description" content="君津市で、病院への行きにくさが重なる地区の数字と、検討の材料をまとめたカードです。">
<link rel="stylesheet" href="style.css">
</head>
<body class="cards">
<header>
  <p><a href="index.html">地図へ戻る</a></p>
  <h1>提案カード</h1>
  <p>歩いて病院・診療所へ行くことも、バス停へ行くことも難しい。その行きにくさが重なる地区を、65歳以上人口の多い順に{len(rows)}つ取り上げました。新しい交通の導入前と導入後を測るための材料です。</p>
  <p class="notice">免許の返納を促すものではありません。数字はすべて目安で、決まった計画や市の見解ではありません。</p>
</header>
<main>
  <section>
    <h2>取り上げた地区</h2>
    <p>徒歩のみで病院・診療所まで{m['threshold']}を超え、バス停まで直線{m['stop_radius']}を超えるメッシュ（{m['mesh']}四方）のつながりを、1つの地区としました。市全体で{fmt(w['pop_65plus'])}人（65歳以上の{w['share_of_city_65plus'] * 100:.1f}%）が当てはまり、このうち{fmt(w['cards_pop_65plus'])}人が下の{len(rows)}地区に住んでいます。</p>
    <img src="images/districts.png" alt="君津市の地図。{'、'.join(d['id'] + 'は' + d['name'] for d in rows)}。">
  </section>
{body}
  <section>
    <h2>数字の見方と限界</h2>
    <ul>
      <li>人口は2025年推計（2020年国勢調査ベース）です。平均は65歳以上人口で重み付けしました。</li>
      <li>地区の名前は、OpenStreetMapの最寄りの地名で付けた目安です。行政の地区や自治会の範囲とは一致しません。市の地区区分は、合併前の町村の境界で判定した目安です。</li>
      <li>65歳以上人口には、特別養護老人ホームなどの入所者を含む可能性があります。人数の補正はしていません。</li>
      <li>「試算」は、停留所を車も通れる道の上に置き、入る人数が最も多くなる場所で数えた値です。特定の場所を勧めるものではありません。</li>
      <li>徒歩は{m['walk_speed']}で歩く場合の目安で、坂道と休憩は考えていません。車は走行時間のみで、信号・駐車・乗降を含みません。地図アプリとの{spot['points']}の照合では、地図アプリのほうが{spot['car_map_longer_points']}で長く、{spot['car_map_shorter_points']}では{spot['car_map_shorter_most_min']}分短い値でした。</li>
      <li>久留里線の代わりのバス（2027年3月導入予定の計画）は、使ったバスデータに入っていません。始まる前の状態を示しています。</li>
      <li>きみぴょん号は、市が公開する運行区域の境界データがないため、利用できる人の割合は計算していません。</li>
      <li>「使ったバスデータに停留所がない」ことは、「交通手段がない」という意味ではありません。</li>
      <li>バスに乗った場合の所要時間は計算していません（今後の課題）。</li>
    </ul>
  </section>
  <section>
    <h2>作り方</h2>
    <p>文章は、提案役と制約レビュー役の2つのAIで作りました。数字は計算プログラムの出力だけを使い、文章中の数字と一致するかを自動で検査しています。<a href="https://github.com/YasuakiMasuda/otonari-no-ashi/blob/main/docs/card_review.md">レビューの指摘と修正の記録</a></p>
    <p>地図・人口・医療機関：国土数値情報（国土交通省）を加工。バス：GTFSデータ（君津市・日東交通）。道路と地名：© OpenStreetMap contributors。</p>
  </section>
</main>
</body>
</html>
"""


def outlines(facts, m, crs):
    """[(地区の集計値, 外枠, 記号を置く点)]。記号は人口の最も多いメッシュに置く。"""
    out = []
    for d in facts["districts"]:
        g = m[m["district"] == d["id"]]
        out.append((d, gpd.GeoSeries([g.buffer(1).union_all()], crs=crs), g.geometry.loc[g["pop_65plus"].idxmax()].centroid))
    return out


def draw(facts, crs, path=MAP, width=1100):
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "Noto Sans CJK JP", "sans-serif"]
    m, stops, hosp = (gpd.read_file(PUBLIC / f"{n}.geojson").to_crs(crs) for n in ("mesh_metrics", "bus_stops", "hospitals"))
    m["district"] = m["district"].fillna("")
    x0, y0, x1, y1 = m.total_bounds
    fig, ax = plt.subplots(figsize=(9, 8.4))
    m.plot(ax=ax, color="#e6e6e6", edgecolor="#fff", linewidth=0.4)
    m[m["district"] != ""].plot(ax=ax, color="#d9641f", edgecolor="#fff", linewidth=0.4)
    stops.plot(ax=ax, color="#191919", markersize=7)
    hosp.plot(ax=ax, color="#1757ac", markersize=42, edgecolor="#fff", linewidth=0.8)
    for d, shape, p in outlines(facts, m, crs):  # 地区を隠さないよう、記号だけを置き、名前と人数は凡例に出す
        shape.boundary.plot(ax=ax, color="#191919", linewidth=1.6)
        ax.annotate(d["id"], (p.x, p.y), ha="center", va="center", fontsize=14, fontweight="bold", color="#fff",
                    bbox={"boxstyle": "round,pad=0.25", "fc": "#191919", "ec": "#fff", "lw": 1.5})
        ax.plot([], [], marker=f"${d['id']}$", ls="", color="#191919", markersize=11, label=f"{d['name']} {d['pop_65plus']:,}人")
    for color, size, name in (("#d9641f", 11, "取り上げた地区（人数は65歳以上）"), ("#e6e6e6", 11, "その他の、人が住むメッシュ")):
        ax.plot([], [], "s", color=color, markersize=size, label=name)
    ax.plot([], [], "o", color="#1757ac", markersize=8, label="病院・診療所")
    ax.plot([], [], "o", color="#191919", markersize=4, label="平日に便がある停留所")
    ax.legend(loc="lower left", fontsize=12, frameon=True, framealpha=1, edgecolor="none").set_zorder(10)
    ax.set_xlim(x0 - 500, x1 + 500)
    ax.set_ylim(y0 - 500, y1 + 500)
    ax.set_axis_off()
    fig.text(0.985, 0.015, "国土数値情報（国土交通省）を加工、GTFSデータ（君津市・日東交通）、地名 © OpenStreetMap contributors", ha="right", fontsize=8.5, color="#4a4a4a")
    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(path, dpi=width / 9)
    plt.close(fig)


def load():
    facts = json.loads((PUBLIC / "facts.json").read_text(encoding="utf-8"))
    spot = json.loads((PUBLIC / "spot_check.json").read_text(encoding="utf-8"))
    return facts, yaml.safe_load((ROOT / "cards" / "cards.yaml").read_text(encoding="utf-8")), spot


def main():
    facts, cards, spot = load()
    OUT.write_text(render(facts, cards, spot), encoding="utf-8")
    draw(facts, load_config()["region"]["projected_crs"])
    print(f"{OUT.name}：{len(facts['districts'])}枚")


if __name__ == "__main__":
    main()
