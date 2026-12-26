"""所要時間の計算に使う道路網。道の途中にも一定間隔で点を置き、交差点ではなく最寄りの道に紐づける。"""
import numpy as np
import osmnx as ox
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString

from .config import INTERIM

# 家・施設・停留所を紐づけない道（通行はできる）。自動車専用道路とトンネルは沿道から出入りできない。
# 山道などに紐づけると、建物の裏手から遠回りする経路になる（例：永峯医院の裏の山道）。
NO_ACCESS = {"motorway", "motorway_link", "path", "track", "steps", "footway", "pedestrian", "cycleway", "bridleway", "corridor"}


def _tags(v):
    return set(v) if isinstance(v, list) else {v}


def _accessible(d):
    return not (_tags(d.get("highway")) & NO_ACCESS) and _tags(d.get("tunnel")) <= {None, "no"}


def _canonical(line):
    """往復の道が同じ点を共有するよう、線の向きをそろえる。"""
    c = np.round(np.asarray(line.coords)[:, :2], 2)
    return (c, False) if tuple(map(tuple, c)) <= tuple(map(tuple, c[::-1])) else (c[::-1], True)


class Roads:
    """G は平面直角座標のグラフ。weight は辺の重み（m または 秒）の属性名。"""

    def __init__(self, G, weight, step_m):
        ids = list(G.nodes)
        pos = {n: i for i, n in enumerate(ids)}
        node_xy = np.array([(G.nodes[n]["x"], G.nodes[n]["y"]) for n in ids], dtype=float)
        lines, chains, edges = [], {}, []
        count, total = [], len(ids)
        for u, v, d in G.edges(data=True):
            line = d.get("geometry") or LineString([node_xy[pos[u]], node_xy[pos[v]]])
            c, flipped = _canonical(line)
            key = c.tobytes()
            if key not in chains:
                k = max(1, int(np.ceil(shapely.LineString(c).length / step_m)))
                chains[key] = (total, k, len(lines))
                lines.append(LineString(c))
                count.append(k)
                total += k - 1
            edges.append((pos[u], pos[v], key, flipped, float(d[weight]), _accessible(d)))

        # 道の途中の点（端点を除き、等間隔）
        rep = np.repeat(np.arange(len(lines)), np.array(count) - 1)
        frac = np.concatenate([np.arange(1, k) / k for k in count]) if total > len(ids) else np.array([])
        mid = shapely.get_coordinates(shapely.line_interpolate_point(np.array(lines)[rep], frac, normalized=True))
        self.xy = np.vstack([node_xy, mid])
        self.n = total

        src, dst, w, open_ = [], [], [], np.zeros(total, dtype=bool)
        for a, b, key, flipped, cost, ok in edges:
            first, k, _ = chains[key]
            inner = list(range(first, first + k - 1))
            path = [a, *(inner[::-1] if flipped else inner), b]
            src += path[:-1]
            dst += path[1:]
            w += [cost / k] * k
            if ok:
                open_[path] = True
        self._from, self._to, self._w = np.array(src), np.array(dst), np.maximum(w, 1e-9)
        self._open = np.flatnonzero(open_)
        self._tree = cKDTree(self.xy[self._open])

    @classmethod
    def load(cls, kind, crs, step_m):
        G = ox.project_graph(ox.load_graphml(INTERIM / f"{kind}.graphml"), to_crs=crs)
        return cls(G, {"drive": "travel_time", "walk": "length"}[kind], step_m)

    def snap(self, points):
        """各点に最も近い道路上の点の番号と、そこまでの直線距離（m）。"""
        dist, i = self._tree.query(np.column_stack([points.x, points.y]))
        return self._open[i], dist

    def stop_candidates(self):
        """家や施設を紐づけられる道路上の点（x, y）。"""
        return self.xy[self._open]

    def nearest(self, nodes, link_cost=None):
        """全ての点 → 最寄り施設の最小コストと、その施設の番号（nodes の並び順）。

        施設に「向かう」向きを測るため、向きを反転して施設側から探索する。link_cost は施設と道路の間のコスト。
        """
        k = len(nodes)
        link = np.maximum(np.zeros(k) if link_cost is None else link_cost, 1e-9)
        r = np.concatenate([self._to, self.n + np.arange(k)])
        c = np.concatenate([self._from, np.asarray(nodes)])
        w = np.concatenate([self._w, link])
        # 並行する道は最短のものを使う（疎行列は重複を合計してしまうため先にまとめる）
        order = np.lexsort((w, c, r))
        r, c, w = r[order], c[order], w[order]
        keep = np.r_[True, (np.diff(r) != 0) | (np.diff(c) != 0)]
        m = csr_matrix((w[keep], (r[keep], c[keep])), shape=(self.n + k,) * 2)
        d, _, s = dijkstra(m, indices=self.n + np.arange(k), min_only=True, return_predecessors=True)
        return d[: self.n], s[: self.n] - self.n
