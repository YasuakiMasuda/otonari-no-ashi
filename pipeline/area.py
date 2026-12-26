"""市域と、市外バッファを含む対象範囲。"""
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
