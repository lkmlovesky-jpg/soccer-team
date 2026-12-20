"""운영 서버에는 numpy가 없으므로 테마 색 엠블럼은 Pillow만으로 그려져야 함."""
import sys

from config import TestConfig
from soccer import create_app


def test_tinted_emblem_without_numpy(monkeypatch):
    monkeypatch.setitem(sys.modules, "numpy", None)  # import numpy 하면 실패하게
    from soccer import emblem
    emblem._cache.clear()
    c = create_app(TestConfig).test_client()
    for key in ("b1", "b2", "b7"):
        r = c.get(f"/emblem/{key}.png?c=38003c")
        assert r.status_code == 200 and r.data[:4] == b"\x89PNG"
