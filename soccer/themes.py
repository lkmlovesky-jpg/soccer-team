"""팀 테마 목록. 스타일은 static/themes.css 의 :root[data-skin=키] 블록."""
import re

# (키, 이름, 주소창 색)
THEMES = [
    ("", "기본", "#0b6b37"),
    ("a", "나이트 피치", "#0a120e"),
    ("b", "클린 라이트", "#ffffff"),
    ("c", "팀 컬러", None),
    ("d", "스코어보드", "#111111"),
    ("e", "소프트 잔디", "#2e9d5c"),
    ("k", "로열 퍼플", "#38003c"),
    ("l", "스타 나이트", "#050d2e"),
    ("m", "챔피언 나이트", "#02041a"),
    ("f", "선셋 매치", "#8e2f5c"),
    ("g", "아이스 블루", "#10223a"),
    ("h", "빈티지 클럽", "#1e4d2b"),
    ("i", "오로라 글래스", "#1a1446"),
    ("j", "블랙 골드", "#0d0d0d"),
]
THEME_KEYS = {k for k, _, _ in THEMES}
COLOR_PRESETS = [
    ("#1d2d63", "#d63a3a", "네이비·레드"), ("#111111", "#ffc400", "블랙·옐로"),
    ("#1f74c9", "#ffffff", "블루·화이트"), ("#b3142b", "#111111", "레드·블랙"),
    ("#4b2a83", "#e0b43c", "퍼플·골드"), ("#0b6b37", "#ffffff", "그린·화이트"),
]
DEFAULT_COLORS = ("#1d2d63", "#d63a3a")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def valid_color(value):
    return value.lower() if value and _HEX.match(value) else None


def theme_name(key):
    return next((n for k, n, _ in THEMES if k == (key or "")), "기본")


# 팀 만들 때 고르는 유니폼 색
KIT_COLORS = [("#ffffff", "흰색"), ("#111111", "검정"), ("#8a9099", "회색"), ("#d62828", "빨강"), ("#7d1128", "버건디"),
              ("#f26a1b", "주황"), ("#ffd21f", "노랑"), ("#0b6b37", "초록"), ("#5bb8ec", "하늘색"), ("#1f5fd0", "파랑"),
              ("#1d2d63", "네이비"), ("#5b2a92", "보라"), ("#f48fb1", "분홍")]


def _white_contrast(color):
    v = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return 1.05 / (.2126 * v[0] + .7152 * v[1] + .0722 * v[2] + .05)


def _readable(color):
    """흰 글자가 읽힐 때까지 조금 어둡게. 흰색·노랑처럼 너무 밝으면 None."""
    if _white_contrast(color) < 2.6:
        return None
    while _white_contrast(color) < 4.5:
        color = "#" + "".join(f"{int(int(color[i:i + 2], 16) * .96):02x}" for i in (1, 3, 5))
    return color


def team_colors(team):
    """팀 컬러 테마의 (머리말·버튼 색, 강조색). 밝은 유니폼은 글자가 읽히는 쪽을 씀."""
    c1 = valid_color(getattr(team, "color1", None)) or DEFAULT_COLORS[0]
    c2 = valid_color(getattr(team, "color2", None)) or DEFAULT_COLORS[1]
    if _readable(c1):
        return _readable(c1), c2
    return _readable(c2) or "#1f2937", c1


def theme_meta_color(team):
    key = (team.skin or "") if team else ""
    if key == "c":
        return team_colors(team)[0]
    return next((c for k, _, c in THEMES if k == key), "#0b6b37")


_FONTS = {"c": "&family=Do+Hyeon", "e": "&family=Jua", "g": "&family=IBM+Plex+Sans+KR:wght@400;700",
          "h": "&family=Nanum+Myeongjo:wght@800", "k": "&family=Exo+2:ital,wght@1,800", "m": "&family=Exo+2:ital,wght@1,800",
          "l": "&family=Nanum+Myeongjo:wght@800"}


def theme_font(team):
    """테마가 쓰는 구글 글꼴을 기본 글꼴 요청에 덧붙일 조각."""
    return _FONTS.get((team.skin or "") if team else "", "")
