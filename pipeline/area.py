"""市域と、市外バッファを含む対象範囲。"""
import zipfile

import geopandas as gpd

from .fetch import read_geojson


def load_area(cfg, path):
    """(市域, バッファ込み範囲) を平面直角座標のポリゴンで返す。"""
    r = cfg["region"]
    b = read_geojson(path)
    b = b[b["N03_007"] == r["city_code"]].to_crs(r["projected_crs"])
    if b.empty:
        raise ValueError(f"行政区域データに市区町村コード {r['city_code']} がありません")
    city = b.buffer(0).union_all()
    return city, city.buffer(r["buffer_m"])


def load_city_areas(cfg, path):
    """市の5地区（合併前の町村の範囲）。1965年の行政区域データはシェープファイルだけで、座標系の記載がない（JGD2000の緯度経度）。"""
    r = cfg["region"]
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".shp"))
    g = gpd.read_file(f"zip://{path.as_posix()}!{name}", encoding="cp932").set_crs(6668, allow_override=True).to_crs(r["projected_crs"])
    g = g[(g["N03_003"] == r["former_county"]) & g["N03_004"].isin(r["city_areas"])]
    g["city_area"] = g["N03_004"].map(r["city_areas"])
    return g.dissolve("city_area")[["geometry"]].reset_index()
