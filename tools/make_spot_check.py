"""人が地図アプリで照合する10地点の表： python -m tools.make_spot_check

何度実行してもよい。人が記入した列（MANUAL）は残し、計算値と差を更新する。地点は変えない。
徒歩は、距離の記入があれば距離で、なければ「地図アプリの徒歩の分 × 一般の歩行速度（80m/分）」の概算で比べる。
合否は徒歩だけで見る：±30%以内、または500m未満の地点は±100m以内。車は信号・乗降を含まない下限値なので、差を記録するだけにする。
"""
import json
import sys

import geopandas as gpd
import numpy as np
import pandas as pd

from pipeline.access import load_roads
from pipeline.config import INTERIM, PUBLIC, ROOT, load_config
from tools import make_numbers

OUT = ROOT / "docs" / "spot_check.csv"
MANUAL = ["map_car_min", "map_walk_min", "map_walk_dist_km", "reason_if_over_30pct"]
EST_M, EST_PCT = "walk_est_m_概算（80m/分で換算）", "walk_diff_pct_概算（80m/分で換算）"
RESULT = ["map_walk_dist_m", "car_diff_min", "car_diff_pct", EST_M, EST_PCT, "walk_diff_pct", "walk_judgement"]


def choose(m):
    """中心部4・郊外2・東側3・道路から遠い1。各区分で65歳以上人口の順位を等間隔に取り、恣意的に選ばない。"""
    ok = m[~m["low_confidence"]]
    lon = ok.geometry.bounds["minx"]
    groups = [
        ("中心部", ok[(lon < 139.96) & (ok["pop_65plus"] >= 100)], 4),
        ("郊外", ok[(lon >= 139.96) & (lon < 140.05) & (ok["pop_65plus"] >= 20)], 2),
        ("東側", ok[(lon >= 140.05) & (ok["pop_65plus"] >= 20)], 3),
        ("道路から遠い", m[m["low_confidence"]], 1),
    ]
    picked = []
    for name, g, k in groups:
        g = g.sort_values(["pop_65plus", "mesh_id"], ascending=False)
        picked.append(g.iloc[[int(len(g) * i / k) for i in range(k)]].assign(area=name))
    return pd.concat(picked)


def add_result(df, speed=80):
    """差 = 計算値 − 地図アプリの値。%は地図アプリの値に対する割合。"""
    num = lambda c: pd.to_numeric(df[c], errors="coerce").replace(0, np.nan)
    car, est, calc = num("map_car_min"), num("map_walk_min") * speed, df["calc_walk_dist_m"]
    df["map_walk_dist_m"] = dist = num("map_walk_dist_km") * 1000
    df["car_diff_min"] = (df["calc_car_min"] - car).round(1)
    df["car_diff_pct"] = ((df["calc_car_min"] / car - 1) * 100).round(0)
    df[EST_M], df[EST_PCT] = est, ((calc / est - 1) * 100).round(1)
    df["walk_diff_pct"] = ((calc / dist - 1) * 100).round(1)
    ref = dist.fillna(est)
    ok = ((calc / ref - 1).abs() <= 0.3) | ((ref < 500) & ((calc - ref).abs() <= 100))
    df["walk_judgement"] = (ok.map({True: "OK", False: "外れ"}) + dist.isna().map({True: "（概算）", False: ""})).where(ref.notna(), "")
    return df


def summarize(df):
    """画面とカードで使う、照合の要約。"""
    d, car = -df["car_diff_min"].dropna(), {}  # 地図アプリ − 計算値
    if len(d):
        car = {"car_map_longer_points": f"{(d > 0).sum()}地点", "car_map_shorter_points": f"{(d < 0).sum()}地点",
               "car_map_longer_least_min": float(d[d > 0].min()), "car_map_longer_most_min": float(d[d > 0].max()),
               "car_map_shorter_most_min": float(-d.min()) if d.min() < 0 else 0.0, "car_map_minus_calc_median_min": round(float(d.median()), 1)}
    j = df["walk_judgement"].fillna("")
    ng = df[j.str.startswith("外れ")]
    ratio = ng["calc_walk_dist_m"] / ng["map_walk_dist_m"].fillna(ng[EST_M])
    return {"points": f"{len(df)}地点", **car, "walk_ok_points": f"{j.str.startswith('OK').sum()}地点", "walk_ng_points": f"{j.str.startswith('外れ').sum()}地点",
            "walk_ng_no": [int(x) for x in ng["no"]],
            "walk_ng_calc_over_map": {str(k): f"{v:.0%}" for k, v in zip(ng["no"], ratio)},  # 計算した距離 ÷ 地図アプリの距離
            "walk_uses_estimate": bool(j.str.contains("概算").any())}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    old = pd.read_csv(OUT, dtype={"mesh_id": str}) if OUT.exists() else None
    cfg = load_config()
    crs = cfg["region"]["projected_crs"]
    m = gpd.read_file(PUBLIC / "mesh_metrics.geojson").to_crs(crs)
    p = choose(m) if old is None else m.set_index("mesh_id").loc[old["mesh_id"]].reset_index().assign(area=old["area"])
    med = gpd.read_file(INTERIM / "medical.geojson").to_crs(crs)
    med = med[med["used"]].reset_index(drop=True)
    center = p.centroid
    ll, med_ll = center.to_crs(4326), med.to_crs(4326).geometry
    out = pd.DataFrame({"no": range(1, len(p) + 1), "area": p["area"].values, "mesh_id": p["mesh_id"].values,
                        "lat": ll.y.round(6).values, "lon": ll.x.round(6).values,
                        "calc_car_min": p["car_min_to_hospital"].values, "calc_walk_dist_m": p["walk_only_dist_m"].values.astype(int),
                        "snap_m_included_in_walk": p["snap_dist_m"].values.astype(int)})
    for roads, key, mode in zip(load_roads(cfg), ("car", "walk"), ("driving", "walking")):
        nodes, link = roads.snap(med.geometry)
        dest = roads.nearest(nodes, link if key == "walk" else None)[1][roads.snap(center)[0]]
        name = f"{key}_destination"
        out[name] = med["name"].iloc[dest].values
        if old is not None:  # 行き先が変わった地点だけ、前の行き先を残す
            before = old[f"prev_{name}"].astype(object).fillna(old[name]) if f"prev_{name}" in old else old[name]
            out[f"prev_{name}"] = before.where(before != out[name], "")
        out[f"{key}_route_url"] = [
            f"https://www.google.com/maps/dir/?api=1&origin={a},{b}&destination={med_ll[i].y:.6f},{med_ll[i].x:.6f}&travelmode={mode}"
            for a, b, i in zip(out["lat"], out["lon"], dest)
        ]
    for c in MANUAL:
        out[c] = old[c] if old is not None and c in old else np.nan
    out = add_result(out, cfg["walk_speed_m_per_min"]["general"])
    out = out[[c for c in out if c not in MANUAL + RESULT] + MANUAL[:3] + RESULT + MANUAL[3:]]
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    (PUBLIC / "spot_check.json").write_text(json.dumps(summarize(out), ensure_ascii=False, indent=2), encoding="utf-8")
    print(out[["no", "calc_car_min", "map_car_min", "car_diff_min", "car_diff_pct", "calc_walk_dist_m", "map_walk_dist_m", "walk_diff_pct", "walk_judgement"]].to_string(index=False))
    make_numbers.main()
    print("文章の件数が合っているかは python -m tools.check_numbers で確かめてください")


if __name__ == "__main__":
    main()
