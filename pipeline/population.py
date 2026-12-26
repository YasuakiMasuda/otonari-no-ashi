"""500mメッシュ別将来推計人口 → 対象市のメッシュ。"""
from .fetch import read_geojson


def load_population(cfg, path):
    y = cfg["sources"]["population"]["year"]
    g = read_geojson(path)
    # 市境のメッシュは "12225_12206" のように複数コードを持つ。二重計上を避け、先頭の市に割り当てる
    g = g[g["SHICODE"].astype(str).str[:5] == cfg["region"]["city_code"]]
    # PT00/PTC は秘匿メッシュの人口を合算先に足した値。秘匿側は0なので、合計は保たれる
    g = g.rename(columns={"MESH_ID": "mesh_id", f"PT00_{y}": "pop_total", f"PTC_{y}": "pop_65plus"})
    g["mesh_id"] = g["mesh_id"].astype(str)
    g = g[g["pop_total"] > 0]
    return g[["mesh_id", "pop_total", "pop_65plus", "geometry"]].to_crs(4326).reset_index(drop=True)
