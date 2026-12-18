from types import SimpleNamespace as N
from soccer import emblem


def test_default_is_baekho():
    base = N(skin="", color1=None, color2=None, name="FC", mascot=None, crest_png=None)
    assert emblem.kind(base) == "default" and emblem.png(base, 64)[:4] == b"\x89PNG"


def test_every_baekho_draws_and_old_keys_fall_back():
    for key, _, _ in emblem.BAEKHO:
        team = N(skin="k", color1=None, color2=None, name="FC", mascot=key or None, crest_png=None)
        assert emblem.png(team, 48)[:4] == b"\x89PNG"
    old = N(skin="", color1=None, color2=None, name="FC", mascot="tiger", crest_png=None)
    assert emblem.kind(old) == "default"
