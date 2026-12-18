"""팀 테마별 오리지널 엠블럼. 같은 도형 정의로 웹(SVG)과 카톡 카드(Pillow)를 같이 그림.

좌표는 -1~1 정사각형 기준. 실제 리그 로고를 닮지 않게 기본 도형(방패·원·별·육각형)만 씀.
"""
import io
import math
import os
from markupsafe import Markup, escape
from PIL import Image, ImageDraw, ImageFont
from . import mascots

FONT = os.path.join(os.path.dirname(__file__), "static", "fonts", "BlackHanSans-Regular.ttf")


def _ngon(n, r, rot=-90, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(math.radians(rot + 360 * i / n)), cy + r * math.sin(math.radians(rot + 360 * i / n)))
            for i in range(n)]


def _star(r, cx=0.0, cy=0.0, inner=.45):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * inner
        a = math.radians(-90 + 36 * i)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


SHIELD = [(-.82, -.78), (.82, -.78), (.82, .05), (.55, .55), (0, .95), (-.55, .55), (-.82, .05)]
SHIELD_LOW = [(-.78, -.45), (.78, -.45), (.78, .15), (.52, .6), (0, .95), (-.52, .6), (-.78, .15)]
CROWN = [(-.62, -.5), (-.62, -.95), (-.31, -.68), (0, -1), (.31, -.68), (.62, -.95), (.62, -.5)]


def _layers(skin, c1, c2):
    """(종류, 도형, 채움, 테두리, 테두리 두께) 목록과 글자 (색, 크기, y)."""
    P, C = "poly", "circle"
    if skin == "a":  # 나이트 피치: 육각형
        return [(P, _ngon(6, .98, -90), "#0a120e", "#d4ff3a", .09), (P, _ngon(6, .74, -90), None, "#d4ff3a", .03)], ("#d4ff3a", 1.0, .06)
    if skin == "b":  # 클린 라이트: 둥근 네모
        return [(P, _ngon(4, 1.3, -45), "#0a7a3f", None, 0)], ("#ffffff", 1.05, .06)
    if skin == "c":  # 팀 컬러: 두 색 방패
        return [(P, SHIELD, c1, "#ffffff", .07), (P, [(0, -.78), (.82, -.78), (.82, .05), (.55, .55), (0, .95)], c2, None, 0),
                (P, SHIELD, None, "#ffffff", .07)], ("#ffffff", .95, .02)
    if skin == "d":  # 스코어보드: 각진 배지
        return [(P, [(-.95, -.7), (.95, -.7), (.95, .7), (-.95, .7)], "#111111", "#ffd400", .08),
                (P, [(-.95, .42), (.95, .42), (.95, .52), (-.95, .52)], "#ffd400", None, 0)], ("#ffd400", .95, -.05)
    if skin == "e":  # 소프트 잔디: 이중 원
        return [(C, .98, "#1f7f47", "#ffe27a", .07), (C, .76, None, "#ffffff", .03)], ("#ffffff", 1.0, .06)
    if skin == "k":  # 로열 퍼플: 왕관 얹은 방패
        return [(P, CROWN, "#04f5ff", None, 0), (P, SHIELD_LOW, "#38003c", "#e90052", .09),
                (P, [(-.78, -.28), (.78, -.45), (.78, -.33), (-.78, -.16)], "#04f5ff", None, 0)], ("#ffffff", .85, .3)
    if skin == "l":  # 스타 나이트: 별 고리
        stars = [(P, _star(.13, .86 * math.cos(math.radians(a)), .86 * math.sin(math.radians(a))), "#c9d3e6", None, 0)
                 for a in range(-90, 270, 45)]
        return [(C, .7, "#06123d", "#c9d3e6", .05)] + stars, ("#ffffff", .8, .05)
    if skin == "f":  # 선셋 매치: 해와 햇살
        rays = [(P, [(.62 * math.cos(math.radians(a - 7)), .62 * math.sin(math.radians(a - 7))),
                     (.98 * math.cos(math.radians(a)), .98 * math.sin(math.radians(a))),
                     (.62 * math.cos(math.radians(a + 7)), .62 * math.sin(math.radians(a + 7)))], "#ffb37a", None, 0)
                for a in range(0, 360, 30)]
        return rays + [(C, .66, "#b8333d", "#ffe3a3", .06)], ("#ffe3a3", .82, .05)
    if skin == "g":  # 아이스 블루: 마름모
        return [(P, _ngon(4, 1.0, -90), "#1665a3", "#d9ecfa", .07), (P, _ngon(4, .72, -90), None, "#ffffff", .03)], ("#ffffff", .85, .05)
    if skin == "h":  # 빈티지 클럽: 클래식 방패 + 띠
        return [(P, SHIELD, "#1e4d2b", "#c9a24a", .08),
                (P, [(-1, -.32), (1, -.32), (.9, -.12), (1, .08), (-1, .08), (-.9, -.12)], "#c9a24a", None, 0)], ("#f4ecd8", .8, .5)
    if skin == "i":  # 오로라 글래스: 겹친 원
        return [(C, .98, "#1a1446", "#7af0d0", .06), (C, .55, None, "#b69cff", .04)], ("#7af0d0", .95, .06)
    if skin == "j":  # 블랙 골드: 팔각형
        return [(P, _ngon(8, 1.0, -112.5), "#0d0d0d", "#c8a45a", .08), (P, _ngon(8, .78, -112.5), None, "#c8a45a", .025)], ("#c8a45a", .95, .06)
    # 기본: 원형 배지
    return [(C, .98, "#0b6b37", "#ffd400", .08)], ("#ffffff", 1.0, .06)


