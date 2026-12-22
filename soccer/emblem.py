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
LETTER = "lt"  # 팀 색 방패 + 팀 이름 첫 글자 (새 팀 기본)
KEYS = KEYS | {LETTER}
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
    if key == LETTER:
        return ("letter",)
    if key in TINT_KEYS:
        return ("tint", key, ink(team))
    if key == "b1p":
        return ("tint", "b1", PURPLE)
    return ("file", _FILES[key] if key in KEYS else "baekho.png")


def _letter(team):
    """(글자, 방패 색, 테두리 색, 글자 색, 바깥선 색)."""
    from .themes import DEFAULT_COLORS, valid_color
    c1, c2 = ink(team), valid_color(getattr(team, "color2", None))
    c2 = (c2 or DEFAULT_COLORS[1]) if (getattr(team, "skin", "") or "") == "c" else "#dfe5ea"

    def lum(c):
        return sum(w * int(c[i:i + 2], 16) for w, i in ((.2126, 1), (.7152, 3), (.0722, 5)))
    ch = (getattr(team, "name", "") or "").strip()[:1].upper() or "?"
    return ch, c1, c2, "#ffffff" if lum(c1) < 140 else "#16201a", "#c5cbd3" if lum(c2) > 220 else "#ffffff"


def letter_svg(team, size=28, label=None):
    """색은 CSS 변수로 덮어쓸 수 있음 (팀 만들기 화면의 즉시 미리보기)."""
    ch, c1, c2, text, edge = _letter(team)
    aria = f'role="img" aria-label="{escape(label)}"' if label else 'aria-hidden="true"'
    return Markup(
        f'<svg class="emblem lt" width="{size}" height="{size}" viewBox="0 0 64 64" {aria}>'
        f'<path d="M32 3 57 10v22c0 14-10 23-25 29C17 55 7 46 7 32V10z" fill="var(--ec2,{c2})" stroke="var(--eco,{edge})" stroke-width="2"/>'
        f'<path d="M32 8 52 13.5V32c0 11-8 18.5-20 23.5C20 50.5 12 43 12 32V13.5z" fill="var(--ec1,{c1})"/>'
        f'<text x="32" y="42" text-anchor="middle" font-family="Black Han Sans,sans-serif" font-size="28" '
        f'fill="var(--ect,{text})">{escape(ch)}</text></svg>')


def _letter_image(team, size):
    """svg와 같은 방패를 Pillow로 (카톡 카드용)."""
    from PIL import ImageDraw, ImageFont
    ch, c1, c2, text, edge = _letter(team)
    k = max(1, round(size)) * 3 / 64

    def shield(top, x0, x1, side, y, bottom):
        pts = [(32, top), (x1, side), (x1, y)]
        for a, b, n in (((x1, y), (32, bottom), 24), ((32, bottom), (x0, y), 24)):  # 아래쪽 곡선
            c = (x1 - 1, bottom - 10) if a[0] == x1 else (x0 + 1, bottom - 10)
            pts += [((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * c[0] + t * t * b[0],
                     (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * c[1] + t * t * b[1]) for t in (i / n for i in range(1, n + 1))]
        return [(px * k, py * k) for px, py in pts + [(x0, side)]]
    side = round(64 * k)
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon(shield(1.5, 5.8, 58.2, 9, 32, 62.4), fill=edge)
    d.polygon(shield(3.4, 7.6, 56.4, 10.4, 32, 60), fill=c2)
    d.polygon(shield(8, 12, 52, 13.5, 32, 55.5), fill=c1)
    font = ImageFont.truetype(os.path.join(os.path.dirname(__file__), "static", "fonts", "BlackHanSans-Regular.ttf"),
                              round(28 * k))
    d.text((32 * k, 32 * k), ch, font=font, fill=text, anchor="mm")
    return img.resize((round(size), round(size)), Image.LANCZOS)


_BALL = ('<svg class="emblem" width="{size}" height="{size}" viewBox="0 0 24 24" role="img" aria-label="{alt}">'
         '<rect width="24" height="24" rx="6" fill="#0b6b37"/><g fill="none" stroke="#fff" stroke-width="1.3" '
         'stroke-linejoin="round" transform="translate(2.4 2.4) scale(.8)"><circle cx="12" cy="12" r="8.5"/>'
         '<path d="m12 7.6 3.6 2.6-1.4 4.2H9.8L8.4 10.2z" fill="#fff"/><path d="M12 3.5v4.1M20.1 9.4l-4.5.8M17 '
         '19.2l-2.8-4.8M7 19.2l2.8-4.8M3.9 9.4l4.5.8"/></g></svg>')


def svg(team, size=28, label=None):
    """웹용 엠블럼 <img>."""
    from flask import url_for
    alt = escape(label) if label else ""
    if getattr(team, "service", False):
        return Markup(_BALL.format(size=size, alt=alt))
    spec = _spec(team)
    if kind(team) == "crest" and getattr(team, "id", None):
        src = url_for("views.team_crest", tid=team.id, v=team.crest_v)
    elif spec[0] == "letter":
        return letter_svg(team, size, label)
    elif spec[0] == "tint":
        src = url_for("views.emblem_image", key=spec[1], c=spec[2][1:])
    else:
        src = url_for("static", filename="emblem/" + spec[1])
    return Markup(f'<img class="emblem" src="{src}" width="{size}" height="{size}" alt="{alt}">')


def draw(image, cx, cy, size, team):
    """Pillow 이미지에 엠블럼을 (cx, cy) 중심, size 상자 안에 맞춰 붙임."""
    spec = _spec(team)
    if spec[0] == "letter" and kind(team) != "crest":
        img = _letter_image(team, size)
        image.paste(img, (round(cx - img.width / 2), round(cy - img.height / 2)), img)
        return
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
    return SimpleNamespace(skin=getattr(team, "skin", None), color1=getattr(team, "color1", None), color2=getattr(team, "color2", None),
                           name=getattr(team, "name", ""), mascot=key or None, crest_png=None, id=None)
