"""人が地図アプリで照合する10地点の表： python -m tools.make_spot_check

地図アプリの値が空欄なら、計算値で表を作り直す（地点は変えない）。記入があれば、差を計算して書き込む。
合否は徒歩の距離だけで見る。車は信号・駐車などを含まない下限値なので、差を記録するだけにする。
"""
import sys

import geopandas as gpd
import numpy as np
import pandas as pd

from pipeline.access import load_roads
from pipeline.config import INTERIM, PUBLIC, ROOT, load_config

OUT = ROOT / "docs" / "spot_check.csv"
MANUAL = ["map_car_min", "map_walk_dist_m", "reason_if_over_30pct"]
RESULT = ["car_diff_min", "car_diff_pct", "walk_diff_pct", "walk_ok_within_30pct"]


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


def add_result(df):
    """差 = 計算値 − 地図アプリの値。%は地図アプリの値に対する割合。"""
    car, walk = (pd.to_numeric(df[c], errors="coerce").replace(0, np.nan) for c in MANUAL[:2])
    df["car_diff_min"] = (df["calc_car_min"] - car).round(1)
    df["car_diff_pct"] = ((df["calc_car_min"] / car - 1) * 100).round(0)
    df["walk_diff_pct"] = ((df["calc_walk_dist_m"] / walk - 1) * 100).round(0)
    df["walk_ok_within_30pct"] = (df["walk_diff_pct"].abs() <= 30).map({True: "OK", False: "要理由"}).where(walk.notna(), "")
    return df


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    old = pd.read_csv(OUT, dtype={"mesh_id": str}) if OUT.exists() else None
    if old is not None and old[MANUAL].notna().any().any():
        out = add_result(old)
        out.to_csv(OUT, index=False, encoding="utf-8-sig")
        print(out[["no", "area", *MANUAL[:2], *RESULT]].to_string(index=False))
        return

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
            before = old[f"prev_{name}"].fillna(old[name]) if f"prev_{name}" in old else old[name]
            out[f"prev_{name}"] = before.where(before != out[name], "")
        out[f"{key}_route_url"] = [
            f"https://www.google.com/maps/dir/?api=1&origin={a},{b}&destination={med_ll[i].y:.6f},{med_ll[i].x:.6f}&travelmode={mode}"
            for a, b, i in zip(out["lat"], out["lon"], dest)
        ]
    for c in MANUAL[:2] + RESULT + MANUAL[2:]:
        out[c] = ""
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(out[[c for c in out if "url" not in c and c not in MANUAL + RESULT]].to_string(index=False))


if __name__ == "__main__":
    main()
