"""팀 엠블럼. 우선순위: 올린 이미지(Team.crest) > 고른 백호 그림(Team.mascot) > 기본 백호."""
import io
import os
from markupsafe import Markup, escape
from PIL import Image

_DIR = os.path.join(os.path.dirname(__file__), "static", "emblem")
# (Team.mascot 값, 이름, 파일). 첫 줄이 기본.
BAEKHO = [("", "기본", "baekho.png"), ("b2", "포효", "baekho2.png"), ("b3", "갈기", "baekho3.png"),
          ("b4", "옆모습", "baekho4.png"), ("b5", "질주", "baekho5.png"), ("b6", "육중", "baekho6.png"),
          ("b7", "정면", "baekho7.png")]
KEYS = {k for k, _, _ in BAEKHO if k}
_FILES = {k: f for k, _, f in BAEKHO}
_cache = {}


def _file(team):
    key = getattr(team, "mascot", None) if team is not None else None
    return _FILES.get(key if key in KEYS else "")


def _bytes(name):
    if name not in _cache:
        with open(os.path.join(_DIR, name), "rb") as f:
            _cache[name] = f.read()
    return _cache[name]


def kind(team):
    """'crest'(올린 이미지) / 'baekho'(고른 백호) / 'default'(기본 백호)."""
    if team is not None and getattr(team, "crest_png", None):
        return "crest"
    if team is not None and getattr(team, "mascot", None) in KEYS:
        return "baekho"
    return "default"


def svg(team, size=28, label=None):
    """웹용 엠블럼 <img>."""
    from flask import url_for
    alt = escape(label) if label else ""
    if kind(team) == "crest" and getattr(team, "id", None):
        src = url_for("views.team_crest", tid=team.id, v=team.crest_v)
    else:
        src = url_for("static", filename="emblem/" + _file(team))
    return Markup(f'<img class="emblem" src="{src}" width="{size}" height="{size}" alt="{alt}">')


def draw(image, cx, cy, size, team):
    """Pillow 이미지에 엠블럼을 (cx, cy) 중심, size 상자 안에 맞춰 붙임."""
    data = team.crest_png if kind(team) == "crest" else _bytes(_file(team))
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
    return SimpleNamespace(skin=getattr(team, "skin", None), color1=None, color2=None,
                           name=getattr(team, "name", ""), mascot=key or None, crest_png=None, id=None)