def initial(team_name):
    name = (team_name or "").strip()
    for p in ("F.C.", "FC", "fc", "Fc"):
        if name.startswith(p) and len(name) > len(p):
            name = name[len(p):].strip()
        if name.endswith(p) and len(name) > len(p):
            name = name[:-len(p)].strip()
    ch = (name or "F")[0]
    return ch.upper()


def _team_args(team):
    from .themes import valid_color
    skin = (getattr(team, "skin", "") or "") if team else ""
    c1 = valid_color(getattr(team, "color1", None)) or "#1d2d63"
    c2 = valid_color(getattr(team, "color2", None)) or "#d63a3a"
    return skin, c1, c2, initial(getattr(team, "name", ""))


def _mascot_layers(team, skin, c1, c2):
    """12지 동물을 고른 팀이면 [(채움, 도형)] 목록. 외곽선을 먼저 깔고 그 위에 칠함."""
    key = getattr(team, "mascot", None) if team else None
    if key not in mascots.KEYS:
        return None
    h, l, k, a = mascots.palette(skin, c1, c2)
    colors = {"H": h, "L": l, "K": k, "A": a, "R": "#e2473b"}
    parts = mascots.shapes(key)
    return [(k, pts, .14) for role, pts in parts if role != "K"] + [(colors[role], pts, 0) for role, pts in parts]


def svg(team, size=28, label=None):
    skin, c1, c2, ch = _team_args(team)
    aria = f'role="img" aria-label="{escape(label)}"' if label else 'aria-hidden="true"'
    if getattr(team, "crest_v", None) and getattr(team, "id", None):
        from flask import url_for
        src = url_for("views.team_crest", tid=team.id, v=team.crest_v)
        alt = escape(label) if label else ""
        return Markup(f'<img class="emblem" src="{src}" width="{size}" height="{size}" alt="{alt}">')
    mascot = _mascot_layers(team, skin, c1, c2)
    if mascot:
        out = []
        for color, pts, sw in mascot:
            p = " ".join(f"{x:.3f},{y:.3f}" for x, y in pts)
            extra = f' stroke="{color}" stroke-width="{sw}" stroke-linejoin="round"' if sw else ""
            out.append(f'<polygon points="{p}" fill="{color}"{extra}/>')
        return Markup(f'<svg class="emblem" viewBox="-1.2 -1.2 2.4 2.4" width="{size}" height="{size}" {aria}>{"".join(out)}</svg>')
    layers, (ink, fs, ty) = _layers(skin, c1, c2)
    out = []
    for kind, shape, fill, stroke, sw in layers:
        attrs = f'fill="{fill or "none"}"' + (f' stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"' if stroke else "")
        if kind == "circle":
            out.append(f'<circle r="{shape}" {attrs}/>')
        else:
            pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in shape)
            out.append(f'<polygon points="{pts}" {attrs}/>')
    out.append(f'<text y="{ty:.2f}" font-size="{fs}" fill="{ink}" text-anchor="middle" dominant-baseline="central" '
               f'font-family="\'Black Han Sans\',sans-serif">{escape(ch)}</text>')
    return Markup(f'<svg class="emblem" viewBox="-1.1 -1.1 2.2 2.2" width="{size}" height="{size}" {aria}>{"".join(out)}</svg>')


def draw(image, cx, cy, size, team):
    """Pillow 이미지에 엠블럼을 (cx, cy) 중심, 지름 size로 그림 (4배로 그려 줄여서 매끈하게)."""
    crest = getattr(team, "crest_png", None) if team else None
    if crest:  # 팀이 올린 엠블럼 이미지
        img = Image.open(io.BytesIO(crest)).convert("RGBA")
        img.thumbnail((size, size), Image.LANCZOS)
        image.paste(img, (round(cx - img.width / 2), round(cy - img.height / 2)), img)
        return
    skin, c1, c2, ch = _team_args(team)
    s = 4 * size
    mascot = _mascot_layers(team, skin, c1, c2)
    if mascot:
        k = s / 2.4
        layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for color, pts, sw in mascot:
            xy = [(s / 2 + x * k, s / 2 + y * k) for x, y in pts]
            d.polygon(xy, fill=color)
            if sw:
                d.line(xy + [xy[0], xy[1]], fill=color, width=max(1, round(sw * k)), joint="curve")
        small = layer.resize((size, size), Image.LANCZOS)
        image.paste(small, (round(cx - size / 2), round(cy - size / 2)), small)
        return
    layers, (ink, fs, ty) = _layers(skin, c1, c2)
    k = s / 2.2
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    tx = lambda p: (s / 2 + p[0] * k, s / 2 + p[1] * k)
    for kind, shape, fill, stroke, sw in layers:
        w = max(1, round(sw * k)) if stroke else 0
        if kind == "circle":
            r = shape * k
            box = (s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r)
            d.ellipse(box, fill=fill, outline=stroke, width=w)
        else:
            pts = [tx(p) for p in shape]
            if fill:
                d.polygon(pts, fill=fill)
            if stroke:
                d.line(pts + [pts[0], pts[1]], fill=stroke, width=w, joint="curve")
    font = ImageFont.truetype(FONT, max(8, round(fs * k)))
    d.text((s / 2, s / 2 + ty * k), ch, font=font, fill=ink, anchor="mm")
    small = layer.resize((size, size), Image.LANCZOS)
    image.paste(small, (round(cx - size / 2), round(cy - size / 2)), small)


def png(team, size=256):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw(img, size / 2, size / 2, size, team)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def mascot_preview(team, key):
    """팀 설정 미리보기용: 팀의 테마·색은 그대로 두고 동물만 바꾼 값."""
    from types import SimpleNamespace
    return SimpleNamespace(skin=getattr(team, "skin", None), color1=getattr(team, "color1", None),
                           color2=getattr(team, "color2", None), name=getattr(team, "name", ""), mascot=key or None)
