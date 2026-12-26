import geopandas as gpd
import pytest

from pipeline.config import INTERIM, load_config


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def layer():
    """data/interim の成果物を読む。未生成なら、その理由を示してスキップする。"""
    cache = {}

    def _read(name):
        if name not in cache:
            path = INTERIM / f"{name}.geojson"
            if not path.exists():
                pytest.skip(f"{path.name} がありません。先に python -m pipeline.run を実行してください")
            cache[name] = gpd.read_file(path)
        return cache[name]

    return _read
