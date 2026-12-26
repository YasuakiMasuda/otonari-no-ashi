"""人が地図アプリで照合する10地点の表を作る： python -m tools.make_spot_check

地図アプリの値の列は空欄で出力する。記入済みのファイルは上書きしない。
"""
import sys

import geopandas as gpd
import pandas as pd

from pipeline.access import _load, nearest_source, snap
from pipeline.config import INTERIM, PUBLIC, ROOT, load_config

OUT = ROOT / "docs" / "spot_check.csv"
BLANK = ["map_car_min", "map_walk_dist_m", "car_diff_pct", "walk_diff_pct", "reason_if_over_30pct"]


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


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if OUT.exists() and pd.read_csv(OUT)[BLANK].notna().any().any():
        sys.exit(f"{OUT.name} は記入済みです。作り直す場合は、先に別名で保存してください")
    crs = load_config()["region"]["projected_crs"]
    p = choose(gpd.read_file(PUBLIC / "mesh_metrics.geojson")).to_crs(crs)
    med = gpd.read_file(INTERIM / "medical.geojson").to_crs(crs)
    med = med[med["used"]].reset_index(drop=True)
    center = p.centroid
    ll, med_ll = center.to_crs(4326), med.to_crs(4326).geometry
    out = pd.DataFrame({"no": range(1, len(p) + 1), "area": p["area"].values, "mesh_id": p["mesh_id"].values,
                        "lat": ll.y.round(6).values, "lon": ll.x.round(6).values,
                        "calc_car_min": p["car_min_to_hospital"].values, "calc_walk_dist_m": p["walk_only_dist_m"].values.astype(int)})
    for kind, weight, key, mode in (("drive", "travel_time", "car", "driving"), ("walk", "length", "walk", "walking")):
        G = _load(kind, crs)
        nodes = snap(G, med.geometry)[0]
        _, src = nearest_source(G, nodes, weight)
        dest = [list(nodes).index(src[k]) for k in snap(G, center)[0]]
        out[f"{key}_destination"] = med["name"].iloc[dest].values
        out[f"{key}_route_url"] = [
            f"https://www.google.com/maps/dir/?api=1&origin={a},{b}&destination={med_ll[i].y:.6f},{med_ll[i].x:.6f}&travelmode={mode}"
            for a, b, i in zip(out["lat"], out["lon"], dest)
        ]
    for c in BLANK:
        out[c] = ""
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(out[["no", "area", "calc_car_min", "calc_walk_dist_m", "car_destination", "walk_destination"]].to_string(index=False))


if __name__ == "__main__":
    main()
