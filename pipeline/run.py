"""全工程の実行： python -m pipeline.run"""
import datetime as dt
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

from . import access
from .area import load_area, load_city_areas
from .config import INTERIM, load_config
from .districts import build_places
from .fetch import fetch_all
from .gtfs import load_gtfs
from .medical import load_medical
from .network import build_network
from .population import load_population


def _save(gdf, name):
    gdf.to_file(INTERIM / f"{name}.geojson", driver="GeoJSON")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    INTERIM.mkdir(parents=True, exist_ok=True)
    crs = cfg["region"]["projected_crs"]

    print("[1/4] 生データ")
    paths = fetch_all(cfg)
    city, area = load_area(cfg, paths["boundary"])

    print("[2/4] 道路網・停留所・医療機関・人口")
    with ProcessPoolExecutor(2) as ex:
        nets = {k: ex.submit(build_network, k, area, crs, cfg["access"]["service_road_kmh"]) for k in ("drive", "walk")}
        stops, groups, gtfs_info = load_gtfs(cfg, paths["gtfs"], city)
        medical = load_medical(cfg, paths["medical"], city, area)
        pop = load_population(cfg, paths["population"])
        build_places(area, crs)
        nets = {k: f.result() for k, f in nets.items()}

    limit = cfg["region"]["feed_must_be_valid_until"]
    for f in gtfs_info["feeds"]:
        if f["end"] < limit:
            print(f"  警告: GTFS {f['id']} の有効期限 {f['end']} が {limit} より前です。新しい版に差し替えてください")

    print("[3/4] 保存")
    _save(stops, "stops")
    _save(groups, "stop_groups")
    _save(medical, "medical")
    _save(pop, "mesh_population")
    _save(load_city_areas(cfg, paths["former_boundary"]).to_crs(4326), "city_areas")
    in_city = medical[medical["in_city"]]
    files = [*paths["gtfs"].values(), paths["population"], paths["medical"], paths["boundary"], paths["former_boundary"]]
    manifest = {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "raw_files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        "gtfs": gtfs_info,
        "stops": {
            "stops": len(stops),
            "stops_in_city": int(stops["in_city"].sum()),
            "groups": len(groups),
            "groups_in_city": int(groups["in_city"].sum()),
        },
        "medical": {
            "in_city_hospitals": int((in_city["class"] == 1).sum()),
            "in_city_clinics": int((in_city["class"] == 2).sum()),
            "in_city_used": int(in_city["used"].sum()),
            "area_total": len(medical),
            "area_used": int(medical["used"].sum()),
        },
        "population": {
            "meshes": len(pop),
            "total": round(float(pop["pop_total"].sum())),
            "over65": round(float(pop["pop_65plus"].sum())),
        },
        "network": nets,
    }
    text = json.dumps(manifest, ensure_ascii=False, indent=2)
    (INTERIM / "manifest.json").write_text(text, encoding="utf-8")
    print(text)

    print("[4/4] 所要時間と集計")
    access.main()


if __name__ == "__main__":
    main()
