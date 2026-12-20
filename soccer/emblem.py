"""팀 엠블럼. 우선순위: 올린 이미지(Team.crest) > 고른 백호 그림(Team.mascot) > 기본 백호."""
import io
import os
from markupsafe import Markup, escape
from PIL import Image

_DIR = os.path.join(os.path.dirname(__file__), "static", "emblem")
# (Team.mascot 값, 이름, 파일). 첫 줄이 기본.
BAEKHO = [("b1", "기본", "baekho.png"), ("b2", "포효", "baekho2.png"), ("b3", "갈기", "baekho3.png"),
          ("b4", "옆모습", "baekho4.png"), ("b5", "질주", "baekho5.png"), ("b6", "육중", "baekho6.png"),
          ("b7", "정면", "baekho7.png")]
# 같은 6종을 기본 백호 색(남색·크림·청록)으로 칠한 고정 그림. 테마를 따라가지 않음.
BAEKHO_CLASSIC = [("b1c", "기본", "baekho.png")] + [(k + "c", n, f.replace(".png", "c.png")) for k, n, f in BAEKHO[1:]]
# 같은 6종 원본 보라색 그림. 테마를 따라가지 않음.
# 기본 모양(b1p)은 원본이 없어 보라로 칠해서 씀.
PURPLE = "#470a45"
BAEKHO_PURPLE = [("b1p", "기본", "baekho.png")] + [(k + "p", n, f) for k, n, f in BAEKHO[1:]]
TINT_KEYS = {k for k, _, _ in BAEKHO}
KEYS = TINT_KEYS | {k for k, _, _ in BAEKHO_CLASSIC + BAEKHO_PURPLE}
_FILES = {k: f for k, _, f in BAEKHO + BAEKHO_CLASSIC + BAEKHO_PURPLE}
_cache = {}
# 새 백호(보라+흰색 두 색 그림)는 보라 부분을 테마 주색으로 바꿔 칠함. 팀 컬러(c)는 고른 주색.
INK = {"": "#0b6b37", "a": "#14532d", "b": "#0b6b37", "d": "#111111", "e": "#1f7a45", "k": "#38003c",
       "l": "#0c1a4d", "m": "#0a1f6e", "f": "#8e2f5c", "g": "#10223a", "h": "#1e4d2b", "i": "#3b2a8c", "j": "#0d0d0d"}


def ink(team):
    from .themes import DEFAULT_COLORS, valid_color
    skin = (getattr(team, "skin", "") or "") if team is not None else ""
    if skin == "c":
        return valid_color(getattr(team, "color1", None)) or DEFAULT_COLORS[0]
    return INK.get(skin, INK[""])


def tinted(key, color):
    """고른 백호 그림을 color로 칠한 PNG 바이트 (key는 KEYS 중 하나, color는 #rrggbb)."""
    ck = (key, color.lower())
    if ck not in _cache:
        # numpy 없이 Pillow만으로 칠함 (운영 서버에는 numpy가 없음)
        src = Image.open(io.BytesIO(_bytes(_FILES[key]))).convert("RGBA")
        r, g, b, alpha = src.split()
        lum = Image.merge("RGB", (r, g, b)).convert("L")
        hist = lum.histogram(mask=alpha.point(lambda v: 255 if v > 200 else 0))
        total, acc, dark = sum(hist), 0, 0
        for v, n in enumerate(hist):  # 어두운 쪽 2% 지점
            acc += n
            if total and acc >= total * 0.02:
                dark = v
                break
        span = max(1.0, 255 - dark)
        c = [int(color[i:i + 2], 16) for i in (1, 3, 5)]

        def lut(ch):
            return [round(255 * (1 - t) + ch * t) for t in (min(1.0, max(0.0, (255 - v) / span)) for v in range(256))]
        img = Image.merge("RGBA", (lum.point(lut(c[0])), lum.point(lut(c[1])), lum.point(lut(c[2])), alpha))
        buf = io.BytesIO()
        img.quantize(colors=32, method=Image.FASTOCTREE).save(buf, "PNG", optimize=True)
        _cache[ck] = buf.getvalue()
    return _cache[ck]


def _bytes(name):
    if name not in _cache:
        with open(os.path.join(_DIR, name), "rb") as f:
            _cache[name] = f.read()
    return _cache[name]


def kind(team):
    """'crest'(올린 이미지) / 'baekho'(고른 백호)."""
    if team is not None and getattr(team, "crest_png", None):
        return "crest"
    return "baekho"


def _spec(team):
    """('tint', key, color) 또는 ('file', 파일 이름). 고른 게 없거나 옛 값이면 기본 백호 원본."""
    key = getattr(team, "mascot", None) if team is not None else None
    if key in TINT_KEYS:
        return ("tint", key, ink(team))
    if key == "b1p":
        return ("tint", "b1", PURPLE)
    return ("file", _FILES[key] if key in KEYS else "baekho.png")


def svg(team, size=28, label=None):
    """웹용 엠블럼 <img>."""
    from flask import url_for
    alt = escape(label) if label else ""
    spec = _spec(team)
    if kind(team) == "crest" and getattr(team, "id", None):
        src = url_for("views.team_crest", tid=team.id, v=team.crest_v)
    elif spec[0] == "tint":
        src = url_for("views.emblem_image", key=spec[1], c=spec[2][1:])
    else:
        src = url_for("static", filename="emblem/" + spec[1])
    return Markup(f'<img class="emblem" src="{src}" width="{size}" height="{size}" alt="{alt}">')


def draw(image, cx, cy, size, team):
    """Pillow 이미지에 엠블럼을 (cx, cy) 중심, size 상자 안에 맞춰 붙임."""
    spec = _spec(team)
    data = (team.crest_png if kind(team) == "crest" else tinted(spec[1], spec[2]) if spec[0] == "tint"
            else _bytes(spec[1]))
    img = Image.open(io.BytesIO(data)).convert("RGBA")
    img.thumbnail((size, size), Image.LANCZOS)
    image.paste(img, (round(cx - img.width / 2), round(cy - img.height / 2)), img)


def png(team, size=256):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw(img, size / 2, size / 2, size, team)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def preview(team, key):
    """팀 설정 미리보기: 올린 이미지는 빼고 고른 백호만."""
    from types import SimpleNamespace
    return SimpleNamespace(skin=getattr(team, "skin", None), color1=getattr(team, "color1", None), color2=None,
                           name=getattr(team, "name", ""), mascot=key or None, crest_png=None, id=None)
