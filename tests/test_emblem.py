from types import SimpleNamespace as N
from soccer import emblem


def test_default_is_baekho():
    base = N(skin="", color1=None, color2=None, name="FC", mascot=None, crest_png=None)
    assert emblem._spec(base) == ("file", "baekho.png") and emblem.png(base, 64)[:4] == b"\x89PNG"


def test_every_baekho_draws_and_old_keys_fall_back():
    for key, _, _ in emblem.BAEKHO:
        team = N(skin="k", color1=None, color2=None, name="FC", mascot=key or None, crest_png=None)
        assert emblem.png(team, 48)[:4] == b"\x89PNG"
    old = N(skin="", color1=None, color2=None, name="FC", mascot="tiger", crest_png=None)
    assert emblem._spec(old) == ("file", "baekho.png")
    purple = N(skin="", color1=None, color2=None, name="FC", mascot="b1p", crest_png=None)
    assert emblem._spec(purple) == ("tint", "b1", "#470a45") and emblem.png(purple, 48)[:4] == b"\x89PNG"


def test_baekho_follows_theme_color(client=None):
    from PIL import Image
    import io
    purple = N(skin="k", color1=None, color2=None, name="FC", mascot="b2", crest_png=None)
    green = N(skin="", color1=None, color2=None, name="FC", mascot="b2", crest_png=None)
    team_c = N(skin="c", color1="#b3142b", color2=None, name="FC", mascot="b2", crest_png=None)
    assert emblem.ink(purple) == "#38003c" and emblem.ink(green) == "#0b6b37" and emblem.ink(team_c) == "#b3142b"
    a = Image.open(io.BytesIO(emblem.png(purple, 64))).convert("RGB").getcolors(10000)
    b = Image.open(io.BytesIO(emblem.png(green, 64))).convert("RGB").getcolors(10000)
    assert a != b


def test_classic_baekho_is_fixed_color():
    a = N(skin="k", color1=None, color2=None, name="FC", mascot="b2c", crest_png=None)
    b = N(skin="", color1=None, color2=None, name="FC", mascot="b2c", crest_png=None)
    assert emblem.png(a, 48) == emblem.png(b, 48)
    assert emblem._spec(a) == ("file", "baekho2c.png")
