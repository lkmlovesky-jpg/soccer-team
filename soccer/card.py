"""카톡 공유용 경기 카드 이미지 (800x400 PNG). 폰트: Black Han Sans, 나눔고딕 (OFL)."""
import io
import os
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from textwrap import wrap
from PIL import Image, ImageDraw, ImageFont
from . import emblem

EMBLEM_VERSION = "emblem-14"

FONTS = os.path.join(os.path.dirname(__file__), "static", "fonts")
WEEK = "월화수목금토일"
G, G2, Y, W, INK = (11, 107, 55), (16, 128, 57), (255, 212, 0), (255, 255, 255), (19, 32, 26)
NOTICE_CARD_VERSION = 8
MVP_CARD_VERSION = 16
MVP_SHARE_HEIGHT = 400
MVP_QUARTERS_TOP = 449
MVP_QUARTER_HEADER = 43
MVP_EVENT_ROW = 28


MVP_VOTE_CARD_COUNT = 5


def mvp_card_variant(match):
    """기본 테마는 경기마다 5가지 카드 색을 돌려 쓰고, 팀 테마가 있으면 그 테마 색(ShareTheme)을 쓴다."""
    from .models import Team, db
    team = db.session.get(Team, match.team_id)
    themed = team_share_theme(team)
    if themed:
        return themed
    if match.mvp_vote_card is None:
        return (match.id - 1) % MVP_VOTE_CARD_COUNT
    return match.mvp_vote_card


def mvp_vote_image(match):
    variant = mvp_card_variant(match)
    if not isinstance(variant, int):  # 테마 카드: 미리 그린 투표 그림은 기본 5장 중 하나
        variant = match.mvp_vote_card if match.mvp_vote_card is not None else (match.id - 1) % MVP_VOTE_CARD_COUNT
    return f"mvp-vote/{variant + 1}.png"


@dataclass(frozen=True)
class ShareTheme:
    background: str
    panel: str
    text: str
    accent: str
    line: str
    muted: str
    steps: tuple
    pop: str = ""  # 썸네일 강조 글자(아랫줄 문구) 색. 비면 accent


SHARE_THEMES = (
    ShareTheme("#101f17", "#192e22", "#f7f6ed", "#ffd567", "#425e4e", "#c5d2c8",
               (("#344749", "#c4dbdb"), ("#493610", "#ffd567"), ("#50382c", "#ecad86"))),
    ShareTheme("#193825", "#fff1c5", "#fff1c5", "#ffe166", "#09150e", "#d6e9d7",
               (("#9ac7cc", "#09150e"), ("#f6b93f", "#09150e"), ("#df9666", "#09150e"))),
    ShareTheme("#111d32", "#172a46", "#e9f3ff", "#8fe7eb", "#365571", "#b9cce3",
               (("#405679", "#dbe8ff"), ("#756024", "#ffeaa0"), ("#764e48", "#ffe1d0"))),
    ShareTheme("#292b19", "#222719", "#e9efb7", "#c5ef78", "#4f5935", "#d2dbab",
               (("#354838", "#d8e9cf"), ("#4b5121", "#e2f58f"), ("#614735", "#f0c69a"))),
    ShareTheme("#eee9dd", "#f9f6ec", "#17291e", "#98640e", "#d4c9b4", "#46594d",
               (("#dce4e5", "#4b6268"), ("#fae6ae", "#815509"), ("#f5dfcf", "#834f34"))),
)


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    """색 a에 b를 t만큼 섞은 #rrggbb."""
    x, y = _hex(a), _hex(b)
    return "#%02x%02x%02x" % tuple(round(p + (q - p) * t) for p, q in zip(x, y))


