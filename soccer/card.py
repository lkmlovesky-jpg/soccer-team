"""카톡 공유용 경기 카드 이미지 (800x400 PNG). 폰트: Black Han Sans, 나눔고딕 (OFL)."""
import io
import os
from datetime import datetime
from hashlib import sha256
from textwrap import wrap
from PIL import Image, ImageDraw, ImageFont

FONTS = os.path.join(os.path.dirname(__file__), "static", "fonts")
WEEK = "월화수목금토일"
G, G2, Y, W, INK = (11, 107, 55), (16, 128, 57), (255, 212, 0), (255, 255, 255), (19, 32, 26)
NOTICE_CARD_VERSION = 3
MVP_CARD_VERSION = 11
MVP_SHARE_HEIGHT = 400
MVP_QUARTERS_TOP = 449
MVP_QUARTER_HEADER = 43
MVP_EVENT_ROW = 28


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
    """MVP 결과 카드. winners: [(이름, 표수)]"""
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
    mvp_label = "공동 MVP" if len(winners) > 1 else "오늘의 MVP"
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
        d.text((center + 15, 237), "공동 MVP" if len(winners) > 1 else "오늘의 MVP", font=body, anchor="mt", fill=INK)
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


def quarter_share_height(quarters):
    return 114 + sum(40 + 30 * len(list(_share_event_lines(events, goals_only=True))) for events in quarters)


def render_quarter_share(m, team, quarters):
    img = Image.new("RGB", (800, quarter_share_height(quarters)), INK)
    d = ImageDraw.Draw(img)
    title = _f("BlackHanSans-Regular.ttf", 36)
    label = _f("NanumGothic-Bold.ttf", 24)
    muted = (204, 222, 212)
    d.text((40, 30), "쿼터별 상세 기록", font=title, anchor="lt", fill=Y)
    d.text((760, 39), f"{m.date_time.month}월 {m.date_time.day}일", font=label, anchor="rt", fill=muted)
    matchup = f"{team or '우리 팀'} vs {m.opponent or '상대 팀'}"
    d.text((40, 76), matchup, font=_fit(d, matchup, "NanumGothic-Bold.ttf", 22, 720), anchor="lt", fill=muted)
    y = 108
    for quarter, events in enumerate(quarters, 1):
        scored, _ = quarter_score(events)
        d.rounded_rectangle((40, y, 760, y + 34), radius=8, fill=(32, 49, 41))
        d.text((54, y + 5), f"{quarter}쿼터", font=label, anchor="lt", fill=Y)
        d.text((746, y + 5), f"{scored}득점", font=label, anchor="rt", fill=W)
        y += 40
        for line in _share_event_lines(events, goals_only=True):
            d.text((54, y), line, font=label, anchor="lt", fill=W)
            y += 30
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _roster_rows(names):
    cells = [wrap(name, width=8) or ["이름 미등록"] for name in names]
    for i in range(0, len(cells), 3):
        row = cells[i:i + 3]
        yield row, 12 + 26 * max(map(len, row))


def _roster_group_height(names):
    return max(68, 26 + sum(height for _, height in _roster_rows(names)))


def mvp_roster_height(roster):
    return max(400, 114 + sum(_roster_group_height(names) for _, names in roster))


def render_mvp_roster(roster):
    img = Image.new("RGB", (800, mvp_roster_height(roster)), INK)
    d = ImageDraw.Draw(img)
    display = "BlackHanSans-Regular.ttf"
    regular = "NanumGothic-Bold.ttf"
    label = _f(regular, 23)
    muted = (204, 222, 212)
    labels = {"GK": "골키퍼", "DF": "수비수", "MF": "미드필더", "FW": "공격수"}
    count = sum(len(names) for _, names in roster)
    d.text((40, 34), "참가 선수", font=_f(display, 38), anchor="lt", fill=Y)
    d.text((760, 45), f"{count}명", font=label, anchor="rt", fill=muted)
    y = 90
    for position, names in roster:
        d.line((40, y, 760, y), fill=(67, 98, 81), width=2)
        d.text((40, y + 13), position, font=_f(display, 26), anchor="lt", fill=Y)
        d.text((40, y + 42), labels[position], font=_f(regular, 17), anchor="lt", fill=muted)
        row_y = y + 15
        for row, height in _roster_rows(names):
            for column, lines in enumerate(row):
                for i, line in enumerate(lines):
                    x = 190 + 190 * column
                    d.text((x, row_y + 26 * i), line, font=label, anchor="lt", fill=W)
            row_y += height
        y += _roster_group_height(names)
    if not roster:
        d.text((40, 120), "등록된 참가 선수 없음", font=label, anchor="lt", fill=muted)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
