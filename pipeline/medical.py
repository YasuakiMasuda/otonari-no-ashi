"""医療機関（病院・一般診療所）の抽出。"""
from .fetch import read_geojson


def excluded_reason(names, patterns):
    """名称から除外理由を返す。該当しなければ空文字。patterns は {理由: [名称の一部, ...]} で、先に書いた理由を優先。"""
    def find(name):
        return next((r for r, ps in patterns.items() if any(p in name for p in ps)), "")

    return names.fillna("").map(find)


def load_medical(cfg, path, city, area):
    m = cfg["medical"]
    g = read_geojson(path).to_crs(cfg["region"]["projected_crs"])
    g["class"] = g["P04_001"].astype(int)
    g = g[g["class"].isin(m["classes"]) & g.within(area)]
    g = g.rename(columns={"P04_002": "name", "P04_003": "address", "P04_004": "departments"})
    g["in_city"] = g.within(city)
    g["excluded_reason"] = excluded_reason(g["name"], m["excluded_name_patterns"])
    g["used"] = (g["excluded_reason"] == "") | (not m["exclude_restricted"])
    cols = ["class", "name", "address", "departments", "in_city", "excluded_reason", "used", "geometry"]
    return g[cols].to_crs(4326).reset_index(drop=True)
