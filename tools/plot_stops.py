"""停留所・人口・医療機関の重なりを目視確認する図を作る： python -m tools.plot_stops"""
import logging

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.pyplot as plt

from pipeline.config import INTERIM, ROOT, load_config

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)  # 無いフォントの警告を抑える
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "Noto Sans CJK JP", "sans-serif"]


def main():
    crs = load_config()["region"]["projected_crs"]
    pop, grp, med = (gpd.read_file(INTERIM / f"{n}.geojson").to_crs(crs) for n in ("mesh_population", "stop_groups", "medical"))
    fig, ax = plt.subplots(figsize=(11, 10))
    pop.plot(ax=ax, column="pop_65plus", cmap="Greys", vmax=300, legend=True,
             legend_kwds={"label": "65歳以上人口（2025年推計、人/メッシュ）", "shrink": 0.6})
    for ids, color, label in (("community", "#0072B2", "コミュニティバスのみ"), ("local", "#E69F00", "路線バスのみ"),
                              ("community,local", "#009E73", "両方")):
        g = grp[grp["feeds"] == ids]
        g.plot(ax=ax, color=color, markersize=16, label=f"{label}（{len(g)}）")
    m = med[med["used"]]
    m.plot(ax=ax, color="#D55E00", marker="+", markersize=45, label=f"病院・一般診療所（{len(m)}）")
    x0, y0, x1, y1 = pop.total_bounds
    ax.set_xlim(x0 - 5000, x1 + 5000)
    ax.set_ylim(y0 - 5000, y1 + 5000)
    ax.set_axis_off()
    ax.legend(loc="lower right")
    ax.set_title("君津市：統合後の停留所と65歳以上人口（確認用）")
    out = ROOT / "docs" / "images" / "stops_check.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110, bbox_inches="tight")

    # 停留所から直線500m以内（重心）に住む65歳以上人口の割合。目視の裏づけ
    d = gpd.sjoin_nearest(gpd.GeoDataFrame(pop[["pop_65plus"]], geometry=pop.centroid, crs=crs), grp[["geometry"]], distance_col="d")
    d = d[~d.index.duplicated()]
    for r in (500, 1000):
        near = d.loc[d["d"] <= r, "pop_65plus"].sum()
        print(f"停留所から直線{r}m以内の65歳以上人口: {near:.0f}人 / {d['pop_65plus'].sum():.0f}人 ({near / d['pop_65plus'].sum():.1%})")
    far = d.loc[d["d"] > 3000, "pop_65plus"]
    print(f"停留所から直線3km超の65歳以上人口: {far.sum():.0f}人 ({far.sum() / d['pop_65plus'].sum():.1%})、{len(far)}メッシュ")
    s = gpd.read_file(INTERIM / "stops.geojson")
    print("平日0便の停留所:", (s["trips_weekday"] == 0).sum(), "/ グループ:", (grp["trips_weekday"] == 0).sum())


if __name__ == "__main__":
    main()
