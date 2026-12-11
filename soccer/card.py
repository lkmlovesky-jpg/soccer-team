"""카톡 공유용 경기 카드 이미지 (800x400 PNG). 폰트: Black Han Sans, 나눔고딕 (OFL)."""
import io
import os
from datetime import datetime
from hashlib import sha256
from PIL import Image, ImageDraw, ImageFont

FONTS = os.path.join(os.path.dirname(__file__), "static", "fonts")
WEEK = "월화수목금토일"
G, G2, Y, W, INK = (11, 107, 55), (16, 128, 57), (255, 212, 0), (255, 255, 255), (19, 32, 26)
NOTICE_CARD_VERSION = 3


def share_version(match, team_name, notice=False):
    fields = (match.date_time.isoformat(), match.place, match.address,
              match.opponent, match.formation, match.max_attend, match.cancelled, match.schedule_revision, team_name)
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


def render(m, team, n, today=None, *, notice=False):
    """m: Match, team: 팀 이름, n: 참석 인원."""
    img = Image.new("RGB", (800, 400), G)
    d = ImageDraw.Draw(img)
    for x in range(0, 800, 100):  # 잔디 줄무늬
        d.rectangle([x, 0, x + 49, 400], fill=G2)
    d.ellipse([560, -120, 880, 200], outline=(255, 255, 255, 60), width=4)
    d.line([0, 340, 800, 340], fill=(255, 255, 255), width=2)
    head = _f("BlackHanSans-Regular.ttf", 28)
    d.text((40, 32), team, font=head, fill=Y)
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
                        radius=12 if notice else 10, fill="#ff8975" if notice else Y)
    d.text((760 - tw - pad, 33), tag, font=tf, fill="#351711" if notice else INK)
    dt = m.date_time
    when = f"{dt.month}월 {dt.day}일 ({WEEK[dt.weekday()]}) {dt:%H:%M}"
    d.text((40, 88), when, font=_fit(d, when, "BlackHanSans-Regular.ttf", 64, 720), fill=W)
    d.text((40, 178), m.place, font=_fit(d, m.place, "BlackHanSans-Regular.ttf", 54, 720), fill=Y)
    detail = f"vs {m.opponent}" if m.opponent else m.address
    if m.opponent or (detail and not notice):
        d.text((42, 252), detail,
               font=_fit(d, detail, "NanumGothic-Bold.ttf", 30, 716), fill=(220, 236, 226))
    foot = _f("NanumGothic-Bold.ttf", 28)
    d.text((40, 352), f"참석 {n}/{m.max_attend}명", font=foot, fill=W)
    fm = f"{m.formation} · 투표하러 가기 ›"
    d.text((760 - d.textlength(fm, font=foot), 352), fm, font=foot, fill=Y)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def mvp_height(scorers, assists, participants):
    return 475 + 27 * max(1, len(scorers), len(assists)) + 28 * max(1, (len(participants) + 3) // 4)


def render_mvp(m, team, winners, ours, theirs, scorers=(), assists=(), participants=()):
    """MVP 결과 카드. winners: [(이름, 표수)]"""
    img = Image.new("RGB", (800, mvp_height(scorers, assists, participants)), INK)
    d = ImageDraw.Draw(img)
    d.ellipse([520, -160, 920, 240], outline=Y, width=5)
    head = _f("BlackHanSans-Regular.ttf", 28)
    dt = m.date_time
    vs = f" vs {m.opponent}" if getattr(m, "opponent", None) else ""
    top = f"{team}{vs}  {dt.month}/{dt.day} ({WEEK[dt.weekday()]})"
    d.text((40, 32), top, font=_fit(d, top, "BlackHanSans-Regular.ttf", 28, 560), fill=Y)
    d.text((40, 84), "오늘의 MVP", font=_f("BlackHanSans-Regular.ttf", 44), fill=W)
    names = ", ".join(n for n, _ in winners) or "투표 없음"
    d.text((40, 150), names, font=_fit(d, names, "BlackHanSans-Regular.ttf", 96, 700), fill=Y)
    if winners:
        sub = f"{winners[0][1]}표" + (", 공동 MVP" if len(winners) > 1 else "")
        d.text((44, 270), sub, font=_f("NanumGothic-Bold.ttf", 30), fill=W)
    d.line([0, 340, 800, 340], fill=(255, 255, 255), width=2)
    foot = _f("NanumGothic-Bold.ttf", 28)
    d.text((40, 352), f"스코어 {ours} : {theirs}", font=foot, fill=W)
    t2 = "기록 보러 가기 ›"
    d.text((760 - d.textlength(t2, font=foot), 352), t2, font=foot, fill=Y)
    label = _f("NanumGothic-Bold.ttf", 22)
    body = _f("NanumGothic-Bold.ttf", 19)

    def cell(x, y, value, width):
        if d.textlength(value, font=body) > width:
            while value and d.textlength(value + "…", font=body) > width:
                value = value[:-1]
            value += "…"
        d.text((x, y), value, font=body, fill=W)

    d.text((40, 406), "득점", font=label, fill=Y)
    d.text((412, 406), "도움", font=label, fill=Y)
    for x, entries in ((40, scorers), (412, assists)):
        for i, value in enumerate(entries or ["기록 없음"]):
            cell(x, 438 + 27 * i, value, 340)
    roster_y = 448 + 27 * max(1, len(scorers), len(assists))
    d.text((40, roster_y), f"참가 선수 {len(participants)}명", font=label, fill=Y)
    for i, name in enumerate(participants or ["등록된 참가 선수 없음"]):
        cell(40 + 180 * (i % 4), roster_y + 31 + 28 * (i // 4), name, 172 if participants else 720)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
