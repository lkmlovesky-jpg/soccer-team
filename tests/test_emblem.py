from types import SimpleNamespace as N
from soccer import emblem
from soccer.themes import THEMES


def test_initial_skips_fc():
    assert emblem.initial("FC 토요일") == "토"
    assert emblem.initial("seoul fc") == "S"
    assert emblem.initial("") == "F"


def test_every_theme_draws_an_emblem():
    for key, *_ in THEMES:
        team = N(skin=key, color1="#112233", color2="#ddeeff", name="FC <b>")
        assert emblem.png(team, 64)[:4] == b"\x89PNG"
        s = str(emblem.svg(team, 28, "엠블럼"))
        assert s.startswith("<svg") and "<b>" not in s


def test_every_mascot_draws():
    from soccer.mascots import MASCOTS
    for key, _ in MASCOTS:
        team = N(skin="k", color1=None, color2=None, name="FC", mascot=key)
        assert emblem.png(team, 48)[:4] == b"\x89PNG"
        assert "<polygon" in str(emblem.svg(team))
