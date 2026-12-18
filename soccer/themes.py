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


def theme_meta_color(team):
    key = (team.skin or "") if team else ""
    if key == "c":
        return team.color1 or DEFAULT_COLORS[0]
    return next((c for k, _, c in THEMES if k == key), "#0b6b37")


_FONTS = {"c": "&family=Do+Hyeon", "e": "&family=Jua", "g": "&family=IBM+Plex+Sans+KR:wght@400;700",
          "h": "&family=Nanum+Myeongjo:wght@800", "k": "&family=Exo+2:ital,wght@1,800", "m": "&family=Exo+2:ital,wght@1,800",
          "l": "&family=Nanum+Myeongjo:wght@800"}


def theme_font(team):
    """테마가 쓰는 구글 글꼴을 기본 글꼴 요청에 덧붙일 조각."""
    return _FONTS.get((team.skin or "") if team else "", "")
