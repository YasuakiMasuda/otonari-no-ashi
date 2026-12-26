"""生データの取得。data/raw/ に既にあるファイルは使い回す。"""
import zipfile
from concurrent.futures import ThreadPoolExecutor

import requests

from .config import RAW


def _download(url, path):
    print(f"  取得中: {path.name}")
    tmp = path.with_name(path.name + ".part")
    with requests.get(url, timeout=60, stream=True) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    if not zipfile.is_zipfile(tmp):
        tmp.unlink()
        raise RuntimeError(f"zipではない応答でした。手動で data/raw/ に置いてください: {url}")
    tmp.replace(path)
    return path


def _gtfs(src):
    # 日付つきの名前で手動配置されたファイルを優先。複数あれば名前順で最後（＝最新）
    found = sorted(RAW.glob(src["file_glob"]))
    path = found[-1] if found else RAW / f"gtfs_{src['id']}.zip"
    return path if path.exists() else _download(src["url"], path)


def _file(src):
    path = RAW / src["file"]
    return path if path.exists() else _download(src["url"], path)


def fetch_all(cfg):
    """{'gtfs': {id: path}, 'population': path, 'medical': path, 'boundary': path, 'former_boundary': path}"""
    RAW.mkdir(parents=True, exist_ok=True)
    s = cfg["sources"]
    with ThreadPoolExecutor(4) as ex:
        feeds = {g["id"]: ex.submit(_gtfs, g) for g in s["gtfs"]}
        files = {k: ex.submit(_file, s[k]) for k in ("population", "medical", "boundary", "former_boundary")}
        return {"gtfs": {k: f.result() for k, f in feeds.items()}, **{k: f.result() for k, f in files.items()}}


def read_geojson(zip_path, **kw):
    """zip内のgeojsonを読む（国土数値情報のzipは区切りが \\ のことがある）。"""
    import io

    import geopandas as gpd

    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".geojson"))
        return gpd.read_file(io.BytesIO(z.read(name)), **kw)
