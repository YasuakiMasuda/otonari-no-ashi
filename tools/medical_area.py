"""最寄りの候補に入れた市外の医療機関と、最寄りが市外になる人口： python -m tools.medical_area

pipeline.run と同じ道路網・同じ方法で最寄りの施設を求め、docs/data/medical_area.json に書く。公開している所要時間は変えない。
"""
import json
import sys

import geopandas as gpd
import numpy as np

from pipeline.access import load_roads, to_nearest
from pipeline.config import INTERIM, PUBLIC, load_config

OUT = PUBLIC / "medical_area.json"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    crs, speed = cfg["region"]["projected_crs"], cfg["walk_speed_m_per_min"]["elderly"]
    m = gpd.read_file(PUBLIC / "mesh_metrics.geojson").to_crs(crs)
    center = gpd.read_file(INTERIM / "mesh_population.geojson").set_index("mesh_id").loc[m["mesh_id"]].to_crs(crs).centroid
    med = gpd.read_file(INTERIM / "medical.geojson").to_crs(crs)
    med = med[med["used"]].reset_index(drop=True)
    outside = ~med["in_city"].to_numpy()
    out = {"note": "市外の施設は、市の境界から直線で buffer_km 以内にあるもの。outside_nearest は、最寄りの施設が市外になるメッシュ",
           "buffer_km": cfg["region"]["buffer_m"] // 1000, "facilities_used": len(med),
           "facilities_in_city": int((~outside).sum()), "facilities_outside": int(outside.sum()), "outside_nearest": {}}
    for roads, key, col in zip(load_roads(cfg), ("car", "walk_only"), ("car_min_to_hospital", "walk_only_min_to_hospital")):
        node, snap = roads.snap(center)
        cost, k, _ = to_nearest(roads, node, med, add_link=key == "walk_only")
        minutes = cost / 60 if key == "car" else (cost + snap) / speed
        if np.abs(minutes - m[col]).max() > 0.051:
            raise RuntimeError(f"{col} が公開値と合いません。先に python -m pipeline.run を実行してください")
        hit = outside[k]
        names = m.loc[hit, "pop_65plus"].groupby(med["name"].to_numpy()[k][hit]).agg(["size", "sum"]).sort_values("sum", ascending=False)
        out["outside_nearest"][key] = {"nearest_outside_meshes": int(hit.sum()), "pop_65plus": round(float(m.loc[hit, "pop_65plus"].sum()))}
        print(key, names.round(1).to_string())
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(OUT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
