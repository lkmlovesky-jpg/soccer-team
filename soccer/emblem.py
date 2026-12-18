"""팀 엠블럼. 우선순위: 올린 이미지(Team.crest) > 고른 12지 동물(Team.mascot) > 기본 백호 그림.

12지 동물은 mascots.py 도형을 테마 색으로 칠해서 웹(SVG)과 카드(Pillow)에 같은 모양으로 그림.
"""
import io
import os
from markupsafe import Markup, escape
from PIL import Image, ImageDraw
from . import mascots

DEFAULT = os.path.join(os.path.dirname(__file__), "static", "emblem", "baekho.png")
_default_png = None


def _default():
    global _default_png
    if _default_png is None:
        with open(DEFAULT, "rb") as f:
            _default_png = f.read()
    return _default_png


def kind(team):
    """'crest'(올린 이미지) / 'mascot'(12지) / 'default'(백호)."""
    if team is not None and getattr(team, "crest_png", None):
        return "crest"
    if team is not None and getattr(team, "mascot", None) in mascots.KEYS:
        return "mascot"
    return "default"


def _team_colors(team):
    from .themes import valid_color
    skin = (getattr(team, "skin", "") or "") if team else ""
    return (skin, valid_color(getattr(team, "color1", None)) or "#1d2d63",
            valid_color(getattr(team, "color2", None)) or "#d63a3a")


def _mascot_layers(team):
    skin, c1, c2 = _team_colors(team)
    h, l, k, a = mascots.palette(skin, c1, c2)
    colors = {"H": h, "L": l, "K": k, "A": a, "R": "#e2473b"}
    parts = mascots.shapes(team.mascot)
    return [(k, pts, .14) for role, pts in parts if role != "K"] + [(colors[role], pts, 0) for role, pts in parts]


def svg(team, size=28, label=None):
    """웹용 엠블럼 (<img> 또는 <svg>)."""
    from flask import url_for
    alt = escape(label) if label else ""
    k = kind(team)
    if k == "mascot":
        aria = f'role="img" aria-label="{alt}"' if label else 'aria-hidden="true"'
        out = []
        for color, pts, sw in _mascot_layers(team):
            p = " ".join(f"{x:.3f},{y:.3f}" for x, y in pts)
            extra = f' stroke="{color}" stroke-width="{sw}" stroke-linejoin="round"' if sw else ""
            out.append(f'<polygon points="{p}" fill="{color}"{extra}/>')
        return Markup(f'<svg class="emblem" viewBox="-1.2 -1.2 2.4 2.4" width="{size}" height="{size}" {aria}>{"".join(out)}</svg>')
    if k == "crest" and getattr(team, "id", None):
        src = url_for("views.team_crest", tid=team.id, v=team.crest_v)
    else:
        src = url_for("static", filename="emblem/baekho.png")
    return Markup(f'<img class="emblem" src="{src}" width="{size}" height="{size}" alt="{alt}">')


def draw(image, cx, cy, size, team):
    """Pillow 이미지에 엠블럼을 (cx, cy) 중심, size 상자 안에 맞춰 붙임."""
    if kind(team) == "mascot":
        s = 4 * size
        k = s / 2.4
        layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for color, pts, sw in _mascot_layers(team):
            xy = [(s / 2 + x * k, s / 2 + y * k) for x, y in pts]
            d.polygon(xy, fill=color)
            if sw:
                d.line(xy + [xy[0], xy[1]], fill=color, width=max(1, round(sw * k)), joint="curve")
        img = layer.resize((size, size), Image.LANCZOS)
    else:
        data = team.crest_png if kind(team) == "crest" else _default()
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
    """팀 설정 미리보기: 팀 테마·색은 그대로, 엠블럼만 바꾼 값 (올린 이미지는 빼고)."""
    from types import SimpleNamespace
    return SimpleNamespace(skin=getattr(team, "skin", None), color1=getattr(team, "color1", None),
                           color2=getattr(team, "color2", None), name=getattr(team, "name", ""),
                           mascot=key or None, crest_png=None, id=None)