def _light(c):
    r, g, b = (v / 255 for v in _hex(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.55


# 팀 테마별 MOM·결과 카드 색 (themes.py 키)
THEME_SHARE = {
    "a": ShareTheme("#0a120e", "#111c16", "#ecf4ee", "#d4ff3a", "#24382c", "#94a89b",
                    (("#1d3a29", "#d4ff3a"), ("#1b2e22", "#cfe3d6"), ("#2a2a1c", "#e2d27a"))),
    "b": ShareTheme("#f2f4f6", "#ffffff", "#191f28", "#0a7a3f", "#dfe3e8", "#6b7684",
                    (("#e8f5ee", "#0a7a3f"), ("#eef0f3", "#4e5968"), ("#fdf1dc", "#8a5a00"))),
    "d": ShareTheme("#111111", "#1c1c1c", "#ffffff", "#ffd400", "#333333", "#b5b5b5",
                    (("#2b2600", "#ffd400"), ("#262626", "#e6e6e6"), ("#2b1d12", "#f0b98a"))),
    "e": ShareTheme("#eef7f0", "#ffffff", "#1f3b2c", "#1f7f47", "#cfe6d7", "#55705f",
                    (("#dbf2e3", "#1f7f47"), ("#eaf0ec", "#3d5a49"), ("#fff3cc", "#8a6400")), "#e67700"),
    "k": ShareTheme("#2a0030", "#38003c", "#ffffff", "#04f5ff", "#5a2a60", "#cdb6d2",
                    (("#4a0a52", "#04f5ff"), ("#3d1444", "#f3e6f5"), ("#4a0a2c", "#ff7aa8"))),
    "l": ShareTheme("#050d2e", "#0c1a4d", "#eef2fb", "#c9d3e6", "#1d2c66", "#a9b6d6",
                    (("#132463", "#e6ecf8"), ("#0f1f57", "#b9c6e0"), ("#1d2440", "#d8c08a")), "#8fb3ff"),
    "m": ShareTheme("#000a2e", "#061445", "#f2f5ff", "#e6ecff", "#1a2a7a", "#a5b4dc",
                    (("#0a1a5c", "#e6ecff"), ("#0a1f6e", "#ffffff"), ("#141a3a", "#c9d3e6")), "#e8c66a"),
    "f": ShareTheme("#fff6f1", "#ffffff", "#3a1d2e", "#c23a22", "#f6dfd4", "#8a6a78",
                    (("#ffe6dc", "#c23a22"), ("#f6ece8", "#6e4a5a"), ("#fff0d0", "#8a5a00"))),
    "g": ShareTheme("#eef6fc", "#ffffff", "#10223a", "#1572b6", "#d6e7f5", "#5a6e85",
                    (("#e1f1fc", "#1572b6"), ("#e9eef3", "#3d5068"), ("#ffe9d9", "#a94e0a"))),
    "h": ShareTheme("#f4ecd8", "#fbf6e9", "#1f2a1f", "#1e4d2b", "#d9cba6", "#6b6450",
                    (("#e6dcc0", "#1e4d2b"), ("#ece6d6", "#4a4638"), ("#f1e2bf", "#7a5a12")), "#b5462a"),
    "i": ShareTheme("#1a1446", "#241c5c", "#f3f1ff", "#7af0d0", "#3a3172", "#c3bde8",
                    (("#2b2470", "#7af0d0"), ("#2a2560", "#e6e2ff"), ("#3a2350", "#f3a9e8"))),
    "j": ShareTheme("#0d0d0d", "#171717", "#f7f6f3", "#c8a45a", "#2e2a22", "#a9a398",
                    (("#2a2416", "#e3c37e"), ("#222222", "#e6e3dc"), ("#2a1d14", "#c99a72"))),
}


def _team_colors(team):
    return (team.color1 or "#1d2d63", team.color2 or "#d63a3a")


def team_share_theme(team):
    """팀 테마의 카드 색. 기본 테마면 None (기존처럼 경기마다 돌려 씀)."""
    skin = (team.skin or "") if team else ""
    if skin == "c":
        c1, c2 = _team_colors(team)
        ink = "#141414" if _light(c1) else "#ffffff"
        acc = c2 if _light(c2) != _light(c1) else ("#ffcf3f" if ink == "#ffffff" else "#141414")
        return ShareTheme(c1, _mix(c1, ink, .08), ink, acc, _mix(c1, ink, .25), _mix(c1, ink, .7),
                          ((_mix(c1, ink, .15), acc), (_mix(c1, ink, .12), ink), (_mix(c1, c2, .35), ink)))
    return THEME_SHARE.get(skin)


@dataclass(frozen=True)
class MatchPalette:
    bg: str
    stripe: str
    accent: str
    text: str
    sub: str
    badge_text: str
    line: str
    deco: tuple = ()


THEME_MATCH = {
    "": MatchPalette("#0b6b37", "#108039", "#ffd400", "#ffffff", "#dcece2", "#13201a", "#ffffff"),
    "a": MatchPalette("#0a120e", "#0f1a14", "#d4ff3a", "#ffffff", "#bfd3c6", "#0a120e", "#2c4636"),
    "b": MatchPalette("#ffffff", "#f4f6f8", "#0a7a3f", "#191f28", "#4e5968", "#ffffff", "#e5e8eb"),
    "d": MatchPalette("#111111", "#1a1a1a", "#ffd400", "#ffffff", "#cfcfcf", "#111111", "#ffd400"),
    "e": MatchPalette("#1f7f47", "#23864c", "#ffe27a", "#ffffff", "#d6f0df", "#1f3b2c", "#ffffff"),
    "k": MatchPalette("#38003c", "#3f0044", "#04f5ff", "#ffffff", "#e6d3ea", "#38003c", "#ffffff",
                      ("stripes", "#e90052", "#04f5ff")),
    "l": MatchPalette("#06123d", "#0a1848", "#c9d3e6", "#ffffff", "#c9d3e6", "#06123d", "#c9d3e6", ("stars",)),
    "m": MatchPalette("#000a2e", "#04124a", "#e6ecff", "#ffffff", "#e8c66a", "#000a2e", "#e8c66a", ("bigstars",)),
    "f": MatchPalette("#b8333d", "#c23a3f", "#ffe3a3", "#ffffff", "#ffe0d6", "#3a1d2e", "#ffffff"),
    "g": MatchPalette("#1665a3", "#1a6fb0", "#ffd9b8", "#ffffff", "#d9ecfa", "#10223a", "#ffffff"),
    "h": MatchPalette("#1e4d2b", "#245a33", "#e2c06a", "#f4ecd8", "#e6dcc0", "#1f2a1f", "#c9a24a"),
    "i": MatchPalette("#1a1446", "#221a5a", "#7af0d0", "#ffffff", "#d6d1f5", "#1a1446", "#7af0d0"),
    "j": MatchPalette("#0d0d0d", "#141414", "#c8a45a", "#ffffff", "#d8d2c4", "#0d0d0d", "#c8a45a"),
}


def team_match_palette(team):
    skin = (team.skin or "") if team else ""
    if skin == "c":
        c1, c2 = _team_colors(team)
        ink = "#141414" if _light(c1) else "#ffffff"
        acc = c2 if _light(c2) != _light(c1) else ("#ffcf3f" if ink == "#ffffff" else "#141414")
        return MatchPalette(c1, _mix(c1, ink, .06), acc, ink,
                            _mix(c1, ink, .8), c1 if ink == "#ffffff" else "#ffffff", ink, ("stripes", c2, c2))
    return THEME_MATCH.get(skin, THEME_MATCH[""])


def _share_canvas(height, variant):
    theme = variant if isinstance(variant, ShareTheme) else SHARE_THEMES[variant]
    img = Image.new("RGB", (800, height), theme.background)
    d = ImageDraw.Draw(img)
    if variant in (1, 3):
        dots = "#34513b" if variant == 1 else "#45482e"
        for x in range(24, 780, 14):
            for y in range(24, height - 20, 14):
                d.ellipse((x, y, x + 2, y + 2), fill=dots)
    elif variant == 2:
        for x in (65, 91, 119, 684, 710, 738):
            d.line((x, 16, 400, min(height - 16, 360)), fill="#1a2c47", width=4)
    d.rounded_rectangle((15, 16, 785, height - 16), radius=16, outline=theme.line, width=2)
    return img, d, theme


def _podium_text(d, x, y, value, width, size, color):
    face = "BlackHanSans-Regular.ttf"
    f = _fit(d, value, face, size, width)
    if d.textlength(value, font=f) > width:
        while value and d.textlength(value + "…", font=f) > width:
            value = value[:-1]
        value += "…"
    d.text((x, y), value, font=f, anchor="mt", fill=color)


def _golden_ball(base_color, w=64, h=74, k=4):
    """MOM 트로피: 받침대 위 황금 축구공 (4배로 그린 뒤 줄임)."""
    import math
    k = k * w / 64  # 좌표는 64×74 기준, 크기에 맞춰 키움
    W, H = round(64 * k), round(74 * k)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy, r = W / 2, 27 * k, 25 * k
    # 받침대: 목 + 두 단 받침
    d.polygon([(cx - 7 * k, cy + r - 4 * k), (cx + 7 * k, cy + r - 4 * k), (cx + 11 * k, 60 * k), (cx - 11 * k, 60 * k)], fill="#b8862b")
    d.rounded_rectangle((cx - 20 * k, 59 * k, cx + 20 * k, 66 * k), radius=2 * k, fill="#d9a63a")
    d.rounded_rectangle((cx - 24 * k, 66 * k, cx + 24 * k, 73 * k), radius=2 * k, fill=base_color)
    # 공: 금색 그러데이션 원
    for i in range(round(r), 0, -max(1, round(k))):
        t = i / r
        col = tuple(int(a + (b2 - a) * (1 - t)) for a, b2 in zip((176, 122, 30), (255, 236, 160)))
        off = (1 - t) * 7 * k
        d.ellipse((cx - i - off, cy - i - off, cx + i - off, cy + i - off), fill=col)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#8a5f12", width=round(2 * k))
    # 오각형 패널 무늬
    def pent(px, py, pr, rot):
        return [(px + pr * math.cos(rot + j * 2 * math.pi / 5), py + pr * math.sin(rot + j * 2 * math.pi / 5)) for j in range(5)]
    seam = "#9a6a14"
    d.polygon(pent(cx, cy, 8 * k, -math.pi / 2), fill="#a8741a")
    for j in range(5):
        ang = -math.pi / 2 + j * 2 * math.pi / 5
        x1, y1 = cx + 8 * k * math.cos(ang), cy + 8 * k * math.sin(ang)
        x2, y2 = cx + (r - 1 * k) * math.cos(ang), cy + (r - 1 * k) * math.sin(ang)
        d.line((x1, y1, x2, y2), fill=seam, width=round(2 * k))
        ex, ey = cx + 19 * k * math.cos(ang + math.pi / 5), cy + 19 * k * math.sin(ang + math.pi / 5)
        d.polygon(pent(ex, ey, 6 * k, ang + math.pi / 5 + math.pi), fill="#b07c1c")
    shine = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shine).ellipse((cx - 15 * k, cy - 19 * k, cx - 5 * k, cy - 11 * k), fill=(255, 255, 255, 150))
    im = Image.alpha_composite(im, shine)
    return im.resize((w, h), Image.LANCZOS)


def _draw_mvp_trophy(image, x, y, theme, variant, *, scale=1):
    icon = Image.new("RGBA", (110, 88))
    d = ImageDraw.Draw(icon)
    trophy_color = theme.accent
    if variant == 1:
        from math import cos, pi, sin
        burst = [(55 + cos(i * pi / 12) * (52 if i % 2 == 0 else 34),
                  44 + sin(i * pi / 12) * (42 if i % 2 == 0 else 27)) for i in range(24)]
        d.polygon(burst, fill=theme.accent, outline=theme.line, width=3)
        trophy_color = theme.line
    elif variant == 4:
        d.ellipse((22, 13, 88, 78), fill="#f4e4ba", outline="#d9b976")
    if scale != 1:
        icon = icon.resize((round(110 * scale), round(88 * scale)), Image.Resampling.LANCZOS)
    ball = _golden_ball(trophy_color, round(64 * scale), round(74 * scale))  # 크게 쓸 때도 선명하게
    icon.paste(ball, (icon.width // 2 - ball.width // 2, icon.height // 2 - ball.height // 2), ball)
    image.paste(icon, (x - icon.width // 2, y - icon.height // 2), icon)


def render_mvp_summary(match, team, podium, ours, theirs):
    variant = mvp_card_variant(match)
    img, d, theme = _share_canvas(MVP_SHARE_HEIGHT, variant)
    display = "BlackHanSans-Regular.ttf"
    regular = "NanumGothic-Bold.ttf"
    title = _f(display, 28)
    small = _f(regular, 19)
    score_color = "#192d20" if variant == 1 else theme.text
    dt = match.date_time

    if variant == 1:
        d.polygon([(30, 34), (183, 27), (176, 78), (24, 84)], fill=theme.accent, outline=theme.line, width=3)
        d.polygon([(36, 133), (362, 126), (348, 316), (30, 326)], fill=theme.panel, outline=theme.line, width=3)
    else:
        d.rounded_rectangle((37, 129, 365, 323), radius=11, fill=theme.panel, outline=theme.line)
    d.text((40, 44), "경기 결과", font=title, anchor="lt", fill=score_color if variant == 1 else theme.accent)
    d.text((40, 89), f"{dt.month}월 {dt.day}일 ({WEEK[dt.weekday()]})", font=small, anchor="lt", fill=theme.muted)
    d.line((388, 46, 388, 354), fill=theme.line, width=2)
    d.text((416, 40), "MOM 시상", font=title, anchor="lt", fill=theme.accent)
    d.line((416, 82, 756, 82), fill=theme.line)

    for x, name, score in ((113, team or "우리 팀", ours), (289, match.opponent or "상대 팀", theirs)):
        _podium_text(d, x, 160, name, 145, 25, score_color)
        if variant == 3:
            d.rounded_rectangle((x - 55, 200, x + 55, 298), radius=5, fill="#10170f", outline="#55683b")
        score_text = str(score)
        d.text((x, 246), score_text, font=_fit(d, score_text, display, 88, 135),
               anchor="mm", fill=theme.accent if variant == 3 else score_color)
    d.line((189, 245, 212, 245), fill=score_color, width=4)

    _draw_mvp_trophy(img, 588, 127, theme, variant)
    if not podium:
        d.text((588, 221), "투표 없음", font=title, anchor="mt", fill=theme.muted)
    else:
        for (rank, x, top), (fill, detail) in zip(((2, 472, 235), (1, 588, 201), (3, 704, 257)), theme.steps):
            names, votes = podium.get(rank, ([], 0))
            if names:
                name = names[0] if len(names) == 1 else f"{names[0]} 외 {len(names) - 1}명"
                _podium_text(d, x, top - 27, name, 111, 24, theme.text if variant == 1 else detail)
            d.rounded_rectangle((x - 52, top, x + 52, 324), radius=7,
                                fill=fill if names else theme.background, outline=theme.line)
            if names:
                d.rounded_rectangle((x - 52, top, x + 52, top + 5), radius=2, fill=detail if variant != 1 else theme.accent)
            votes_text = f"{votes}표" if names else "–"
            d.text((x, (top + 324) // 2), votes_text, font=_f(display, 29),
                   anchor="mm", fill=detail if names else theme.muted)

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


RESULT_RECAP_QUARTERS_Y = 405
MVP_STANDALONE_HEIGHT = 724


def result_recap_height(quarters):
    return max(MVP_STANDALONE_HEIGHT, RESULT_RECAP_QUARTERS_Y + _quarter_rows_height(quarters) + 32)


def render_result_recap(match, team, ours, theirs, quarters):
    variant = mvp_card_variant(match)
    height = result_recap_height(quarters)
    image, draw, theme = _share_canvas(height, variant)
    display = "BlackHanSans-Regular.ttf"
    title_font = _f(display, 36)
    draw.rounded_rectangle((36, 34, 764, 335), radius=14, fill=theme.background, outline=theme.line)
    draw.text((62, 57), "경기 결과", font=title_font, fill=theme.accent, anchor="lt")
    date = match.date_time
    label_font = _f("NanumGothic-Bold.ttf", 23)
    draw.text((736, 66), f"{date.month}월 {date.day}일 ({WEEK[date.weekday()]})",
              font=label_font, fill=theme.muted, anchor="rt")
    team_color = theme.line if variant == 1 else theme.text
    score_color = theme.line if variant == 1 else theme.accent
    for x, name, score in ((218, team or "우리 팀", ours), (582, match.opponent or "상대 팀", theirs)):
        draw.rounded_rectangle((x - 144, 116, x + 144, 305), radius=12, fill=theme.panel, outline=theme.line)
        _podium_text(draw, x, 139, name, 252, 31, team_color)
        _podium_text(draw, x, 196, str(score), 240, 94, score_color)
    draw.line((383, 229, 417, 229), fill=theme.muted, width=4)

    draw.text((40, 355), "쿼터별 기록", font=title_font, fill=theme.accent, anchor="lt")
    _draw_quarter_rows(draw, quarters, theme, variant, RESULT_RECAP_QUARTERS_Y, show_score=True)
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render_mvp_standalone(match, podium):
    variant = mvp_card_variant(match)
    image, draw, theme = _share_canvas(MVP_STANDALONE_HEIGHT, variant)
    display = "BlackHanSans-Regular.ttf"
    draw.text((48, 58), "MOM 시상", font=_f(display, 58), fill=theme.accent, anchor="lt")
    draw.line((48, 128, 752, 128), fill=theme.line, width=2)
    _draw_mvp_trophy(image, 400, 243, theme, variant, scale=2.5)
    if not podium:
        draw.text((400, 470), "투표 없음", font=_f(display, 42), fill=theme.muted, anchor="mt")
    for (rank, x, top), (fill, detail) in zip(((2, 151, 428), (1, 400, 390), (3, 649, 460)), theme.steps):
        names, votes = podium.get(rank, ([], 0))
        if not names:
            continue
        _podium_text(draw, x, top - 40, names[0], 200, 36, theme.text)
        draw.rounded_rectangle((x - 104, top, x + 104, 611), radius=10, fill=fill, outline=theme.line)
        draw.line((x - 93, top + 3, x + 93, top + 3), fill=detail, width=5)
        draw.text((x, (top + 611) // 2), f"{votes}표", font=_f(display, 51), fill=detail, anchor="mm")
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


MOM_HEADLINES = (
    # 재미 15개 + 수비·미드필더·골키퍼 느낌 5개씩, 포지션이 고르게 돌도록 섞어 둠
    ("오늘 경기", "하드캐리한 사람?"),
    ("오늘 뒷문을", "잠근 사람은?"),
    ("치킨 한 마리", "사주고 싶은 사람?"),
    ("중원을 지배한", "엔진은 누구?"),
    ("내일 근육통", "1등은 누구?"),
    ("오늘 실점을", "줄여준 사람?"),
    ("상대팀이 제일", "싫어한 사람?"),
    ("상대 공격수", "울린 사람?"),
    ("이 사람 없었으면", "어쩔 뻔했어?"),
    ("패스 한 방에", "길을 연 사람?"),
    ("뒤풀이 건배사", "누가 할까?"),
    ('"그걸 막네?"', "소리 나온 사람?"),
    ("공만 잡으면", "뭔가 되던 사람?"),
    ("몸 던진", "태클 장인은?"),
    ("단톡방 주인공", "오늘은 누구?"),
    ("오늘 경기장", "제일 많이 뛴 사람?"),
    ("오늘 경기", "지분 1위는?"),
    ("뒤에서 든든했던", "그 사람은?"),
    ("오늘 진짜", "축구 좀 한 사람?"),
    ("오늘 수비", "통곡의 벽은?"),
    ("감독님도", "박수 친 사람?"),
    ("공수 연결", "연결고리는?"),
    ("이 구역의", "에이스는 누구?"),
    ("마지막 순간", "팀을 구한 사람?"),
    ("오늘의", "클러치 장인은?"),
    ("공 뺏는", "소매치기 누구?"),
    ("오늘 경기", "씬스틸러는?"),
    ("오늘의", "킬패스 장인은?"),
    ("오늘 미쳤던", "그 선수는?"),
    ("오늘 제일", "몸 날린 사람?"),
)


def mom_headline(match):
    """경기마다 하나로 고정된 MOM 투표 썸네일 문구(카톡 캐시와 어긋나지 않게)."""
    return MOM_HEADLINES[(match.id or 0) % len(MOM_HEADLINES)]


def render_mvp_vote(match, team_name, theme, crest=None):
    """팀 테마가 있을 때 MOM 투표 링크 썸네일 (기본 테마는 static/mvp-vote 그림)."""
    image, d, theme = _share_canvas(400, theme)
    display = "BlackHanSans-Regular.ttf"
    tx = 48
    if crest is not None:
        emblem.draw(image, 72, 56, 52, crest)
        tx = 108
    d.text((tx, 44), team_name, font=_fit(d, team_name, display, 28, 460 - tx), fill=theme.muted, anchor="lt")
    top, pop = mom_headline(match)
    t1 = _fit(d, max((top, pop), key=lambda x: d.textlength(x, font=_f(display, 64))), display, 64, 420)
    d.text((48, 96), top, font=t1, fill=theme.text, anchor="lt")
    d.text((48, 168), pop, font=t1, fill=theme.pop or theme.accent, anchor="lt")
    dt = match.date_time
    when = f"{dt.month}월 {dt.day}일 ({WEEK[dt.weekday()]})" + (f" · vs {match.opponent}" if match.opponent else "")
    d.text((48, 258), when, font=_fit(d, when, "NanumGothic-Bold.ttf", 28, 460), fill=theme.text, anchor="lt")
    body = _f("NanumGothic-Bold.ttf", 22)
    d.text((48, 300), "경기에 참석한 팀원은 투표해 주세요", font=body, fill=theme.muted, anchor="lt")
    d.ellipse((480, 60, 760, 340), fill=theme.panel, outline=theme.line, width=2)
    _draw_mvp_trophy(image, 620, 205, theme, theme, scale=2.6)
    label = "MOM 투표하기 ›"
    tf = _f(display, 26)
    tw = d.textlength(label, font=tf)
    d.rounded_rectangle((48, 338, 48 + tw + 36, 378), radius=20, fill=theme.accent)
    d.text((48 + 18 + tw / 2, 358), label, font=tf, fill=theme.background, anchor="mm")
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render_dues_notice(team_name, year, amount, paid_n, total_n, theme, crest=None):
    """회비 미납 알림 카톡 썸네일. 이름은 넣지 않고 납부 현황만 그림."""
    image, d, theme = _share_canvas(400, theme or SHARE_THEMES[0])
    display = "BlackHanSans-Regular.ttf"
    unpaid = max(total_n - paid_n, 0)
    tx = 48
    if crest is not None:
        emblem.draw(image, 72, 56, 52, crest)
        tx = 108
    d.text((tx, 44), team_name, font=_fit(d, team_name, display, 28, 752 - tx), fill=theme.muted, anchor="lt")
    d.text((48, 96), f"{year}년 연회비", font=_f(display, 60), fill=theme.text, anchor="lt")
    d.text((48, 166), "납부 안내", font=_f(display, 60), fill=theme.accent, anchor="lt")
    body = _f("NanumGothic-Bold.ttf", 26)
    d.text((48, 250), f"1인 {amount:,}원 · 아직 {unpaid}명이 미납이에요", font=body, fill=theme.text, anchor="lt")
    x0, x1, y0 = 48, 752, 300
    d.rounded_rectangle((x0, y0, x1, y0 + 22), radius=11, fill=theme.panel, outline=theme.line, width=2)
    if total_n and paid_n:
        w = max(22, round((x1 - x0) * paid_n / total_n))
        d.rounded_rectangle((x0, y0, x0 + w, y0 + 22), radius=11, fill=theme.accent)
    small = _f("NanumGothic-Bold.ttf", 22)
    d.text((x0, 340), f"납부 {paid_n}/{total_n}명", font=small, fill=theme.muted, anchor="lt")
    d.text((x1, 340), "내 회비 확인", font=_f(display, 24), fill=theme.accent, anchor="rt")
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def share_version(match, team_name, notice=False):
    from .models import Team, db
    team = db.session.get(Team, match.team_id)
    fields = (match.date_time.isoformat(), match.place, match.address,
              match.opponent, match.formation, match.max_attend, match.cancelled, match.schedule_revision, team_name,
              team_match_palette(team), EMBLEM_VERSION, getattr(team, "mascot", None), getattr(team, "crest_v", None),
              "vote-card-clean")
    if match.cancelled:
        fields += ("cancelled-card-sticker",)
    if notice:
        fields += (NOTICE_CARD_VERSION,)
    return sha256(repr(fields).encode("utf-8")).hexdigest()[:16]


def _f(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _fit(d, text, name, size, width):
    """폭에 맞게 글자 크기 줄이기."""
    while size > 18:
        f = _f(name, size)
        if d.textlength(text, font=f) <= width:
            return f
        size -= 2
    return _f(name, size)


def _schedule_notice(match, team, palette, crest):
    previous = getattr(match, "schedule_previous", None) or {}
    time_changed = bool(previous.get("date_time"))
    place_changed = bool(previous.get("place"))
    badge = ("시간·장소 변경" if time_changed and place_changed else
             "시간 변경" if time_changed else "장소 변경" if place_changed else "일정 변경")
    image = Image.new("RGB", (800, 400), palette.bg)
    draw = ImageDraw.Draw(image)
    for x in range(0, 800, 100):
        draw.rectangle((x, 0, x + 49, 400), fill=palette.stripe)

    def text(x, y, value, size, width, color, *, bold=False, strike=False):
        face = "BlackHanSans-Regular.ttf" if bold else "NanumGothic-Bold.ttf"
        font = _fit(draw, value, face, size, width)
        if draw.textlength(value, font=font) > width:
            low, high = 0, len(value)
            while low < high:
                middle = (low + high + 1) // 2
                if draw.textlength(value[:middle] + "…", font=font) <= width:
                    low = middle
                else:
                    high = middle - 1
            value = value[:low] + "…"
        draw.text((x, y), value, font=font, fill=color, anchor="lt")
        if strike:
            right = x + draw.textlength(value, font=font)
            middle = y + draw.textbbox((0, 0), value, font=font, anchor="lt")[3] / 2
            draw.line((x, middle, right, middle), fill=palette.text, width=2)

    draw.rectangle((0, 0, 799, 70), fill=palette.accent)
    # The header uses the same contrast pair as the team's existing badges.
    text(35, 15, badge, 42, 520, palette.badge_text, bold=True)
    text(565, 22, team, 26, 200 if crest is None else 132, palette.badge_text, bold=True)
    if crest is not None:
        emblem.draw(image, 734, 35, 44, crest)

    dt = match.date_time
    date_text = f"{dt.month}월 {dt.day}일 ({WEEK[dt.weekday()]})"
    text(33, 84, date_text, 65, 725, palette.text, bold=True)
    old_date = datetime.fromisoformat(previous["date_time"]) if time_changed else dt
    date_changed = old_date.date() != dt.date()
    old_time = old_date.strftime("%m/%d %H:%M" if date_changed else "%H:%M")
    new_time = dt.strftime("%H:%M")
    old_place = previous.get("place") or match.place
    new_place = match.place
    if place_changed and old_place == new_place and previous.get("address") != match.address:
        old_place = previous.get("address") or "주소 미입력"
        new_place = match.address or "주소 미입력"

    def panel(x, heading, *, old=False):
        draw.rounded_rectangle((x, 160, x + 354, 321), radius=15, fill=palette.stripe,
                               outline=palette.line if old else palette.accent, width=2 if old else 3)
        draw.rounded_rectangle((x + 16, 173, x + 144, 207), radius=8,
                               fill=palette.bg if old else palette.accent)
        text(x + 32, 181, heading, 23, 108, palette.text if old else palette.badge_text, bold=True)

    panel(31, "이전 일정", old=True)
    panel(415, "변경 일정")
    if time_changed or place_changed:
        text(48, 218, old_time, 54, 308, palette.sub, bold=True, strike=time_changed)
        text(48, 276, old_place, 35, 308, palette.sub, bold=True, strike=place_changed)
    else:
        text(48, 243, "이전 일정 정보 없음", 26, 308, palette.sub)
    text(432, 218, new_time, 54, 310, palette.accent, bold=True)
    text(432, 276, new_place, 35, 310, palette.accent, bold=True)

    draw.ellipse((381, 225, 419, 263), fill=palette.bg, outline=palette.accent, width=2)
    draw.line((391, 244, 409, 244), fill=palette.accent, width=3)
    draw.line((403, 238, 409, 244, 403, 250), fill=palette.accent, width=3)

    draw.line((31, 334, 769, 334), fill=palette.line, width=2)
    text(33, 349, "다시 투표하기", 34, 363, palette.accent, bold=True)
    draw.rectangle((0, 0, 799, 399), outline=palette.accent, width=9)
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render(m, team, n, today=None, *, notice=False, palette=None, crest=None):
    """m: Match, team: 팀 이름, n: 참석 인원, palette: 팀 테마 색 (MatchPalette)."""
    p = palette or THEME_MATCH[""]
    if notice and not m.cancelled and not m.vote_reset_only:
        return _schedule_notice(m, team, p, crest)
    img = Image.new("RGB", (800, 400), p.bg)
    d = ImageDraw.Draw(img)
    for x in range(0, 800, 100):  # 잔디 줄무늬
        d.rectangle([x, 0, x + 49, 400], fill=p.stripe)
    if p.deco[:1] == ("stripes",):  # 오른쪽 아래 사선 두 줄
        d.polygon([(640, 400), (668, 400), (800, 250), (800, 218)], fill=p.deco[1])
        d.polygon([(690, 400), (708, 400), (800, 296), (800, 276)], fill=p.deco[2])
    elif p.deco[:1] == ("stars",):
        for i in range(60):
            x, y = (i * 137) % 800, (i * 89) % 330
            r = 1 + i % 2
            d.ellipse([x, y, x + r, y + r], fill="#ffffff")
    d.ellipse([560, -120, 880, 200], outline=p.line, width=4)
    d.line([0, 340, 800, 340], fill=p.line, width=2)
    head = _f("BlackHanSans-Regular.ttf", 28)
    tx = 40
    if crest is not None:  # 팀 엠블럼
        emblem.draw(img, 68, 46, 60, crest)
        tx = 110
    d.text((tx, 32), team, font=_fit(d, team, "BlackHanSans-Regular.ttf", 28, 560 - tx) if crest is not None else head, fill=p.accent)
    dd = ((m.date_time.date() - (today or datetime.now().date())).days)
    tag = (
        "경기 취소" if m.cancelled else
        ("참석 재투표" if m.vote_reset_only else "일정 변경") if notice else
        "D-DAY" if dd == 0 else f"D-{dd}" if dd > 0 else "종료"
    )
    tf = _f("BlackHanSans-Regular.ttf", 34 if notice else 26)
    tw = d.textlength(tag, font=tf)
    pad = 16 if notice else 12
    d.rounded_rectangle([760 - tw - pad * 2, 24 if notice else 28, 760, 80 if notice else 68],
                        radius=12 if notice else 10, fill="#ff8975" if notice else p.accent)
    d.text((760 - tw - pad, 33), tag, font=tf, fill="#351711" if notice else p.badge_text)
    dt = m.date_time
    when = f"{dt.month}월 {dt.day}일 ({WEEK[dt.weekday()]}) {dt:%H:%M}"
    d.text((40, 88), when, font=_fit(d, when, "BlackHanSans-Regular.ttf", 64, 720), fill=p.text)
    d.text((40, 178), m.place, font=_fit(d, m.place, "BlackHanSans-Regular.ttf", 54, 720), fill=p.accent)
    detail = f"vs {m.opponent}" if m.opponent else m.address
    if m.opponent or (detail and not notice):
        d.text((42, 252), detail,
               font=_fit(d, detail, "NanumGothic-Bold.ttf", 30, 716), fill=p.sub)
    foot = _f("NanumGothic-Bold.ttf", 28)
    d.text((40, 352), f"참석 {n}/{m.max_attend}명", font=foot, fill=p.text)
    fm = f"{m.formation} · 투표하러 가기 ›"
    d.text((760 - d.textlength(fm, font=foot), 352), fm, font=foot, fill=p.accent)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _shear_text(img, xy, text, font, fill, shear=.2, shadow=None, stroke=0, stroke_fill=None):
    """기울인 굵은 글씨 (중계 그래픽 느낌). xy는 왼쪽 위."""
    d0 = ImageDraw.Draw(img)
    l, t, r, b = d0.textbbox((0, 0), text, font=font)
    w, h = r - l + int(h0 := (b - t) * shear) + 16, b - t + 16
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    if shadow:
        ld.text((8 - l + h0 + 5, 8 - t + 5), text, font=font, fill=shadow)
    ld.text((8 - l + h0, 8 - t), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    layer = layer.transform(layer.size, Image.AFFINE, (1, shear, 0, 0, 1, 0), Image.BICUBIC)
    img.paste(layer, (int(xy[0]) - 8, int(xy[1]) - 8), layer)
    return w - 16


def _star(cx, cy, r, rot=0.0, inner=.42):
    import math
    pts = []
    for k in range(10):
        rr = r if k % 2 == 0 else r * inner
        a = rot + k * math.pi / 5 - math.pi / 2
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def _big_stars(img, spots, fill):
    """크게 겹친 흰 별 무늬 (밤 경기 느낌). spots: (x, y, 반지름, 회전)."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for x, y, r, rot in spots:
        d.polygon(_star(x, y, r, rot), fill=fill)
    img.paste(layer, (0, 0), layer)


def _ribbon(img, cx, cy, text, p, w=232):
    """엠블럼 아래 팀 이름 리본 (양끝 제비꼬리)."""
    d = ImageDraw.Draw(img, "RGBA")
    h = 42
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    tail = p.bg + "cc"
    d.polygon([(x0 - 26, y0 + 8), (x0 + 6, y0 + 8), (x0 + 6, y1 + 8), (x0 - 26, y1 + 8), (x0 - 14, (y0 + y1) / 2 + 8)], fill=tail)
    d.polygon([(x1 + 26, y0 + 8), (x1 - 6, y0 + 8), (x1 - 6, y1 + 8), (x1 + 26, y1 + 8), (x1 + 14, (y0 + y1) / 2 + 8)], fill=tail)
    d.rectangle((x0, y0, x1, y1), fill=p.bg, outline=p.badge_text if p.badge_text != p.bg else p.text, width=3)
    d.text((cx, (y0 + y1) / 2), text, font=_fit(d, text, "BlackHanSans-Regular.ttf", 26, w - 24), fill=p.text, anchor="mm")


URGENT_RED = "#ff3b3b"


def vote_urgent(m, today=None):
    """경기 2일 전~당일, 아직 투표 중인 경기면 '마감 임박' 카드."""
    dd = (m.date_time.date() - (today or datetime.now().date())).days
    return not m.cancelled and m.status != "done" and 0 <= dd <= 2


def _hazard(d, y0, y1, w=800):
    """노랑·검정 사선 경고 띠."""
    d.rectangle((0, y0, w, y1), fill="#ffd400")
    h = y1 - y0
    for x in range(-h, w + h, 28):
        d.polygon([(x, y1), (x + 14, y1), (x + 14 + h, y0), (x + h, y0)], fill="#111111")


def render_dynamic(m, team, n, today=None, *, palette=None, crest=None):
    """투표 링크 카드 (다이내믹): 사선 패널, 기울인 D-day, 참석 게이지. D-2부터는 마감 임박 버전."""
    urgent = vote_urgent(m, today)
    p = palette or THEME_MATCH[""]
    img = Image.new("RGB", (800, 400), p.bg)
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(-400, 800, 26):  # 속도선
        d.line([(x, 400), (x + 230, 0)], fill=p.stripe, width=10)
    if p.deco[:1] == ("bigstars",):
        _big_stars(img, [(110, 330, 120, .2), (330, 60, 90, -.3), (250, 260, 60, .5), (20, 90, 70, .1)], (255, 255, 255, 30))
    d.polygon([(540, 0), (800, 0), (800, 400), (400, 400)], fill=p.accent)
    if p.deco[:1] == ("bigstars",):
        _big_stars(img, [(800, 40, 110, .15), (520, 390, 80, -.2)], (10, 31, 110, 30))
    d.polygon([(500, 0), (528, 0), (388, 400), (360, 400)], fill=p.accent + "88")
    if p.deco[:1] == ("stripes",):
        d.polygon([(418, 400), (440, 400), (562, 0), (540, 0)], fill=p.deco[1])
    dd = (m.date_time.date() - (today or datetime.now().date())).days
    tag = "취소" if m.cancelled else "D-DAY" if dd == 0 else f"D-{dd}" if dd > 0 else "종료"
    big = _f("BlackHanSans-Regular.ttf", 120 if len(tag) <= 3 else 92)
    tw = d.textlength(tag, font=big)
    if crest is not None:  # D-day와 큰 엠블럼을 같은 세로 중심선(CX)에 맞춤
        cx = 668
        size = 96
        big = _f("BlackHanSans-Regular.ttf", size)
        while True:  # 오른쪽 패널(약 240px) 안에 들어가게
            l, t, r, bt = d.textbbox((0, 0), tag, font=big)
            slant = (bt - t) * .2
            if r - l + slant <= 236 or size <= 60:
                break
            size -= 6
            big = _f("BlackHanSans-Regular.ttf", size)
        y0 = round((400 - ((bt - t) + 8 + 106 + 96 + 21)) / 2)  # D-day~리본 묶음을 세로 가운데로
        _shear_text(img, (cx - (r - l + slant) / 2, y0), tag, big, p.badge_text, shadow="#00000033")
        ey = y0 + (bt - t) + 8 + 106
        emblem.draw(img, cx, ey, 212, crest)
        _ribbon(img, cx, ey + 96, team, p)
    else:
        _shear_text(img, (770 - tw - 30, 40), tag, big, p.badge_text, shadow="#00000033")
    # 세로 위치: (MATCH DAY, 날짜, 장소, VS, 게이지). 엠블럼이 있으면 팀 이름 줄이 없어 위로 고르게 당김
    ys = (80, 108, 184, 240, 318)
    if crest is None:  # 엠블럼이 있으면 팀 이름은 오른쪽 리본에만
        d.text((40, 30), team, font=_fit(d, team, "BlackHanSans-Regular.ttf", 26, 360), fill=p.sub)
    else:
        ys = (34, 64, 146, 208, 298)
    if urgent:  # 위아래 경고 띠 + 빨간 '투표 마감 임박' 딱지
        _hazard(d, 0, 12)
        _hazard(d, 388, 400)
        uf = _f("BlackHanSans-Regular.ttf", 27)
        label = "투표 마감 임박!"
        lw = d.textlength(label, font=uf)
        d.rounded_rectangle((36, ys[0] - 14, 36 + lw + 56, ys[0] + 24), radius=8, fill=URGENT_RED, outline="#ffffff", width=3)
        d.ellipse((46, ys[0] - 6, 70, ys[0] + 18), fill="#ffffff")
        d.text((58, ys[0] + 6), "!", font=_f("BlackHanSans-Regular.ttf", 20), fill=URGENT_RED, anchor="mm")
        d.text((80, ys[0] + 5), label, font=uf, fill="#ffffff", anchor="lm")
    else:
        d.text((40, ys[0]), "MATCH DAY", font=_f("BlackHanSans-Regular.ttf", 22), fill=p.accent)
    dt = m.date_time
    when = f"{dt.month}.{dt.day} {WEEK[dt.weekday()]} {dt:%H:%M}"
    _shear_text(img, (36, ys[1]), when, _fit(d, when, "BlackHanSans-Regular.ttf", 58, 470), p.text, shadow="#00000055")
    _shear_text(img, (38, ys[2]), m.place, _fit(d, m.place, "BlackHanSans-Regular.ttf", 38, 440), p.accent)
    if m.opponent:
        vs = _f("BlackHanSans-Regular.ttf", 26)
        d.rounded_rectangle((40, ys[3], 92, ys[3] + 34), radius=6, fill=p.text)
        d.text((66, ys[3] + 17), "VS", font=vs, fill=p.bg, anchor="mm")
        d.text((104, ys[3] + 17), m.opponent, font=_fit(d, m.opponent, "NanumGothic-Bold.ttf", 28, 300), fill=p.text, anchor="lm")
    y = ys[4]
    d.rounded_rectangle((40, y, 380, y + 18), radius=9, fill="#ffffff26")
    frac = min(1, n / max(1, m.max_attend))
    if n:
        d.rounded_rectangle((40, y, 40 + max(18, int(340 * frac)), y + 18), radius=9, fill=p.accent)
    need = m.max_attend - n
    if urgent and need > 0:
        d.text((40, y + 30), f"{need}명 더 필요해요!", font=_f("BlackHanSans-Regular.ttf", 26), fill=p.text)
    else:
        d.text((40, y + 30), f"참석 {n}/{m.max_attend}명", font=_f("NanumGothic-Bold.ttf", 24), fill=p.text)
    label = "지금 투표!" if urgent else "투표하기"
    bf = _f("BlackHanSans-Regular.ttf", 26)
    bw = d.textlength(label, font=bf)
    d.rounded_rectangle((260, y + 26, 260 + bw + 36, y + 62), radius=18, fill=URGENT_RED if urgent else p.text,
                        outline="#ffffff" if urgent else None, width=3 if urgent else 0)
    d.text((260 + 18 + bw / 2, y + 44), label, font=bf, fill="#ffffff" if urgent else p.bg, anchor="mm")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _quarter_height(events):
    return MVP_QUARTER_HEADER + MVP_EVENT_ROW * max(1, len(events)) + 16


def quarter_score(events):
    scored = sum(kind == "득점" for kind, _, _ in events)
    return scored, len(events) - scored


def mvp_height(quarters, participants):
    return (MVP_QUARTERS_TOP + sum(_quarter_height(events) for events in quarters)
            + 68 + 28 * max(1, (len(participants) + 3) // 4))


def _share_event_lines(events, *, goals_only=False):
    for kind, scorer, assist in events:
        if kind == "실점" or (goals_only and kind != "득점"):
            continue
        text = f"{kind} {scorer}".strip()
        if assist:
            text += f" · 도움 {assist}"
        yield from wrap(text, width=17)


def mvp_share_height(quarters, *, include_details=True):
    if not include_details:
        return MVP_SHARE_HEIGHT
    return max(MVP_SHARE_HEIGHT, 266 + sum(30 + 22 * len(list(_share_event_lines(events))) for events in quarters))


def render_mvp(m, team, winners, ours, theirs, quarters, participants, *, preview=False, summary_only=False):
    """MOM 결과 카드. winners: [(이름, 표수)]"""
    height = mvp_share_height(quarters, include_details=not summary_only) if preview else mvp_height(quarters, participants)
    img = Image.new("RGB", (800, height), INK)
    d = ImageDraw.Draw(img)
    display = "BlackHanSans-Regular.ttf"
    label = _f("NanumGothic-Bold.ttf", 22)
    body = _f("NanumGothic-Bold.ttf", 19)
    muted = (204, 222, 212)
    dt = m.date_time
    d.ellipse((768, -140, 1088, 228), outline=Y, width=5)

    def cell(x, y, value, width, font=body, *, anchor="lt", fill=W):
        if d.textlength(value, font=font) > width:
            suffix = "..."
            while value and d.textlength(value + suffix, font=font) > width:
                value = value[:-1]
            value += suffix
        d.text((x, y), value, font=font, anchor=anchor, fill=fill)

    d.text((40, 35), "경기 결과", font=label, anchor="lt", fill=Y)
    d.text((760, 35), f"{dt.month}월 {dt.day}일 ({WEEK[dt.weekday()]})", font=label, anchor="rt", fill=muted)
    score = f"{ours} : {theirs}"
    cell(400, 144 if preview else 128, score, 218, _fit(d, score, display, 68, 218), anchor="mm")
    home, away = team or "우리 팀", m.opponent or "상대 팀"
    if preview:
        for x, name in ((298, home), (502, away)):
            cell(x, 77, name, 155, _fit(d, name, display, 26, 155), anchor="mm")
        d.text((400, 77), "vs", font=body, anchor="mm", fill=muted)
    else:
        for x, name in ((154, home), (646, away)):
            cell(x, 128, name, 220, _fit(d, name, display, 34, 220), anchor="mm")

    d.line((40, 190, 760, 190), fill=(67, 98, 81), width=2)
    mvp_label = "공동 MOM" if len(winners) > 1 else "오늘의 MOM"
    if winners:
        mvp_label += f" · {winners[0][1]}표"
    names = ", ".join(n for n, _ in winners) or "투표 없음"
    if preview:
        center = 400 if summary_only else 209
        d.rounded_rectangle((center - 169, 211, center + 169, 378), radius=20, fill="#1a3529", outline="#698153", width=2)
        d.rounded_rectangle((center - 81, 228, center + 81, 263), radius=17, fill=Y)
        d.arc((center - 65, 236, center - 55, 247), 90, 275, fill=INK, width=2)
        d.arc((center - 51, 236, center - 41, 247), -95, 90, fill=INK, width=2)
        d.rounded_rectangle((center - 59, 234, center - 47, 246), radius=4, fill=INK)
        d.line((center - 53, 245, center - 53, 251), fill=INK, width=2)
        d.line((center - 58, 252, center - 48, 252), fill=INK, width=2)
        d.text((center + 15, 237), "공동 MOM" if len(winners) > 1 else "오늘의 MOM", font=body, anchor="mt", fill=INK)
        cell(center, 278, names, 296, _fit(d, names, display, 64, 296), anchor="mt", fill=Y)
        if winners:
            d.text((center, 345), f"{winners[0][1]}표", font=label, anchor="mt", fill=W)
    if preview and not summary_only:
        d.line((400, 211, 400, height - 30), fill=(67, 98, 81), width=2)
        d.text((430, 217), "쿼터별 기록", font=label, anchor="lt", fill=Y)
        y = 252
        for quarter, events in enumerate(quarters, 1):
            scored, conceded = quarter_score(events)
            d.text((430, y), f"{quarter}쿼터", font=body, anchor="lt", fill=muted)
            d.text((760, y), f"{scored} : {conceded}", font=body, anchor="rt", fill=W)
            y += 24
            for line in _share_event_lines(events):
                d.text((446, y), line, font=body, anchor="lt", fill=W)
                y += 22
            y += 6
    elif not preview:
        d.text((400, 225), mvp_label, font=label, anchor="mt", fill=W)
        cell(400, 268, names, 720, _fit(d, names, display, 76, 720), anchor="mt", fill=Y)
        d.line((40, 373, 760, 373), fill=(67, 98, 81), width=2)
        d.text((40, 406), "쿼터별 경기 기록", font=label, fill=Y)
        quarter_y = MVP_QUARTERS_TOP
        for quarter, events in enumerate(quarters, 1):
            scored, conceded = quarter_score(events)
            d.rounded_rectangle((40, quarter_y, 760, quarter_y + 34), radius=7, fill=(32, 49, 41))
            d.text((54, quarter_y + 8), f"{quarter}쿼터", font=label, anchor="lt", fill=W)
            d.text((746, quarter_y + 8), f"{scored} : {conceded}", font=label, anchor="rt", fill=W)
            for i, (kind, scorer, assist) in enumerate(events or [("기록 없음", "", "")]):
                y = quarter_y + MVP_QUARTER_HEADER + MVP_EVENT_ROW * i
                cell(54, y, kind, 94, fill=muted)
                cell(158, y, scorer, 270)
                if assist:
                    cell(454, y, f"도움 {assist}", 292, fill=muted)
            quarter_y += _quarter_height(events)
        roster_y = quarter_y + 12
        d.text((40, roster_y), f"참가 선수 {len(participants)}명", font=label, fill=Y)
        for i, name in enumerate(participants or ["등록된 참가 선수 없음"]):
            cell(40 + 180 * (i % 4), roster_y + 31 + 28 * (i // 4), name, 172 if participants else 720)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _quarter_rows_height(quarters):
    return sum(40 + 30 * len(list(_share_event_lines(events, goals_only=True))) for events in quarters)


def quarter_share_height(quarters):
    return 114 + _quarter_rows_height(quarters)


def render_quarter_share(m, team, quarters, *, height=None):
    variant = mvp_card_variant(m)
    img, d, theme = _share_canvas(height or quarter_share_height(quarters), variant)
    title = _f("BlackHanSans-Regular.ttf", 36)
    label = _f("NanumGothic-Bold.ttf", 24)
    d.text((40, 30), "쿼터별 상세 기록", font=title, anchor="lt", fill=theme.accent)
    d.text((760, 39), f"{m.date_time.month}월 {m.date_time.day}일", font=label, anchor="rt", fill=theme.muted)
    matchup = f"{team or '우리 팀'} vs {m.opponent or '상대 팀'}"
    d.text((40, 76), matchup, font=_fit(d, matchup, "NanumGothic-Bold.ttf", 22, 720), anchor="lt", fill=theme.muted)
    _draw_quarter_rows(d, quarters, theme, variant, 108)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _draw_quarter_rows(d, quarters, theme, variant, y, *, show_score=False):
    label = _f("NanumGothic-Bold.ttf", 24)
    for quarter, events in enumerate(quarters, 1):
        scored, conceded = quarter_score(events)
        score = f"{scored} : {conceded}" if show_score else f"{scored}득점"
        d.rounded_rectangle((40, y, 760, y + 34), radius=8, fill=theme.background if variant == 1 else theme.panel, outline=theme.line)
        d.text((54, y + 5), f"{quarter}쿼터", font=label, anchor="lt", fill=theme.accent)
        d.text((746, y + 5), score, font=label, anchor="rt", fill=theme.text)
        y += 40
        for line in _share_event_lines(events, goals_only=True):
            d.text((54, y), line, font=label, anchor="lt", fill=theme.text)
            y += 30


def _roster_rows(names):
    cells = [wrap(name, width=8) or ["이름 미등록"] for name in names]
    for i in range(0, len(cells), 3):
        row = cells[i:i + 3]
        yield row, 12 + 26 * max(map(len, row))


def _roster_group_height(names):
    return max(68, 26 + sum(height for _, height in _roster_rows(names)))


def mvp_roster_height(roster):
    return max(400, 114 + sum(_roster_group_height(names) for _, names in roster))


def render_mvp_roster(roster, variant, *, height=None):
    img, d, theme = _share_canvas(height or mvp_roster_height(roster), variant)
    display = "BlackHanSans-Regular.ttf"
    regular = "NanumGothic-Bold.ttf"
    label = _f(regular, 23)
    labels = {"GK": "골키퍼", "DF": "수비수", "MF": "미드필더", "FW": "공격수"}
    count = sum(len(names) for _, names in roster)
    d.text((40, 34), "참가 선수", font=_f(display, 38), anchor="lt", fill=theme.accent)
    d.text((760, 45), f"{count}명", font=label, anchor="rt", fill=theme.muted)
    y = 90
    for position, names in roster:
        d.line((40, y, 760, y), fill=theme.line, width=2)
        d.text((40, y + 13), position, font=_f(display, 26), anchor="lt", fill=theme.accent)
        d.text((40, y + 42), labels[position], font=_f(regular, 17), anchor="lt", fill=theme.muted)
        row_y = y + 15
        for row, height in _roster_rows(names):
            for column, lines in enumerate(row):
                for i, line in enumerate(lines):
                    x = 190 + 190 * column
                    d.text((x, row_y + 26 * i), line, font=label, anchor="lt", fill=theme.text)
            row_y += height
        y += _roster_group_height(names)
    if not roster:
        d.text((40, 120), "등록된 참가 선수 없음", font=label, anchor="lt", fill=theme.muted)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render_clean(m, team, n, today=None, *, palette=None, crest=None):
    """투표 링크 카드 (정리판): 무늬 없이 D-day·날짜·구장·인원만 크게. D-2부터는 마감 임박 표시."""
    p = palette or THEME_MATCH[""]
    urgent = vote_urgent(m, today)
    img = Image.new("RGB", (800, 400), p.bg)
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(-400, 800, 26):  # 속도선
        d.line([(x, 400), (x + 230, 0)], fill=p.stripe, width=10)
    if p.deco[:1] == ("bigstars",):
        _big_stars(img, [(110, 330, 120, .2), (330, 60, 90, -.3), (250, 260, 60, .5), (20, 90, 70, .1)], (255, 255, 255, 30))
    d.polygon([(540, 0), (800, 0), (800, 400), (400, 400)], fill=p.accent)
    if p.deco[:1] == ("bigstars",):
        _big_stars(img, [(800, 40, 110, .15), (520, 390, 80, -.2)], (10, 31, 110, 30))
    d.polygon([(500, 0), (528, 0), (388, 400), (360, 400)], fill=p.accent + "88")
    if p.deco[:1] == ("stripes",):
        d.polygon([(418, 400), (440, 400), (562, 0), (540, 0)], fill=p.deco[1])
    if urgent:
        _hazard(d, 0, 14)
    dd = (m.date_time.date() - (today or datetime.now().date())).days
    tag = "취소" if m.cancelled else "D-DAY" if dd == 0 else f"D-{dd}" if dd > 0 else "종료"
    M = 44  # 왼쪽 글자와 같은 바깥 여백
    tf = _fit(d, tag, "BlackHanSans-Regular.ttf", 96, 230)
    l, t, r, b = d.textbbox((0, 0), tag, font=tf)
    th = b - t
    if crest is not None:
        em = Image.open(io.BytesIO(emblem.png(crest, 512))).convert("RGBA")
        em = em.crop(em.getbbox() or (0, 0, 512, 512))
        rw = 196  # 리본(꼬리 포함 rw+52)의 오른쪽 끝을 바깥 여백에 맞춤
        cx = 800 - M - (rw / 2 + 26)
        ry = 400 - M - 21
        em.thumbnail((240, ry + 6 - (M + th + 14)), Image.LANCZOS)
        img.paste(em, (round(cx - em.width / 2), ry + 6 - em.height), em)
        _ribbon(img, cx, ry, team, p, w=rw)
    else:
        cx = 800 - M - 120
        d.text((cx, 262), team, font=_fit(d, team, "BlackHanSans-Regular.ttf", 40, 240), anchor="mm", fill=p.badge_text)
    tw = r - l + th * .2
    if m.cancelled:
        d.rounded_rectangle((512, 20, 770, 125), radius=20, fill="#b91c1c", outline="#ffffff", width=4)
        d.text((641, 75), "경기 취소", font=_f("BlackHanSans-Regular.ttf", 56), fill="#ffffff", anchor="mm")
    else:
        _shear_text(img, (min(cx - tw / 2, 800 - M - tw), M - t * 0 - 4), tag, tf,
                    URGENT_RED if urgent else p.badge_text, shadow="#00000033",
                    stroke=4 if urgent else 0, stroke_fill="#ffffff")
    if urgent:
        uf = _f("BlackHanSans-Regular.ttf", 30)
        label = "투표 마감 임박"
        lw = d.textlength(label, font=uf)
        d.rounded_rectangle((40, 34, 40 + lw + 32, 80), radius=10, fill=URGENT_RED, outline="#ffffff", width=3)
        d.text((56, 57), label, font=uf, fill="#ffffff", anchor="lm")
    else:
        d.text((44, 44), "MATCH DAY", font=_f("BlackHanSans-Regular.ttf", 26), fill=p.accent)
    dt = m.date_time
    when = f"{dt.month}.{dt.day} {WEEK[dt.weekday()]} {dt:%H:%M}"
    when_font = _fit(d, when, "BlackHanSans-Regular.ttf", 64, 420)
    place_font = _fit(d, m.place, "BlackHanSans-Regular.ttf", 38, 380)
    when_width = _shear_text(img, (40, 98), when, when_font, p.text, shadow="#00000055")
    place_width = _shear_text(img, (42, 182), m.place, place_font, p.accent)
    if m.cancelled:
        for x, y, value, font, width in (
            (40, 98, when, when_font, when_width),
            (42, 182, m.place, place_font, place_width),
        ):
            _, top, _, bottom = d.textbbox((0, 0), value, font=font)
            middle = y + (bottom - top) // 2
            d.line((x, middle, x + width, middle), fill=p.bg, width=8)
            d.line((x, middle, x + width, middle), fill=p.text, width=4)
    if m.opponent:
        d.text((44, 240), f"vs {m.opponent}", font=_fit(d, f"vs {m.opponent}", "NanumGothic-Bold.ttf", 28, 400), fill=p.sub)
    need = m.max_attend - n
    count = f"{need}명 더 필요해요!" if urgent and need > 0 else f"참석 {n} / {m.max_attend}명"
    d.text((44, 296), count, font=_fit(d, count, "BlackHanSans-Regular.ttf", 40, 320), fill=p.text)
    d.rounded_rectangle((44, 352, 350, 366), radius=7, fill="#ffffff2e" if p.bg != "#ffffff" else "#0000001a")
    if n:
        d.rounded_rectangle((44, 352, 44 + max(14, int(306 * min(1, n / max(1, m.max_attend)))), 366), radius=7,
                            fill=URGENT_RED if urgent and need > 0 else p.accent)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render_invite(team, match):
    """초대 링크 카드: 팀 이름·다음 경기·엠블럼."""
    p = team_match_palette(team)
    img = Image.new("RGB", (800, 400), p.bg)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(540, 0), (800, 0), (800, 400), (420, 400)], fill=_mix(p.bg, p.text, .14))
    d.polygon([(516, 0), (546, 0), (426, 400), (396, 400)], fill=p.accent)
    display = "BlackHanSans-Regular.ttf"
    d.text((44, 64), "팀원 초대장", font=_f(display, 30), fill=p.accent, anchor="lt")
    d.text((44, 130), team.name, font=_fit(d, team.name, display, 76, 370), fill=p.text, anchor="lt")
    if match:
        dt = match.date_time
        lines = [f"{dt.month}월 {dt.day}일 ({WEEK[dt.weekday()]}) {dt:%H:%M}", match.place]
    else:
        lines = ["설치 없이 카카오로 가입", "참석 투표와 기록을 한곳에서"]
    for i, line in enumerate(lines):
        d.text((44, 250 + i * 46), line, font=_fit(d, line, "NanumGothic-Bold.ttf", 30, 330), fill=p.text if not i else p.sub, anchor="lt")
    emblem.draw(img, 640, 200, 230, team)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
