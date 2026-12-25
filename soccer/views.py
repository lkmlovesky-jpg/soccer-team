import calendar as cal
import hmac
from collections import Counter
from hashlib import sha256
from secrets import compare_digest, token_hex
from datetime import date, datetime, timedelta
from unicodedata import normalize
from urllib.parse import quote
from flask import current_app as app
from flask import Blueprint, abort, flash, g, jsonify, make_response, redirect, render_template, request, session, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from holidays import country_holidays
from itsdangerous import BadData, URLSafeTimedSerializer
from . import weather
from .assign import AssignError, Player, assign, MIN_N, partial_lineup, starting_keeper
from .auth import login_required, perm_required
from .formations import FORMATIONS, GROUP, place, target
from .models import (db, Attendance, DuesHistory, DuesPayment, FavPlace, Goal, Match, Member, MvpVote,
                     OpponentProfile, QuarterAssignment, Team, TeamBallot, POSITIONS, ROLES, NOTES, STATUSES, match_now)
from . import card, emblem
from .polls import active_poll_notices

bp = Blueprint("views", __name__)


def _attendees(match):
    """참석자. 선착순 → 조퇴 → 보통 → 지각."""
    rows = Attendance.query.filter_by(match_id=match.id, vote="attend").all()
    for a in rows:  # 예전 형식(note="leave3") → leave 칸으로 옮김
        if (a.note or "").startswith("leave"):
            a.leave, a.note = int(a.note[5:]), None
    rank = lambda a: 0 if a.note == "early" else 3 if a.note == "late" else 1 if a.leave else 2  # 1쿼터 우선순위
    return sorted(rows, key=lambda a: (rank(a), (a.first_come_at or a.voted_at) if a.note == "early" else a.voted_at,
                                       a.member_id))


def _first_come_ranks(attendees):
    selected = [a for a in attendees if a.note == "early"][:11]
    return {str(a.member_id): index for index, a in enumerate(selected, 1)}


def _opponent_key(name):
    return normalize("NFKC", name or "").strip().casefold()


def _opponent_profiles(team_id):
    profiles = OpponentProfile.query.filter_by(team_id=team_id).all()
    return {_opponent_key(name): profile for profile in profiles for name in [profile.name, *profile.aliases]}


def _opponent_name(team_id, value):
    name = value.strip()[:40]
    if not name:
        return None
    profile = _opponent_profiles(team_id).get(_opponent_key(name))
    return profile.name if profile else name


def _opponents(team_id):
    names = db.session.query(Match.opponent).filter(
        Match.team_id == team_id, Match.status == "done", Match.cancelled.is_(False), Match.opponent.isnot(None)
    ).group_by(Match.opponent).order_by(func.max(Match.date_time).desc(), Match.opponent)
    profiles = _opponent_profiles(team_id)
    unique = {}
    for (name,) in names:
        name = name.strip()
        if name and name != "자체경기":
            profile = profiles.get(_opponent_key(name))
            canonical = profile.name if profile else name
            unique.setdefault(_opponent_key(canonical), canonical)
    return list(unique.values())


def _h2h(m):
    """m 이전에 같은 상대와 치른 종료 경기의 승/무/패."""
    if not m.opponent or m.is_scrim:
        return None
    r = {"w": 0, "d": 0, "l": 0}
    past = Match.query.filter(Match.team_id == m.team_id, Match.id != m.id, Match.status == "done",
                              Match.date_time < m.date_time,
                              func.lower(Match.opponent) == m.opponent.strip().lower())
    for x in past:
        gs = Goal.query.filter_by(match_id=x.id, deleted_at=None).all()
        us = sum(1 for e in gs if e.kind == "goal")
        them = len(gs) - us
        r["w" if us > them else "d" if us == them else "l"] += 1
    return r


def _my_match(mid):
    """내 팀 경기만 (다른 팀 경기 번호는 404)."""
    return Match.query.filter_by(id=mid, team_id=g.me.team_id).first_or_404()


def _max_attend(value):
    """적정 인원(참석 기준): 11~30명. 넘어도 투표는 받고 용병 모집 기준으로만 씀."""
    try:
        return min(max(int(value), 11), 30)
    except (TypeError, ValueError):
        abort(400)


def _today():
    return match_now().date()


def _match_tab(m):
    """기록 탭에서 열었거나 마무리(또는 3일 지난) 경기면 하단 탭은 '기록', 아니면 '경기'."""
    archived = m.status == "done" and (m.wrapped or m.date_time.date() < _today() - timedelta(days=3))
    return "record" if archived or request.args.get("from") == "records" else None


# ---------- 홈: 달력 일정 ----------
@bp.get("/")
@login_required
def index():
    """경기 당일은 오늘 기록, 그 외에는 다음 경기 투표."""
    today = _today()
    matches = Match.query.filter(Match.team_id == g.me.team_id, Match.cancelled.is_(False))
    tomorrow = datetime.combine(today + timedelta(days=1), datetime.min.time())
    todays_match = matches.filter(Match.date_time >= datetime.combine(today, datetime.min.time()), Match.date_time < tomorrow) \
        .order_by(Match.date_time, Match.id).first()
    if todays_match and not todays_match.wrapped:
        anchor = "mvp" if todays_match.status == "done" and todays_match.mvp_state != "ready" else None
        return redirect(url_for("views.record", mid=todays_match.id, _anchor=anchor))
    upcoming = matches.filter(Match.status != "done", Match.date_time >= tomorrow) \
        .order_by(Match.date_time, Match.id).first()
    return redirect(url_for("views.match", mid=upcoming.id) if upcoming else url_for("views.home"))


@bp.get("/calendar")
@login_required
def home():
    ym = request.args.get("ym")
    t = _today()
    try:
        month = date.fromisoformat(f"{ym}-01") if ym else t
    except ValueError:
        month = t
    y, mo = month.year, month.month
    session["calendar_month"] = f"{y:04d}-{mo:02d}"
    weeks = cal.Calendar(firstweekday=6).monthdatescalendar(y, mo)
    first, last = weeks[0][0], weeks[-1][-1]  # 앞뒤 달 칸까지 표시
    public_holidays = country_holidays("KR", years={first.year, last.year}, language="ko")
    matches = Match.query.filter_by(team_id=g.me.team_id)
    ms = matches.filter(func.date(Match.date_time) >= first,
                        func.date(Match.date_time) <= last).order_by(Match.date_time, Match.id).all()
    days = {}
    for m in ms:
        days.setdefault(m.date_time.date(), m)
    upcoming = matches.filter(Match.cancelled.is_(False), Match.status != "done",
                              Match.date_time >= datetime.combine(t + timedelta(days=1), datetime.min.time())) \
        .order_by(Match.date_time, Match.id).limit(5).all()
    upcoming_ids = [m.id for m in upcoming]
    cnt = dict(db.session.query(Attendance.match_id, func.count()).filter_by(vote="attend")
               .filter(Attendance.match_id.in_(upcoming_ids))
               .group_by(Attendance.match_id).all())
    mine = {a.match_id: a.vote for a in Attendance.query.filter_by(member_id=g.me.id)
            .filter(Attendance.match_id.in_(upcoming_ids))}
    prev = f"{y - (mo == 1)}-{12 if mo == 1 else mo - 1:02d}"
    nxt = f"{y + (mo == 12)}-{1 if mo == 12 else mo + 1:02d}"
    return render_template("calendar.html", y=y, mo=mo, weeks=weeks, days=days, today=t, public_holidays=public_holidays,
                           upcoming=upcoming, cnt=cnt, mine=mine, prev=prev, nxt=nxt,
                           formations=FORMATIONS, venues=_venues(), tab="home",
                           venue_history=_venue_history(g.me.team_id) if g.me.can("schedule") else (),
                           last=Match.query.filter_by(team_id=g.me.team_id).order_by(Match.id.desc()).first(),
                           opps=_opponents(g.me.team_id))


def _venue_history(team_id):
    rows = db.session.query(Match.place, Match.address, Match.lat, Match.lon).filter(
        Match.team_id == team_id, Match.cancelled.is_(False),
        (Match.date_time < match_now()) | (Match.status == "done")
    ).order_by(Match.date_time.desc(), Match.id.desc())
    venues = {}
    for name, address, lat, lon in rows:
        key = (_opponent_key(name), _opponent_key(address))
        row = dict(name=name, address=address or "", lat=lat, lon=lon)
        if key not in venues or (venues[key]["lat"] is None and lat is not None and lon is not None):
            venues[key] = row
    return venues.values()


def _venues(n=8):
    """즐겨찾기 구장 먼저, 그다음 경기를 많이 한 구장 순."""
    out = [dict(name=f.name, addr=f.address or "", lat=f.lat, lon=f.lon, fav=True)
           for f in FavPlace.query.filter_by(team_id=g.me.team_id).order_by(FavPlace.name)]
    have = {v["name"] for v in out}
    rows = db.session.query(Match.place, func.max(Match.address), func.max(Match.lat), func.max(Match.lon)) \
        .filter(Match.team_id == g.me.team_id, Match.lat.isnot(None)) \
        .group_by(Match.place).order_by(func.count().desc()).limit(n).all()
    out += [dict(name=p, addr=a or "", lat=la, lon=lo, fav=False) for p, a, la, lo in rows if p not in have]
    return out[:n]


@bp.post("/matches")
@perm_required("schedule")
def create_match():
    f = request.form
    target = db.session.get(Team, g.me.team_id).target_attendance
    m = Match(team_id=g.me.team_id, place=f["place"], address=f.get("address") or None,
              date_time=datetime.fromisoformat(f.get("date_time") or f"{f['date']}T{f.get('time') or '08:00'}"),
              formation=f.get("formation", "4-4-2"), max_attend=_max_attend(f.get("max_attend") or target),
              opponent=_opponent_name(g.me.team_id, f.get("opponent", "")))
    if f.get("lat") and f.get("lon"):  # 장소 검색에서 고른 좌표
        m.lat, m.lon = float(f["lat"]), float(f["lon"])
    else:
        ll = weather.geocode(m.address or m.place)
        if ll:
            m.lat, m.lon = ll
    past = m.date_time.date() < _today()
    if not past:
        team = Team.query.filter_by(id=m.team_id).with_for_update().one()
        m.mvp_vote_card = team.next_mvp_vote_card
        team.next_mvp_vote_card = (m.mvp_vote_card + 1) % card.MVP_VOTE_CARD_COUNT
    db.session.add(m)
    db.session.flush()
    if past:
        next_url = url_for("views.record", mid=m.id)
        share = None
    else:
        # 시작 안내에서 만든 첫 경기면 맨 위 [팀원 초대]가 먼저 보이게
        next_url = url_for("views.match", mid=m.id, _anchor="share" if m.opponent and not request.form.get("first") else None)
        share = None
        if request.accept_mimetypes.best == "application/json":
            version = card.share_version(m, team.name)
            share = {
                "url": url_for("views.match", mid=m.id, v=version),
                "img": url_for("views.match_card", mid=m.id, v=version, n=0),
                "title": "경기 참석 여부를 알려주세요",
                "btn": "참석 투표하기",
            }
    db.session.commit()
    if request.accept_mimetypes.best == "application/json":
        return jsonify(next_url=next_url, share=share), 201
    return redirect(next_url)


@bp.get("/places")
@perm_required("schedule")
def places():
    return jsonify(weather.search_places(request.args.get("q", "").strip()[:50]))


@bp.post("/places/fav")
@perm_required("schedule")
def fav_place():
    """즐겨찾기 켜기/끄기 (같은 이름이면 토글)."""
    f = request.form
    name = f.get("name", "").strip()[:100]
    if not name:
        abort(400)
    x = FavPlace.query.filter_by(team_id=g.me.team_id, name=name).first()
    if x:
        db.session.delete(x)
    else:
        db.session.add(FavPlace(team_id=g.me.team_id, name=name, address=f.get("address") or None,
                                lat=float(f["lat"]) if f.get("lat") else None,
                                lon=float(f["lon"]) if f.get("lon") else None))
    db.session.commit()
    return jsonify(fav=x is None)


@bp.post("/m/<int:mid>/delete")
@perm_required("schedule")
def delete_match(mid):
    """경기 삭제: 투표·스쿼드·기록·MOM과 이 경기에만 온 용병까지 같이 지움."""
    m = _my_match(mid)
    gids = [a.member_id for a in Attendance.query.filter_by(match_id=mid) if a.member.is_guest]
    for M in (Attendance, QuarterAssignment, Goal, MvpVote):
        M.query.filter_by(match_id=mid).delete()
    for gid in gids:  # 다른 경기 기록이 없는 용병만 삭제
        if not Attendance.query.filter_by(member_id=gid).first() and not Goal.query.filter(
                (Goal.scorer_id == gid) | (Goal.assist_id == gid)).first():
            db.session.delete(db.session.get(Member, gid))
    flash(f"{m.date_time.month}/{m.date_time.day} {m.place} 경기를 삭제했어요.")
    db.session.delete(m)
    db.session.commit()
    return redirect(url_for("views.home"))


def _reset_attendance(match, *, vote_only):
    Attendance.query.filter_by(match_id=match.id).delete()
    QuarterAssignment.query.filter_by(match_id=match.id).delete()
    match.status, match.lineup_published = "open", False
    match.lineup_draft = None
    match.quarter_totals = None
    match.schedule_revision += 1
    match.vote_reset_only = vote_only
    if vote_only:
        match.schedule_previous = None


@bp.post("/m/<int:mid>/settings")
@perm_required("schedule")
def settings(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    f = request.form
    when = m.date_time
    place_name = f["place"].strip()
    address, lat, lon = m.address, m.lat, m.lon
    if f.get("date"):
        when = datetime.fromisoformat(f"{f['date']}T{f.get('time') or m.date_time.strftime('%H:%M')}")
    elif f.get("date_time"):
        when = datetime.fromisoformat(f["date_time"])
    venue_changed = f.get("different_venue") == "1"
    history_selected = f.get("venue_history_selected") == "1"
    lookup_venue = venue_changed and not history_selected and not (f.get("lat") and f.get("lon"))
    if history_selected:
        address = f.get("address", "").strip()[:200] or None
        lat, lon = (float(f["lat"]), float(f["lon"])) if f.get("lat") and f.get("lon") else (None, None)
        venue_changed |= (place_name, address) != (m.place, m.address) or (
            lat is not None and lon is not None and m.lat is not None and m.lon is not None
            and (abs(lat - m.lat) >= 0.0001 or abs(lon - m.lon) >= 0.0001)
        )
    elif f.get("lat") and f.get("lon"):
        address, lat, lon = f.get("address") or None, float(f["lat"]), float(f["lon"])
        if m.lat is not None and m.lon is not None:
            venue_changed |= abs(lat - m.lat) >= 0.0001 or abs(lon - m.lon) >= 0.0001
        else:
            venue_changed |= (address or "").strip() != (m.address or "").strip()
    time_changed = when.replace(second=0, microsecond=0) != m.date_time.replace(second=0, microsecond=0)
    schedule_changed = time_changed or venue_changed
    if schedule_changed and m.status == "done":
        flash("종료된 경기의 일정은 기록에서 경기를 다시 연 뒤 변경할 수 있어요.")
        return redirect(url_for("views.match", mid=mid))
    if schedule_changed and (f.get("reset_votes") != "1" or f.get("schedule_revision", type=int) != m.schedule_revision):
        flash("일정을 변경하려면 참석 투표 초기화를 확인한 뒤 다시 저장해 주세요.")
        return redirect(url_for("views.match", mid=mid))
    if lookup_venue:
        address = None
        coordinates = weather.geocode(place_name)
        lat, lon = coordinates if coordinates else (None, None)
    if schedule_changed:
        m.schedule_previous = {
            "date_time": m.date_time.isoformat() if time_changed else None,
            "place": m.place if venue_changed else None,
            "address": m.address if venue_changed else None,
        }
    m.place, m.max_attend = place_name, _max_attend(f.get("max_attend"))
    m.date_time, m.address, m.lat, m.lon = when, address, lat, lon
    if "opponent" in f:
        m.opponent = _opponent_name(m.team_id, f["opponent"])
    if f.get("formation") in FORMATIONS and f["formation"] != m.formation:
        new_slots = {slot for line in FORMATIONS[f["formation"]] for slot in line}
        if not schedule_changed and any(r.position_slot not in new_slots for r in QuarterAssignment.query.filter_by(match_id=mid, pinned=True)):
            flash("새 포메이션에 없는 고정 자리가 있어요. 작전판에서 고정을 해제한 뒤 다시 수정해 주세요.")
            return redirect(url_for("views.match", mid=mid))
        m.formation = f["formation"]
        if not schedule_changed and QuarterAssignment.query.filter_by(match_id=mid).first():
            flash("포메이션이 바뀌었어요. 스쿼드를 다시 배정해 주세요.")
    if schedule_changed:
        _reset_attendance(m, vote_only=False)
        flash("일정을 변경하고 참석 투표와 스쿼드 배정을 초기화했어요.")
    db.session.commit()
    return redirect(url_for("views.match", mid=mid))


@bp.post("/m/<int:mid>/reset-attendance")
@perm_required("schedule")
def reset_attendance(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled or m.status == "done":
        flash("진행 중인 경기의 참석 투표를 초기화할 수 있어요.")
    elif request.form.get("schedule_revision", type=int) != m.schedule_revision:
        flash("투표가 이미 새로 열렸어요. 현재 응답을 확인해 주세요.")
    else:
        _reset_attendance(m, vote_only=True)
        db.session.commit()
        flash("참석 투표와 스쿼드 배정을 초기화했어요.")
    return redirect(url_for("views.match", mid=mid))


@bp.post("/m/<int:mid>/cancellation")
@perm_required("schedule")
def match_cancellation(mid):
    match = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    action = request.form.get("action")
    if action not in ("cancel", "restore"):
        abort(400)
    if match.status == "done":
        flash("종료된 경기는 기록에서 다시 연 뒤 취소할 수 있어요.")
    else:
        match.cancelled = action == "cancel"
        db.session.commit()
        flash("경기를 취소했어요." if match.cancelled else "경기 취소를 해제했어요.")
    return redirect(url_for("views.match", mid=mid))


def _check_share_signature(mid):
    from . import share_signature
    if not compare_digest(request.args.get("s", ""), share_signature(mid)):
        abort(404)


@bp.get("/m/<int:mid>/card.png")
def match_card(mid):
    """카톡 공유·링크 미리보기용 경기 카드 (로그인 불필요: 날짜·구장·인원만 표시)."""
    _check_share_signature(mid)
    m = db.get_or_404(Match, mid)
    n = Attendance.query.filter_by(match_id=mid, vote="attend").count()
    t = db.session.get(Team, m.team_id)
    notice = bool(request.args.get("notice") and m.schedule_revision and not m.cancelled)
    render = card.render if notice else card.render_clean
    kw = {"notice": True} if notice else {}
    r = make_response(render(m, t.name if t else "", n, _today(), palette=card.team_match_palette(t), crest=t, **kw))
    r.headers["Content-Type"] = "image/png"
    r.headers["Cache-Control"] = "public, max-age=300"
    return r


@bp.get("/m/<int:mid>/mvp-vote.png")
def mvp_vote_card(mid):
    """팀 테마가 있을 때 MOM 투표 링크 썸네일. 기본 테마면 기존 그림으로 보냄."""
    _check_share_signature(mid)
    m = db.get_or_404(Match, mid)
    t = db.session.get(Team, m.team_id)
    theme = card.team_share_theme(t)
    if not theme:
        return redirect(url_for("static", filename=card.mvp_vote_image(m), v="mom"))
    r = make_response(card.render_mvp_vote(m, t.name, theme, crest=t))
    r.headers["Content-Type"] = "image/png"
    r.headers["Cache-Control"] = "public, max-age=300"
    return r


# ---------- 화면 1: 경기/투표 ----------
@bp.get("/m/<int:mid>")
@login_required
def match(mid):
    m = _my_match(mid)
    if not m.cancelled and m.status == "done" and not request.args.get("vote"):
        return redirect(url_for("views.record", mid=mid))
    position_order = {position: index for index, position in enumerate(POSITIONS)}
    attendees = _attendees(m)
    keeper = starting_keeper([Player(a.member_id, a.member.position, i, leave=a.leave or 0, late=a.note == "late")
                              for i, a in enumerate(attendees)])
    att = sorted(attendees, key=lambda a: (position_order[a.member.position], a.member.nickname.casefold()))
    absent = Attendance.query.filter_by(match_id=mid, vote="absent").all()
    voted = {a.member_id for a in att} | {a.member_id for a in absent}
    pending = [x for x in Member.query.filter_by(team_id=m.team_id, is_guest=False, is_active=True) if x.id not in voted and not x.status]
    mine = db.session.get(Attendance, (mid, g.me.id))
    dday = (m.date_time.date() - _today()).days
    if m.lat is None and 0 <= dday <= 15:  # 좌표 없는 예전 경기: 주소로 한 번 찾아 저장
        ll = weather.geocode(m.address or m.place)
        if ll:
            m.lat, m.lon = ll
            db.session.commit()
    w = weather.forecast(m.lat, m.lon, m.date_time) if 0 <= dday <= 15 else None
    poll_notices, poll_history = active_poll_notices(g.me)
    lu_rows = QuarterAssignment.query.filter_by(match_id=mid).all() if not m.cancelled else []
    lu_by_q = {q: {r.position_slot: r for r in lu_rows if r.quarter == q} for q in range(1, 5)}
    lu_names = {a.member_id: a.member for a in attendees}
    lu_mine = [(q, r.position_slot) for q in range(1, 5) for r in lu_by_q[q].values() if r.member_id == g.me.id]
    return render_template("match.html", m=m, att=att, h2h=_h2h(m), live_state=_live_state(m, _match_goals(mid)),
                           lu_rows=lu_rows, lu_by_q=lu_by_q, lu_names=lu_names, lu_mine=lu_mine, GROUP=GROUP, opps=_opponents(m.team_id), absent=absent, mine=mine, pending=pending,
                           poll_notices=poll_notices, poll_history=poll_history,
                           n=len(att), MIN_N=MIN_N, positions=POSITIONS, dday=dday, w=w, werr=weather.LAST_ERR,
                           venue_history=_venue_history(m.team_id) if g.me.can("schedule") and m.team_id == g.me.team_id else (),
                           formations=FORMATIONS, ogm=m, tab=_match_tab(m) or "vote", full_keeper=bool(keeper and not keeper.leave))


@bp.post("/m/<int:mid>/vote")
@login_required
def vote(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled:
        flash("취소된 경기에는 투표할 수 없어요.")
        return redirect(url_for("views.match", mid=mid))
    if m.status == "done":
        flash("종료된 경기예요. 참석 투표가 마감됐어요.")
        return redirect(url_for("views.match", mid=mid))
    if request.form.get("schedule_revision", default=0, type=int) != m.schedule_revision:
        flash("경기 일정이 바뀌었어요. 새 일시와 장소를 확인하고 다시 투표해 주세요.")
        return redirect(url_for("views.match", mid=mid))
    v = request.form.get("vote")
    if v not in ("attend", "absent", "leave"):
        abort(400)
    mine = db.session.get(Attendance, (mid, g.me.id))
    if v == "leave":
        if not mine or mine.vote != "attend" or m.status == "done":
            abort(409)
        leave = request.form.get("leave")
        if leave not in ("", "2", "3", "4"):
            abort(400)
        mine.leave = int(leave) if leave else None
        if mine.note in ("leave2", "leave3", "leave4"):
            mine.note = None
        db.session.commit()
        return redirect(url_for("views.match", mid=mid))
    attendance = Attendance.cast(mid, g.me.id, v)
    if v == "absent" and attendance.note == "early":
        attendance.note = None
        attendance.first_come_at = None
    db.session.commit()
    return redirect(url_for("views.match", mid=mid))


def _can_mark_absent(match):
    today = _today()
    match_day = match.date_time.date()
    return not match.cancelled and (match_day == today or (match_day < today and match.status == "done"))


@bp.post("/m/<int:mid>/attendance/absent")
@perm_required("lineup")
def mark_absent(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    source = request.form.get("source")
    back = url_for("views.quarters", mid=mid, view="members") if source == "roster" else \
        url_for("views.record", mid=mid) if source == "record" else url_for("views.match", mid=mid)
    if not _can_mark_absent(m):
        flash("당일 경기나 종료된 경기에서 불참 처리할 수 있어요.")
        return redirect(back)
    if request.form.get("schedule_revision", type=int) != m.schedule_revision:
        flash("경기 일정이 바뀌었어요. 새 일정을 확인해 주세요.")
        return redirect(back)
    pid = request.form.get("member_id", type=int)
    a = db.session.get(Attendance, (mid, pid)) if pid else None
    if not a or a.member.team_id != m.team_id or a.vote != "attend":
        flash("현재 참석 명단에 있는 선수만 불참 처리할 수 있어요.")
        return redirect(back)
    if Goal.query.filter_by(match_id=mid, deleted_at=None).filter(
            (Goal.scorer_id == pid) | (Goal.assist_id == pid)).first():
        flash("이 선수의 득점 또는 도움 기록이 있어요. 경기 기록을 먼저 확인해 주세요.")
        return redirect(back)

    Attendance.cast(mid, pid, "absent")
    a.note = a.leave = a.first_come_at = a.arrived_at = None
    QuarterAssignment.query.filter_by(match_id=mid, member_id=pid).delete()
    if m.lineup_draft:
        draft = m.lineup_draft
        m.lineup_draft = {**draft,
                          "players": [player for player in draft["players"] if player != pid],
                          "slots": {slot: player for slot, player in draft["slots"].items() if player != pid}}
    if m.quarter_totals:
        m.quarter_totals = {key: value for key, value in m.quarter_totals.items() if key != str(pid)} or None
    db.session.commit()
    flash(f"{a.member.nickname} 선수를 불참 처리했어요.")
    return redirect(back if source in ("roster", "record") else url_for("views.match", mid=mid, _anchor="match-attendance"))


@bp.post("/m/<int:mid>/guest")
@login_required
def add_guest(mid):
    if not g.me.can("schedule"):  # 용병 추가는 운영자만
        abort(403)
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).first_or_404()
    from_record = request.form.get("source") == "record"
    if m.cancelled or (from_record and m.status == "done"):
        abort(409)
    name = request.form.get("nickname", "").strip()
    position = request.form.get("position")
    if not 1 <= len(name) <= 30 or position not in POSITIONS:
        abort(400)
    gm = Member(team_id=g.me.team_id, nickname=name, is_guest=True,
                position=position, invited_by_id=g.me.id)
    db.session.add(gm)
    db.session.flush()
    Attendance.cast(mid, gm.id, "attend")
    db.session.commit()
    if from_record:
        flash("용병을 등록했어요. 득점이나 도움 선수로 선택할 수 있어요.")
        return redirect(url_for("views.record", mid=mid, _anchor="rq1"))
    return redirect(url_for("views.match", mid=mid))


@bp.post("/m/<int:mid>/guest/<int:gid>")
@login_required
def edit_guest(mid, gid):
    """용병 수정/빼기. 초대한 사람 또는 운영진만."""
    _my_match(mid)
    gm = Member.query.filter_by(id=gid, team_id=g.me.team_id).first_or_404()
    if not gm.is_guest or not g.me.can("schedule"):  # 용병 수정·삭제는 운영자만
        abort(403)
    f = request.form
    if f.get("act") == "remove":
        Attendance.query.filter_by(match_id=mid, member_id=gid).delete()
        QuarterAssignment.query.filter_by(match_id=mid, member_id=gid).delete()
        gm.is_active = False  # 기록(골 등) 보존을 위해 행은 남김
        flash(f"{gm.nickname} 용병을 뺐어요. 이미 배정했다면 다시 배정해 주세요.")
    else:
        gm.nickname = (f.get("nickname") or gm.nickname).strip()[:30]
        if f.get("position") in POSITIONS:
            gm.position = f["position"]
    db.session.commit()
    return redirect(url_for("views.match", mid=mid))


# ---------- 화면 2: 쿼터 배정 ----------
@bp.get("/m/<int:mid>/quarters")
@login_required
def quarters(mid):
    m = _my_match(mid)
    att = _attendees(m)
    rows = QuarterAssignment.query.filter_by(match_id=mid).all()
    by_q = {q: {r.position_slot: r for r in rows if r.quarter == q} for q in range(1, 5)}
    played = {}
    for r in rows:
        played[r.member_id] = played.get(r.member_id, 0) + 1
    qs = {}
    for r in rows:
        qs.setdefault(r.member_id, set()).add(r.quarter)
    names = {a.member_id: a.member for a in att}
    hidden = not m.lineup_published and not g.me.can("lineup")
    fmjson = {f: [[[s, GROUP[s]] for s in line] for line in lines] for f, lines in FORMATIONS.items()}
    po = {"GK": 0, "DF": 1, "MF": 2, "FW": 3}  # 멤버 탭 표시: 팀원 → 용병, 각각 포지션 → 이름순 고정
    roster = sorted(att, key=lambda a: (a.member.is_guest, po.get(a.member.position, 9), a.member.nickname))
    players = [Player(a.member_id, a.member.position, i, leave=a.leave or 0, late=a.note == "late")
               for i, a in enumerate(att)]
    partial = partial_lineup(players)
    keeper = starting_keeper(players)
    pending_totals = session.pop("quarter_totals_" + str(mid), None)
    response = make_response(render_template(
        "quarters.html", m=m, att=att, roster=roster, partial=partial, by_q=by_q, rows=rows,
        played=played, qs=qs, names=names, n=len(att), hidden=hidden, NOTES=NOTES,
        can_mark_absent=g.me.can("lineup") and m.team_id == g.me.team_id and _can_mark_absent(m),
        formations=FORMATIONS, GROUP=GROUP, fmjson=fmjson, tab="quarters", first_come=_first_come_ranks(att),
        quarter_totals=pending_totals if pending_totals is not None else (m.quarter_totals or {}),
        full_keeper_id=keeper.id if keeper and not keeper.leave else None,
    ))
    response.cache_control.no_store = True
    return response


@bp.post("/m/<int:mid>/note/<int:member_id>")
@perm_required("lineup")
def set_note(mid, member_id):
    """선착순·지각·조퇴 상태를 경기별로 저장한다."""
    match = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    a = Attendance.query.filter_by(match_id=match.id, member_id=member_id, vote="attend").first_or_404()
    previous = a.note
    if a.note in ("leave2", "leave3", "leave4"):
        a.leave, a.note = a.leave or int(a.note[-1]), None
    f = request.form
    x = f.get("note", "")
    if "arrival" in f:
        if f["arrival"] not in ("", *NOTES):
            abort(400)
        a.note = f["arrival"] or None
    elif "leave" in f:
        if f["leave"] not in ("", "2", "3", "4"):
            abort(400)
        a.leave = int(f["leave"]) if f["leave"] else None
    elif x in NOTES:  # 일찍옴/늦음 (다시 누르면 해제)
        a.note = None if x == a.note else x
    else:  # 조퇴 쿼터 (leave2~4, 그 외는 해제)
        a.leave = int(x[5:]) if x in ("leave2", "leave3", "leave4") else None
    if a.note != previous:
        if a.note == "early":
            existing = Attendance.query.filter_by(match_id=mid, vote="attend", note="early") \
                .filter(Attendance.member_id != member_id).count()
            if existing >= 11:
                db.session.rollback()
                if request.accept_mimetypes.best == "application/json":
                    return jsonify(error="선착순 11명이 모두 찼어요."), 409
                flash("선착순 11명이 모두 찼어요.")
                return redirect(url_for("views.quarters", mid=mid))
            a.first_come_at = datetime.utcnow()
        else:
            a.first_come_at = None
    ranks = _first_come_ranks(_attendees(match))
    db.session.commit()
    if request.accept_mimetypes.best == "application/json":
        return jsonify(note=a.note, leave=a.leave, first_come=ranks)
    return redirect(url_for("views.quarters", mid=mid))


def _save_assignment(m, res, pinned=None, preview=None):
    att = _attendees(m)
    order = {a.member_id: i for i, a in enumerate(att)}
    foot = {a.member_id: a.member.foot for a in att}
    QuarterAssignment.query.filter_by(match_id=m.id).delete()
    for q, slots in res.items():
        fixed = (pinned or {}).get(q, {})
        if q == 1 and preview:
            free = target(m.formation)
            for slot in preview.values():
                free[GROUP[slot]] -= 1
            groups = {}
            remaining = [pid for pid in slots if pid not in preview]
            for pid in remaining:
                group = slots[pid]
                if free[group] > 0:
                    groups[pid] = group
                    free[group] -= 1
            spare = (group for group, count in free.items() for _ in range(count))
            groups.update(zip((pid for pid in remaining if pid not in groups), spare))
            positions = place(groups, m.formation, order, foot, pinned=preview)
        else:
            positions = place(slots, m.formation, order, foot, pinned=fixed)
        for pid, slot in positions.items():
            db.session.add(QuarterAssignment(match_id=m.id, quarter=q, member_id=pid,
                                             position_slot=slot, pinned=pid in fixed))


@bp.post("/m/<int:mid>/assign")
@perm_required("lineup")
def do_assign(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled:
        abort(409)
    if request.form.get("formation") in FORMATIONS:
        m.formation = request.form["formation"]
    att = _attendees(m)
    q1 = None if request.form.get("q1_mode") == "auto" else ([int(x) for x in request.form.getlist("q1")] or None)
    recent = db.select(Match.id).where(Match.team_id == m.team_id, Match.status == "done",
                                       Match.cancelled.is_(False), Match.date_time < m.date_time) \
        .order_by(Match.date_time.desc(), Match.id.desc()).limit(10)
    attended = dict(db.session.query(Attendance.member_id, func.count()).filter(
        Attendance.match_id.in_(recent), Attendance.vote == "attend").group_by(Attendance.member_id))
    totals = {}
    for a in att:
        value = request.form.get(f"quarter_total_{a.member_id}", "")
        if value:
            if value not in ("2", "3"):
                abort(400)
            totals[a.member_id] = int(value)
    players = [Player(a.member_id, a.member.position, i, a.member.prefs,
                      a.leave or 0, attended.get(a.member_id, 0), a.member.nickname,
                      late=a.note == "late") for i, a in enumerate(att)]
    fslots = {s for line in FORMATIONS[m.formation] for s in line}
    pinned = {}
    for row in QuarterAssignment.query.filter_by(match_id=mid, pinned=True):
        if row.position_slot not in fslots:
            flash("새 포메이션에 없는 고정 자리가 있어요. 고정을 해제한 뒤 다시 배정해 주세요.")
            return redirect(url_for("views.quarters", mid=mid))
        pinned.setdefault(row.quarter, {})[row.member_id] = row.position_slot
    groups = {q: {pid: GROUP[slot] for pid, slot in slots.items()} for q, slots in pinned.items()}
    try:
        res = assign(players, q1, target(m.formation), pinned=groups, totals=totals)
    except AssignError as e:
        session["quarter_totals_" + str(mid)] = {str(pid): count for pid, count in totals.items()}
        flash(str(e))
        return redirect(url_for("views.quarters", mid=mid))
    # 미리보기 축구장에서 끌어 놓은 1쿼터 자리 그대로 저장 ("pid:SLOT,...")
    mp = {}
    for part in request.form.get("q1_slots", "").split(","):
        p, _, s = part.partition(":")
        if p.isdigit() and s:
            mp[int(p)] = s
    preview = None
    keeper = starting_keeper(players)
    if (q1 and not pinned.get(1) and mp and mp.keys() <= res[1].keys()
            and (not keeper or all((pid == keeper.id) == (slot == "GK") for pid, slot in mp.items()))
            and len(set(mp.values())) == len(mp) and set(mp.values()) <= fslots):
        preview = mp
    _save_assignment(m, res, pinned, preview)
    m.lineup_cleared = False
    m.lineup_draft = None
    m.quarter_totals = {str(pid): count for pid, count in totals.items()} or None
    if m.status != "done":
        m.status = "assigned"
    m.lineup_published = False
    db.session.commit()
    return redirect(url_for("views.quarters", mid=mid))


@bp.post("/m/<int:mid>/lineup-draft")
@perm_required("lineup")
def save_lineup_draft(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled or m.status == "done" or QuarterAssignment.query.filter_by(match_id=mid).first():
        abort(409)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("revision") != m.schedule_revision:
        abort(409)
    formation, players, slots = data.get("formation"), data.get("players"), data.get("slots")
    if (not isinstance(formation, str) or formation not in FORMATIONS
            or not isinstance(players, list) or not isinstance(slots, dict)
            or not all(type(pid) is int for pid in players)
            or not all(isinstance(slot, str) and type(pid) is int for slot, pid in slots.items())):
        abort(400)
    eligible = {row.member_id for row in Attendance.query.filter_by(match_id=mid, vote="attend")}
    positions = {slot for line in FORMATIONS[formation] for slot in line}
    if (len(players) > 11 or set(players) - eligible or slots.keys() - positions
            or set(slots.values()) - set(players) or len(set(slots.values())) != len(slots)):
        abort(400)
    m.lineup_draft = {"formation": formation, "players": players, "slots": slots,
                      "manual": data.get("manual", True) is True}
    db.session.commit()
    return "", 204


@bp.post("/m/<int:mid>/swap")
@perm_required("lineup")
def swap(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled:
        abort(409)
    q = request.form.get("quarter", type=int)
    pid = request.form.get("in_id", type=int)
    slot = request.form.get("slot", "")
    if q not in range(1, 5) or not pid or (slot and not any(slot in line for line in FORMATIONS[m.formation])):
        abort(400)
    rows = QuarterAssignment.query.filter_by(match_id=mid, quarter=q)
    source = rows.filter_by(member_id=pid).first()
    dest = rows.filter_by(position_slot=slot).first() if slot else None
    back = url_for("views.quarters", mid=mid, _anchor=f"q{q}")
    if (source and source.pinned) or (dest and dest.pinned):
        flash("고정된 자리는 고정을 해제한 뒤 옮길 수 있어요.")
        return redirect(back)
    if not source:
        a = db.session.get(Attendance, (mid, pid))
        if not a or a.vote != "attend" or (a.leave and q >= a.leave):
            flash("이 쿼터에 출전할 수 없는 선수예요.")
            return redirect(back)
    if not slot:
        if source:
            db.session.delete(source)
    elif source and dest:
        source.position_slot, dest.position_slot = dest.position_slot, source.position_slot
    elif source:
        source.position_slot = slot
    elif dest:
        dest.member_id = pid
    else:
        db.session.add(QuarterAssignment(match_id=mid, quarter=q, member_id=pid, position_slot=slot))
    db.session.commit()
    return redirect(back)


@bp.post("/m/<int:mid>/quarters/<int:q>/<slot>/pin")
@perm_required("lineup")
def pin_quarter(mid, q, slot):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled:
        abort(409)
    row = QuarterAssignment.query.filter_by(match_id=mid, quarter=q, position_slot=slot).first_or_404()
    row.pinned = request.form.get("pinned") == "1"
    db.session.commit()
    if request.accept_mimetypes.best == "application/json":
        return jsonify(pinned=row.pinned)
    return redirect(url_for("views.quarters", mid=mid, pins=q, _anchor=f"q{q}"))


@bp.post("/m/<int:mid>/quarters/clear")
@perm_required("lineup")
def clear_quarters(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled:
        abort(409)
    QuarterAssignment.query.filter_by(match_id=mid).delete()
    m.lineup_published = False
    m.lineup_cleared = True
    m.lineup_draft = None
    m.quarter_totals = None
    if m.status == "assigned":
        m.status = "open"
    db.session.commit()
    flash("스쿼드 배정을 초기화했어요.")
    return redirect(url_for("views.quarters", mid=mid))


@bp.post("/m/<int:mid>/publish")
@perm_required("lineup")
def publish(mid):
    m = _my_match(mid)
    m.lineup_published = not m.lineup_published
    db.session.commit()
    if request.form.get("next") == "match":
        return redirect(url_for("views.match", mid=mid, _anchor="lineup"))
    return redirect(url_for("views.quarters", mid=mid))


# ---------- 화면 3: 기록 + MOM ----------
def _mvp_ballots(mid):
    attending = db.session.query(Attendance.member_id).filter_by(match_id=mid, vote="attend")
    return MvpVote.query.filter(MvpVote.match_id == mid, MvpVote.voter_id.in_(attending),
                                MvpVote.candidate_id.in_(attending))


def _mvp_tally(mid):
    return dict(_mvp_ballots(mid).with_entities(MvpVote.candidate_id, func.count())
                .group_by(MvpVote.candidate_id).all())


def _mvp_winners(mid):
    """[(member_id, 표수)] 최다 득표자 (동점이면 공동 MOM)."""
    t = _mvp_tally(mid).items()
    top = max((c for _, c in t), default=0)
    return [(pid, c) for pid, c in t if c == top and top]


def _mvp_podium(tally):
    if not tally:
        return {}
    members = Member.query.filter(Member.id.in_(tally)).all()
    top = sorted(members, key=lambda member: (-tally[member.id], member.nickname, member.id))[:3]
    return {rank: ([member.nickname], tally[member.id]) for rank, member in enumerate(top, 1)}


def _season(team_id):
    finished = (Match.team_id == team_id, Match.status == "done")
    goals = dict(db.session.query(Goal.scorer_id, func.count()).join(Match).filter(Goal.kind == "goal", Goal.deleted_at.is_(None), *finished)
                 .group_by(Goal.scorer_id).all())
    assists = dict(db.session.query(Goal.assist_id, func.count()).join(Match).filter(Goal.kind == "goal", Goal.deleted_at.is_(None), *finished)
                   .group_by(Goal.assist_id).all())
    apps = dict(db.session.query(Attendance.member_id, func.count())
                .join(Match).filter(Attendance.vote == "attend", *finished)
                .group_by(Attendance.member_id).all())
    mvps = {}
    for m in Match.query.filter(*finished):
        if m.mvp_open():  # 마감된 투표만 시즌 MOM에 반영
            continue
        for pid, _ in _mvp_winners(m.id):  # 공동 MOM은 각각 1회
            mvps[pid] = mvps.get(pid, 0) + 1
    rows = [dict(m=mb, apps=apps.get(mb.id, 0), g=goals.get(mb.id, 0), a=assists.get(mb.id, 0),
                 mvp=mvps.get(mb.id, 0)) for mb in Member.query.filter_by(team_id=team_id, is_guest=False, is_active=True)]
    return sorted(rows, key=lambda r: (-r["g"], -r["a"], -r["mvp"], -r["apps"]))


def _result(ours, theirs, match=None):
    if match is not None and match.is_scrim:
        return "자체경기"
    return "승리" if ours > theirs else "무승부" if ours == theirs else "패배"


def _record_scores(match_ids):
    scores = {}
    if match_ids:
        counts = db.session.query(Goal.match_id, Goal.kind, func.count()).filter(
            Goal.match_id.in_(match_ids), Goal.deleted_at.is_(None)
        ).group_by(Goal.match_id, Goal.kind)
        for mid, kind, count in counts:
            score = scores.setdefault(mid, [0, 0])
            score[0 if kind == "goal" else 1] += count
    return scores


def _opponent_records(team_id):
    profiles = _opponent_profiles(team_id)
    matches = Match.query.filter(
        Match.team_id == team_id, Match.status == "done", Match.cancelled.is_(False),
        Match.opponent.isnot(None)
    ).order_by(Match.date_time.desc(), Match.id.desc()).all()
    grouped = {}
    for match in matches:
        key = _opponent_key(match.opponent)
        if key and not match.is_scrim:
            profile = profiles.get(key)
            name = profile.name if profile else match.opponent.strip()
            _, rows = grouped.setdefault(_opponent_key(name), (dict(name=name, notes=profile.notes if profile else ""), []))
            rows.append(match)
    scores = _record_scores([match.id for match in matches])
    return {key: dict(team, **_standings(rows, scores)) for key, (team, rows) in grouped.items()}


def _standings(matches, scores):
    totals = dict(wins=0, draws=0, losses=0, ours=0, theirs=0, rows=[])
    for match in matches:
        ours, theirs = scores.get(match.id, (0, 0))
        totals["rows"].append(dict(match=match, ours=ours, theirs=theirs, result=_result(ours, theirs, match)))
        if match.is_scrim:  # 자체경기는 승무패·득실에서 뺌
            continue
        totals["ours"] += ours
        totals["theirs"] += theirs
        totals["wins" if ours > theirs else "draws" if ours == theirs else "losses"] += 1
    return totals


def _venue_key(match):
    return _opponent_key(match.place), _opponent_key(match.address)


def _venue_matches(team_id):
    return Match.query.filter_by(team_id=team_id, status="done", cancelled=False).order_by(
        Match.date_time.desc(), Match.id.desc()
    ).all()


@bp.get("/records/venues")
@login_required
def venue_records():
    matches = _venue_matches(g.me.team_id)
    scores = _record_scores([match.id for match in matches])
    groups = {}
    for match in matches:
        if match.place.strip():
            groups.setdefault(_venue_key(match), []).append(match)
    query = request.args.get("q", "").strip()[:200]
    key = _opponent_key(query)
    venues = [dict(venue=rows[0], **_standings(rows, scores))
              for pair, rows in groups.items() if key in pair[0] or key in pair[1]]
    return render_template("venue_records.html", venues=venues, query=query, tab="record")


@bp.get("/records/venues/<int:mid>")
@login_required
def venue_detail(mid):
    venue = Match.query.filter_by(id=mid, team_id=g.me.team_id).first_or_404()
    key = _venue_key(venue)
    matches = [match for match in _venue_matches(venue.team_id) if _venue_key(match) == key]
    scores = _record_scores([match.id for match in matches])
    located = next((match for match in [venue, *matches] if match.lat is not None and match.lon is not None), None)
    return render_template("venue_records.html", venue=venue, totals=_standings(matches, scores),
                           located=located, tab="record")

def _venue_location_signer():
    return URLSafeTimedSerializer(app.secret_key, salt="venue-location")


@bp.post("/records/venues/<int:mid>/location")
@perm_required("schedule")
def venue_location(mid):
    venue = Match.query.filter_by(id=mid, team_id=g.me.team_id).first_or_404()
    address = request.form.get("address", "").strip()
    if not address or len(address) > 200:
        return jsonify(error="주소를 확인해 주세요."), 400
    if address == venue.address and venue.lat is not None and venue.lon is not None:
        position = venue.lat, venue.lon
    else:
        position = weather.geocode(address)
    if not position:
        return jsonify(error="지도에서 이 주소를 찾지 못했어요. 도로명이나 지번 주소를 확인해 주세요."), 422
    lat, lon = position
    token = _venue_location_signer().dumps([venue.team_id, mid, list(_venue_key(venue)), address, lat, lon])
    return jsonify(token=token, map_url=f"https://map.kakao.com/link/map/{quote(venue.place, safe='')},{lat},{lon}")


@bp.post("/records/venues/<int:mid>/edit")
@perm_required("schedule")
def edit_venue(mid):
    team_id = g.me.team_id
    Team.query.filter_by(id=team_id).with_for_update().one()
    venue = Match.query.filter_by(id=mid, team_id=team_id).first_or_404()
    destination = url_for("views.venue_detail", mid=mid)
    name = request.form.get("name", "").strip()
    address = request.form.get("address", "").strip()
    if not name or len(name) > 100 or not address or len(address) > 200:
        flash("경기장 이름과 주소를 확인해 주세요.")
        return redirect(destination)
    try:
        verified_team, verified_mid, old_key, verified_address, lat, lon = _venue_location_signer().loads(
            request.form.get("location_token", ""), max_age=1800
        )
    except BadData:
        flash("지도에서 위치를 확인한 뒤 다시 저장해 주세요.")
        return redirect(destination)
    current_key = _venue_key(venue)
    if (verified_team, verified_mid, tuple(old_key), verified_address) != (team_id, mid, current_key, address):
        flash("경기장 또는 주소가 바뀌었어요. 지도에서 위치를 다시 확인해 주세요.")
        return redirect(destination)
    new_key = _opponent_key(name), _opponent_key(address)
    matches = Match.query.filter_by(team_id=team_id).order_by(Match.id).with_for_update().all()
    if new_key != current_key and any(_venue_key(match) == new_key for match in matches):
        flash("이 이름과 주소로 등록된 경기장이 이미 있어요.")
        return redirect(destination)
    for match in matches:
        if _venue_key(match) == current_key:
            match.place, match.address, match.lat, match.lon = name, address, lat, lon
    db.session.commit()
    flash("경기장 정보를 저장했어요.")
    return redirect(destination)


@bp.get("/records/opponents")
@login_required
def opponent_records():
    teams = _opponent_records(g.me.team_id)
    query = request.args.get("q", "").strip()[:40]
    if query:
        profiles = _opponent_profiles(g.me.team_id)
        key = _opponent_key(query)
        matches = {profile.name for alias, profile in profiles.items() if key in alias}
        teams = {team_key: team for team_key, team in teams.items() if key in team_key or team["name"] in matches}
    return render_template("opponent_records.html", opponents=teams.values(), query=query, tab="record")


@bp.route("/records/opponents/detail", methods=["GET", "POST"])
@login_required
def opponent_detail():
    team_id = g.me.team_id
    can_edit = g.me.can("schedule")
    if request.method == "POST":
        if not can_edit:
            abort(403)
        Team.query.filter_by(id=team_id).with_for_update().one()
    requested = _opponent_key(request.args.get("name"))
    profiles = _opponent_profiles(team_id)
    profile = profiles.get(requested)
    key = _opponent_key(profile.name) if profile else requested
    teams = _opponent_records(team_id)
    opponent = teams.get(key)
    if opponent is None:
        if request.method == "POST":
            abort(404)
        upcoming = next((match for match in Match.query.filter(Match.team_id == team_id,
                         Match.cancelled.is_(False), Match.opponent.isnot(None))
                         if _opponent_key(match.opponent) == requested), None)
        if not upcoming and profile is None:
            abort(404)
        opponent = dict(name=profile.name if profile else upcoming.opponent.strip(),
                        notes=profile.notes if profile else "", **_standings([], {}))
        can_edit = False
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        notes = request.form.get("notes", "").strip()
        new_key = _opponent_key(name)
        conflicting_profile = profiles.get(new_key)
        if not name or len(name) > 40 or len(notes) > 1000:
            flash("팀 이름은 1~40자, 메모는 1,000자 이내로 입력해 주세요.")
        elif (conflicting_profile and conflicting_profile is not profile) or (new_key in teams and new_key != key):
            flash("이미 등록된 상대팀 이름이에요.")
        else:
            if profile is None:
                profile = OpponentProfile(team_id=team_id, name=opponent["name"], aliases=[])
                db.session.add(profile)
            old_keys = {_opponent_key(alias) for alias in [profile.name, *profile.aliases]}
            profile.aliases = list(dict.fromkeys([*profile.aliases, profile.name])) if profile.name != name else profile.aliases
            profile.name, profile.notes = name, notes
            matches = Match.query.filter(Match.team_id == team_id, Match.opponent.isnot(None))
            for match in matches:
                if _opponent_key(match.opponent) in old_keys:
                    match.opponent = name
            db.session.commit()
            flash("상대팀 정보를 저장했어요.")
            return redirect(url_for("views.opponent_detail", name=name))
    return render_template("opponent_records.html", opponent=opponent, can_edit=can_edit, tab="record")


@bp.get("/records")
@login_required
def records():
    team_id = g.me.team_id
    if request.args.get("view") == "players":
        return render_template("records.html", season=_season(team_id), player_records=True, tab="record")

    order = request.args.get("order")
    if order in ("newest", "oldest"):
        session["record_order"] = order
    else:
        order = session.get("record_order", "newest")
    ordering = (Match.date_time.asc(), Match.id.asc()) if order == "oldest" else (Match.date_time.desc(), Match.id.desc())
    now = match_now()
    end_of_today = datetime.combine(now.date(), datetime.max.time())
    matches = Match.query.filter(Match.team_id == team_id, Match.cancelled.is_(False),
                                (Match.status == "done") | (Match.date_time <= end_of_today)) \
        .order_by(*ordering).all()
    scorers = {}
    match_ids = [m.id for m in matches if m.status == "done"]
    scores = _record_scores(match_ids)
    if match_ids:
        scoring = db.session.query(Goal.match_id, Member.nickname, func.count()) \
            .join(Member, Goal.scorer_id == Member.id).filter(Goal.match_id.in_(match_ids), Goal.kind == "goal", Goal.deleted_at.is_(None)) \
            .group_by(Goal.match_id, Member.id, Member.nickname).order_by(func.count().desc(), Member.nickname)
        for mid, name, count in scoring:
            scorers.setdefault(mid, []).append((name, count))
        for mid, count in db.session.query(Goal.match_id, func.count()).filter(
                Goal.match_id.in_(match_ids), Goal.kind == "goal", Goal.scorer_guest.is_(True),
                Goal.deleted_at.is_(None)).group_by(Goal.match_id):
            names = scorers.setdefault(mid, [])
            names.append(("용병", count))
            names.sort(key=lambda item: (-item[1], item[0]))
    moms = {}
    for m in matches:
        if m.status == "done" and m.mvp_state != "ready" and not m.mvp_open(now):
            winners = _mvp_winners(m.id)
            if winners:
                moms[m.id] = winners
    names = dict(db.session.query(Member.id, Member.nickname).filter(
        Member.id.in_({pid for ws in moms.values() for pid, _ in ws}))) if moms else {}
    rows, today_rows = [], []
    for m in matches:
        ours, theirs = scores.get(m.id, (0, 0))
        today_pending = m.status != "done" and m.date_time.date() == now.date()
        (today_rows if today_pending else rows).append(dict(
            match=m, ours=ours, theirs=theirs, scorers=scorers.get(m.id, []),
            moms=[names[pid] for pid, _ in moms.get(m.id, []) if pid in names],
            result=_result(ours, theirs, m) if m.status == "done" else None,
            pending_label="경기 전" if m.date_time > now else "결과 미확정"))
    return render_template("records.html", rows=rows, today_rows=today_rows, order=order, tab="record")


def _live_quarter(m):
    """경기 중이면 지금 쿼터(시작 시각 기준 대략), 아니면 None."""
    now = match_now()
    if m.status == "done" or m.cancelled or m.date_time.date() != now.date() or m.date_time > now:
        return None
    per = (m.quarter_minutes or 25) + 5  # 쿼터 + 쉬는 시간 대략
    return min(4, int((now - m.date_time).total_seconds() // 60 // per) + 1)


def _match_goals(mid):
    return Goal.query.filter_by(match_id=mid, deleted_at=None).order_by(Goal.quarter, Goal.minute, Goal.id).all()


LIVE_POLL_SECONDS = 10


def _live_state(m, goals):
    """팀원 화면이 새로고침 없이 점수를 맞추는 데 쓰는 상태. v가 같으면 바뀐 게 없음."""
    quarter = _live_quarter(m)
    ours = sum(goal.kind == "goal" for goal in goals)
    now = match_now()
    if quarter:
        wait = LIVE_POLL_SECONDS
    elif m.status != "done" and not m.cancelled and m.date_time > now:  # 시작 전에는 뜸하게, 시작 시각에 맞춰
        wait = min(max(int((m.date_time - now).total_seconds()) + 1, LIVE_POLL_SECONDS), 600)
    else:
        wait = 0
    key = (quarter, m.status, m.cancelled, m.date_time,
           [(e.id, e.kind, e.quarter, e.scorer_id, e.scorer_guest, e.assist_id, e.assist_guest) for e in goals])
    return {"v": sha256(repr(key).encode()).hexdigest()[:16], "quarter": quarter, "wait": wait,
            "score": [ours, len(goals) - ours], "ids": [goal.id for goal in goals]}


def _goal_notice(goal):
    if goal.kind == "goal":
        scorer = goal.scorer.nickname if goal.scorer else "용병" if goal.scorer_guest else None
        assist = goal.assist.nickname if goal.assist else "용병" if goal.assist_guest else None
        return {"id": goal.id, "icon": "⚽", "title": f"{scorer} 골!" if scorer else "골!",
                "sub": f"도움 {assist}" if assist else ""}
    return {"id": goal.id, "icon": "🥅", "title": "자책골" if goal.kind == "own_goal" else "실점", "sub": ""}


@bp.get("/m/<int:mid>/live")
@login_required
def match_live(mid):
    """팀원 화면 점수 자동 갱신. 바뀐 게 없으면 짧게 답함."""
    m = _my_match(mid)
    goals = _match_goals(mid)
    state = _live_state(m, goals)
    if request.args.get("v") == state["v"]:
        state = {"v": state["v"], "wait": state["wait"]}
    else:
        state["goals"] = [_goal_notice(goal) for goal in goals]
        state["summary"] = render_template("_goal_summary.html", goals=goals)
        state["timeline"] = render_template("_timeline.html", m=m, goals=goals, live_quarter=state["quarter"],
                                            add_quarter=_add_quarter(state["quarter"], goals))
    response = jsonify(state)
    response.headers["Cache-Control"] = "no-store"
    return response


def _add_quarter(live_quarter, goals):
    return live_quarter or max([g.quarter for g in goals if g.quarter in (1, 2, 3, 4)] or [1])


@bp.get("/m/<int:mid>/record")
@login_required
def record(mid):
    m = _my_match(mid)
    att = _attendees(m)
    goals = _match_goals(mid)
    undo_goal = (Goal.query.filter_by(match_id=mid).filter(Goal.deleted_at.isnot(None))
                 .order_by(Goal.deleted_at.desc(), Goal.id.desc()).first()
                 if g.me.can("lineup") and m.team_id == g.me.team_id else None)
    lineup = {q: [r.member_id for r in QuarterAssignment.query.filter_by(match_id=mid, quarter=q)]
              for q in range(1, 5)}
    live_quarter = _live_quarter(m)
    added_goal = next((goal for goal in goals if goal.id == request.args.get("added", type=int)), None) \
        if g.me.can("lineup") else None
    scored_goals = [goal for goal in goals if goal.kind == "goal"]
    ours = len(scored_goals)
    scorer_counts = Counter(goal.scorer_id for goal in scored_goals)
    assist_counts = Counter(goal.assist_id for goal in scored_goals)
    tally = _mvp_tally(mid)
    attending_ids = {a.member_id for a in att}
    mvp_voting_complete = False
    if (not m.cancelled and m.status == "done" and m.date_time.date() == _today()
            and g.me.team_id == m.team_id and g.me.can("lineup") and len(attending_ids) > 1):
        eligible = {a.member_id for a in att if not a.member.is_guest and a.member.is_active}
        mvp_voting_complete = bool(eligible) and _mvp_ballots(mid).filter(
            MvpVote.voter_id.in_(eligible)).count() == len(eligible)
    my_vote = db.session.get(MvpVote, (mid, g.me.id))
    if my_vote and not {g.me.id, my_vote.candidate_id} <= attending_ids:
        my_vote = None
    can_manage_participants = (g.me.can("lineup") and m.team_id == g.me.team_id and not m.cancelled
                               and m.status != "done" and m.date_time.date() < _today())
    participants = Member.query.filter_by(team_id=m.team_id, is_guest=False, is_active=True) \
        .order_by(Member.nickname).all() if can_manage_participants else []
    winners = [(db.session.get(Member, p), c) for p, c in _mvp_winners(mid)]
    mvp_preview = m if not m.cancelled and m.status == "done" and not m.mvp_open() else None
    mvp_version = None
    mvp_roster_height = 0
    mvp_recap_height = 0
    if not m.cancelled and m.status == "done":  # 결과·명단 공유는 MOM 투표와 상관없이
        details = _mvp_results(goals, att)
        roster = _mvp_roster(att)
        mvp_roster_height = card.mvp_roster_height(roster)
        team = db.session.get(Team, m.team_id)
        mvp_recap_height = card.result_recap_height(details[0])
        mvp_version = sha256(repr((card.MVP_CARD_VERSION, team.name if team else "", m.date_time, m.opponent, ours, len(goals),
                                  card.mvp_card_variant(m), _mvp_podium(tally), details, roster)).encode()).hexdigest()[:16]
    return render_template("record.html", m=m, att=att, goals=goals, undo_goal=undo_goal, lineup=lineup, ours=ours,
                           live_quarter=live_quarter, added_goal=added_goal,
                           add_quarter=_add_quarter(live_quarter, goals), live_state=_live_state(m, goals),
                           theirs=len(goals) - ours, total=sum(tally.values()),
                           scorer_counts=scorer_counts, assist_counts=assist_counts,
                           my_vote=my_vote, result=_result(ours, len(goals) - ours, m) if m.status == "done" else None,
                           tab=_match_tab(m) or "match", mvp_open=m.mvp_open(), historical_roster=participants, positions=POSITIONS,
                           can_vote=g.me.id in attending_ids, mvp_voting_complete=mvp_voting_complete,
                           winners=winners, mvp_preview=mvp_preview, mvp_version=mvp_version,
                           mvp_roster_height=mvp_roster_height,
                           mvp_recap_height=mvp_recap_height, mvp_standalone_height=card.MVP_STANDALONE_HEIGHT,
                           venue_history=_venue_history(m.team_id) if m.status == "done" and m.team_id == g.me.team_id
                           and g.me.can("schedule") else (),
                           opps=_opponents(m.team_id) if m.status == "done" and m.team_id == g.me.team_id
                           and g.me.can("schedule") else (),
                           kakao_js_key=app.config.get("KAKAO_JS_KEY"))


@bp.post("/m/<int:mid>/record/opponent")
@perm_required("schedule")
def record_opponent(mid):
    match = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if match.cancelled or match.status != "done":
        abort(409)
    form = request.form
    back = url_for("views.record", mid=mid)
    if "date" in form:
        try:
            when = datetime.combine(date.fromisoformat(form["date"]), datetime.strptime(form["time"], "%H:%M").time())
        except (KeyError, ValueError):
            flash("경기 날짜와 시작 시간을 확인해 주세요.")
            return redirect(back)
        place_name = form.get("place", "").strip()
        address = form.get("address", "").strip() or None
        if when.date() > _today() or not place_name or len(place_name) > 100 or len(address or "") > 200:
            flash("경기 날짜, 경기장, 주소를 확인해 주세요.")
            return redirect(back)
        was_open = match.mvp_open()
        if when.date() != match.date_time.date():
            match.date_time = when
            if not was_open and match.mvp_open():
                match.mvp_state = "closed"
        elif when.time() != match.date_time.time().replace(second=0, microsecond=0):
            match.date_time = when
        if (place_name, address) != (match.place, match.address):
            match.place, match.address = place_name, address
            venue = Match.query.filter_by(team_id=match.team_id, place=place_name, address=address, cancelled=False).filter(
                Match.id != mid, Match.lat.isnot(None), Match.lon.isnot(None)
            ).order_by(Match.date_time.desc(), Match.id.desc()).first()
            match.lat, match.lon = (venue.lat, venue.lon) if venue else (None, None)
    match.opponent = _opponent_name(match.team_id, form["opponent"])
    db.session.commit()
    flash("경기 정보를 저장했어요.")
    return redirect(back)


@bp.post("/m/<int:mid>/historical-attendance")
@perm_required("lineup")
def historical_attendance(mid):
    match = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if match.cancelled or match.status == "done" or match.date_time.date() >= _today():
        abort(409)
    eligible = {m.id for m in Member.query.filter_by(team_id=match.team_id, is_guest=False, is_active=True)}
    raw = request.form.getlist("participant")
    selected = {int(pid) for pid in raw if pid.isdecimal()}
    if len(selected) != len(raw) or not selected <= eligible:
        abort(400)
    for entry in Attendance.query.filter_by(match_id=mid).all():
        if entry.member_id in eligible and entry.member_id not in selected and entry.vote == "attend":
            db.session.delete(entry)
    for pid in selected:
        entry = db.session.get(Attendance, (mid, pid))
        if entry is None or entry.vote != "attend":
            Attendance.cast(mid, pid, "attend")
    db.session.commit()
    flash("참가 선수를 저장했어요.")
    return redirect(url_for("views.record", mid=mid, _anchor="rq1"))


@bp.post("/m/<int:mid>/goal")
@perm_required("lineup")
def add_goal(mid):
    if _my_match(mid).cancelled:
        abort(409)
    f = request.form
    kind = f.get("kind", "goal")
    quarter = f.get("quarter", type=int)
    minute = f.get("minute", type=int)
    if kind not in ("goal", "own_goal", "conceded") or quarter not in (1, 2, 3, 4) \
            or (f.get("minute") and (minute is None or not 0 <= minute <= 60)):
        abort(400)
    gl = Goal(match_id=mid, quarter=quarter, kind=kind, minute=minute)
    if kind in ("goal", "own_goal"):
        scorer = f.get("scorer_id")
        gl.scorer_guest = scorer == "guest"
        gl.scorer_id = f.get("scorer_id", type=int)
    if kind == "goal" and f.get("assist_id"):
        gl.assist_guest = f["assist_id"] == "guest"
        gl.assist_id = f.get("assist_id", type=int)
    db.session.add(gl)
    db.session.commit()
    return redirect(url_for("views.record", mid=mid, added=gl.id) + f"#rq{gl.quarter}")


@bp.post("/m/<int:mid>/goal/<int:gid>/delete")
@perm_required("lineup")
def del_goal(mid, gid):
    match = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if match.cancelled:
        abort(409)
    gl = Goal.query.filter_by(id=gid, match_id=mid).first_or_404()
    if gl.deleted_at is None:
        gl.deleted_at = match_now()
    db.session.commit()
    return redirect(url_for("views.record", mid=mid, _anchor=f"rq{gl.quarter}"))


@bp.post("/m/<int:mid>/goal/<int:gid>/restore")
@perm_required("lineup")
def restore_goal(mid, gid):
    match = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if match.cancelled:
        abort(409)
    gl = Goal.query.filter_by(id=gid, match_id=mid).first_or_404()
    gl.deleted_at = None
    db.session.commit()
    return redirect(url_for("views.record", mid=mid, _anchor=f"rq{gl.quarter}"))


@bp.post("/m/<int:mid>/finish")
@perm_required("lineup")
def finish(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    if m.cancelled:
        abort(409)
    was_done = m.status == "done"
    m.status = "done"
    if not was_done and m.mvp_state is None:
        m.mvp_state = "ready"  # 결과부터 공유하고, MOM 투표는 운영자가 따로 연다
    db.session.commit()
    mvp_open = m.mvp_open()
    next_url = url_for("views.record", mid=mid, _anchor="share" if mvp_open else "result-share" if m.mvp_state == "ready" else "mvp")
    if request.accept_mimetypes.best == "application/json":
        return jsonify(next_url=next_url, share_vote=not was_done and mvp_open)
    return redirect(next_url)


@bp.post("/m/<int:mid>/reopen")
@perm_required("lineup")
def reopen_match(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).first_or_404()
    if m.status == "done":
        has_lineup = QuarterAssignment.query.filter_by(match_id=mid).first() is not None
        m.status = "assigned" if has_lineup else "open"
        m.wrapped = False
        db.session.commit()
        flash("경기를 다시 열었어요. 기록 수정 후 경기 종료를 다시 확정할 수 있어요.")
    return redirect(url_for("views.record", mid=mid))


@bp.post("/m/<int:mid>/wrap")
@perm_required("lineup")
def wrap_match(mid):
    """운영자: 결과 공유·MOM까지 끝낸 경기를 마무리하고 기록 탭으로 보낸다."""
    m = _my_match(mid)
    if m.status == "done":
        if m.mvp_open():
            m.mvp_state = "closed"
        m.wrapped = True
        db.session.commit()
        flash("경기를 마무리했어요. 이 경기는 기록 탭에서 볼 수 있어요.", "ok")
        return redirect(url_for("views.records"))
    return redirect(url_for("views.record", mid=mid))


@bp.post("/m/<int:mid>/mvp/<act>")
@perm_required("lineup")
def mvp_ctl(mid, act):
    """운영자: MOM 투표 열기(start) / 마감(close) / 재개(open)."""
    m = _my_match(mid)
    if act == "start" and m.status == "done" and m.mvp_state == "ready":
        # 경기 당일이면 원래대로 밤 12시 자동 마감, 다음 날 이후 열면 운영자가 마감할 때까지
        m.mvp_state = None if match_now() <= m.mvp_deadline() else "open"
        db.session.commit()
        return redirect(url_for("views.record", mid=mid) + "#share")
    if act in ("close", "open") and m.status == "done":
        m.mvp_state = "closed" if act == "close" else "open"
        db.session.commit()
    return redirect(url_for("views.record", mid=mid) + "#mvp")


def _mvp_roster(attendees):
    groups = {position: [] for position in reversed(POSITIONS)}
    for attendance in attendees:
        member = attendance.member
        groups[member.position].append(member.nickname + (" (용병)" if member.is_guest else ""))
    return [(position, sorted(names)) for position, names in groups.items() if names]


def _mvp_results(goals, attendees):
    quarters = [[] for _ in range(4)]
    for goal in sorted(goals, key=lambda event: (event.minute or 0, event.id)):
        events = quarters[goal.quarter - 1]
        if goal.kind == "goal":
            scorer = goal.scorer.nickname if goal.scorer else "용병" if goal.scorer_guest else "미지정"
            assist = goal.assist.nickname if goal.assist else "용병" if goal.assist_guest else ""
            events.append(("득점", scorer, assist))
        elif goal.kind == "own_goal":
            scorer = goal.scorer.nickname if goal.scorer else "미지정"
            events.append(("자책골", scorer, ""))
        else:
            events.append(("실점", "", ""))
    participants = sorted(a.member.nickname + (" (용병)" if a.member.is_guest else "") for a in attendees)
    return quarters, participants


@bp.get("/m/<int:mid>/mvp.png")
def mvp_card(mid):
    """카톡 공유용 MOM 결과 카드 (로그인 불필요, 서명된 주소만)."""
    _check_share_signature(mid)
    m = db.get_or_404(Match, mid)
    recap_or_roster = request.args.get("recap") == "1" or request.args.get("roster") == "1"
    if m.cancelled or m.status != "done" or (m.mvp_open() and not recap_or_roster):
        abort(404)  # 결과·명단 그림은 MOM 투표 중에도 공유 가능
    attendees = _attendees(m)
    if request.args.get("roster") == "1":
        png = card.render_mvp_roster(_mvp_roster(attendees), card.mvp_card_variant(m))
    else:
        t = db.session.get(Team, m.team_id)
        gs = Goal.query.filter_by(match_id=mid, deleted_at=None).all()
        quarters, participants = _mvp_results(gs, attendees)
        team_name = t.name if t else ""
        if request.args.get("quarters") == "1":
            png = card.render_quarter_share(m, team_name, quarters)
        elif request.args.get("recap") == "1":
            us = sum(1 for e in gs if e.kind == "goal")
            png = card.render_result_recap(m, team_name, us, len(gs) - us, quarters)
        elif request.args.get("podium") == "1":
            png = card.render_mvp_standalone(m, _mvp_podium(_mvp_tally(mid)))
        elif request.args.get("summary") == "1":
            us = sum(1 for e in gs if e.kind == "goal")
            png = card.render_mvp_summary(m, team_name, _mvp_podium(_mvp_tally(mid)), us, len(gs) - us)
        else:
            ws = [(db.session.get(Member, p).nickname, c) for p, c in _mvp_winners(mid)]
            us = sum(1 for e in gs if e.kind == "goal")
            png = card.render_mvp(m, team_name, ws, us, len(gs) - us, quarters, participants,
                                  preview=request.args.get("preview") == "1",
                                  summary_only=request.args.get("summary") == "1")
    r = make_response(png)
    r.headers["Content-Type"] = "image/png"
    r.headers["Cache-Control"] = "public, max-age=300"
    return r


@bp.post("/m/<int:mid>/mvp")
@login_required
def mvp(mid):
    m = Match.query.filter_by(id=mid, team_id=g.me.team_id).with_for_update().first_or_404()
    cid = request.form.get("candidate_id", type=int)
    back = url_for("views.record", mid=mid, _anchor="mvp")
    if m.cancelled or not m.mvp_open():
        flash("MOM 투표가 마감됐어요.")
        return redirect(back)
    if not cid or cid == g.me.id:
        return redirect(back)
    attending = Attendance.query.filter(Attendance.match_id == mid, Attendance.vote == "attend",
                                        Attendance.member_id.in_([g.me.id, cid])).count()
    if attending != 2:
        flash("이 경기 참석자만 MOM 투표에 참여할 수 있어요.")
        return redirect(back)
    v = db.session.get(MvpVote, (mid, g.me.id)) or MvpVote(match_id=mid, voter_id=g.me.id)
    v.candidate_id, v.voted_at = cid, datetime.utcnow()
    db.session.add(v)
    db.session.commit()
    nxt = request.form.get("back", "")
    if nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt:
        flash("MOM 투표를 마쳤어요. 고마워요!", "ok")
        return redirect(nxt)
    return redirect(url_for("views.record", mid=mid) + "#mvp")


# ---------- 팀원 관리 ----------
@bp.post("/team/name")
@perm_required("team")
def rename_team():
    name = request.form.get("name", "").strip()
    if not name or len(name) > 50:
        flash("팀 이름을 1~50자로 입력해 주세요.")
        return redirect(url_for("views.team_page"))
    team = db.get_or_404(Team, g.me.team_id)
    team.name = name
    db.session.commit()
    flash("팀 이름을 저장했어요.")
    return redirect(url_for("views.team_page"))


@bp.post("/team/crest")
@perm_required("theme")
def save_team_crest():
    """팀 엠블럼 이미지 올리기/지우기. 받은 파일은 512px PNG로 다시 그려 저장(원본 그대로 두지 않음)."""
    from io import BytesIO
    from PIL import Image, UnidentifiedImageError
    team = db.get_or_404(Team, g.me.team_id)
    if request.form.get("action") == "remove":
        team.crest = team.crest_v = None
        db.session.commit()
        flash("팀 엠블럼 이미지를 지웠어요.")
        return redirect(url_for("views.team_page"))
    err = _set_crest(team, request.files.get("crest"))
    if err:
        flash(err)
        return redirect(url_for("views.team_page"))
    db.session.commit()
    flash("팀 엠블럼을 바꿨어요.")
    return redirect(url_for("views.team_page"))


def _set_crest(team, f):
    """올린 파일을 512px PNG로 다시 그려 team.crest에 넣음. 문제가 있으면 안내 문구를 돌려줌."""
    from io import BytesIO
    from PIL import Image, UnidentifiedImageError
    data = f.read(3 * 1024 * 1024 + 1) if f else b""
    if not data or len(data) > 3 * 1024 * 1024:
        return "3MB 이하 PNG·JPG 이미지를 골라 주세요."
    try:
        img = Image.open(BytesIO(data))
        if img.width * img.height > 40_000_000:
            raise ValueError
        img = img.convert("RGBA")
    except (UnidentifiedImageError, ValueError, OSError):
        return "이미지 파일을 읽을 수 없어요."
    if img.getbbox():
        img = img.crop(img.getbbox())
    side = max(img.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    sq = sq.resize((512, 512), Image.LANCZOS)
    out = BytesIO()
    sq.save(out, "PNG", optimize=True)
    team.crest = out.getvalue()
    team.crest_v = sha256(team.crest).hexdigest()[:12]
    return None


@bp.get("/emblem/<key>.png")
def emblem_image(key):
    """테마 색으로 칠한 백호 엠블럼 (공개 그림, 팀 정보 없음)."""
    from .emblem import TINT_KEYS, tinted
    from .themes import valid_color
    color = valid_color("#" + request.args.get("c", ""))
    if key not in TINT_KEYS or not color:
        abort(404)
    resp = make_response(tinted(key, color))
    resp.headers["Content-Type"] = "image/png"
    resp.headers["Cache-Control"] = "public, max-age=604800"
    return resp


@bp.get("/t/<int:tid>/crest.png")
def team_crest(tid):
    t = db.get_or_404(Team, tid)
    if not t.crest:
        abort(404)
    r = make_response(t.crest)
    r.headers["Content-Type"] = "image/png"
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


@bp.post("/team/theme")
@perm_required("theme")
def save_team_theme():
    from .themes import DEFAULT_COLORS, THEME_KEYS, theme_name, valid_color
    skin = request.form.get("skin", "")
    if skin not in THEME_KEYS:
        abort(400)
    team = db.get_or_404(Team, g.me.team_id)
    team.skin = skin or None
    from .emblem import KEYS as BAEKHO_KEYS
    mascot = request.form.get("mascot", "")
    upload = request.files.get("crest")
    if upload and upload.filename:
        err = _set_crest(team, upload)
        if err:
            db.session.rollback()
            flash(err)
            return redirect(url_for("views.team_style"))
        mascot = "crest"
    if mascot == "crest":  # 올린 이미지 사용: 백호 선택은 그대로 둠
        if not team.crest_v:
            abort(400)
        mascot = (team.mascot or "")[:-1] if (team.mascot or "").endswith(("c", "p")) else (team.mascot or "")
    else:  # 백호 모양을 고르면 올린 이미지는 내림
        team.crest = team.crest_v = None
    suffix = {"classic": "c", "purple": "p"}.get(request.form.get("ecolor"), "")
    if mascot and mascot != "lt":  # 첫 글자 엠블럼은 팀 색을 그대로 씀
        mascot += suffix
    if mascot == "b1c":  # 기본 모양·기본 색 = 처음 상태
        mascot = ""
    if mascot and mascot not in BAEKHO_KEYS:
        abort(400)
    team.mascot = mascot or None
    if skin == "c":
        team.color1 = valid_color(request.form.get("color1")) or DEFAULT_COLORS[0]
        team.color2 = valid_color(request.form.get("color2")) or DEFAULT_COLORS[1]
    db.session.commit()
    flash("팀 꾸미기를 저장했어요.", "ok")
    return redirect(url_for("views.team_style"))


@bp.get("/team/style")
@perm_required("theme")
def team_style():
    team = db.get_or_404(Team, g.me.team_id)
    nxt = Match.query.filter(Match.team_id == team.id, Match.cancelled.is_(False),
                             Match.date_time >= datetime.now().replace(hour=0, minute=0)) \
        .order_by(Match.date_time).first()
    dday = (nxt.date_time.date() - datetime.now().date()).days if nxt else None
    return render_template("team_style.html", nxt=nxt, dday=dday, m=None, tab="team")


@bp.get("/team")
@login_required
def team_page():
    order = {"owner": 0, "coach": 1, "treasurer": 2, "member": 3}
    ms = sorted(Member.query.filter_by(team_id=g.me.team_id, is_guest=False, is_active=True),
                key=lambda x: (x.id != g.me.id, order.get(x.role, 9), x.nickname))
    gone = Member.query.filter_by(team_id=g.me.team_id, is_guest=False, is_active=False, pending=False,
                                  deleted_at=None).all()
    if g.me.can("team") and gone and "member_delete_token" not in session:
        session["member_delete_token"] = token_hex(32)
    return render_template("team.html", members=ms, gone=gone, roles=ROLES, STATUSES=STATUSES, m=None, tab="team")


@bp.post("/team/members/<int:member_id>/approval")
@perm_required("schedule")
def member_approval(member_id):
    """가입 신청 승인/거절 (운영진)."""
    x = Member.query.filter_by(id=member_id, team_id=g.me.team_id, is_guest=False, pending=True,
                               deleted_at=None).with_for_update().first_or_404()
    action = request.form.get("action")
    if action == "approve":
        from .teams import approve
        approve(x)
        flash(f"{x.nickname}님의 가입을 승인했어요.")
    elif action == "reject":
        flash(f"{x.nickname}님의 가입 신청을 거절했어요.")
        db.session.delete(x)
    else:
        abort(400)
    db.session.commit()
    return redirect(url_for("views.team_page"))


@bp.route("/team/recruitment/<kind>", methods=["GET", "POST"])
@perm_required("schedule")
def recruitment_defaults(kind):
    opponent_fields = (
        ("format", "경기 방식(인원)", 80),
        ("fee", "참가비(원구장비/분담구장비)", 120),
        ("age", "연령대", 40),
        ("level", "실력", ("상", "중상", "중", "중하", "하")),
        ("experienced", "선출 인원", 20),
        ("uniform", "유니폼(상/하)", 80),
        ("contact", "대표자 연락처", 60),
        ("note", "기타 전하는 말씀", 500),
    )
    guest_fields = (
        ("end_minutes", "기본 경기 길이", ("90", "120", "150", "180")),
        ("games", "최소 보장 게임", ("1~2", "2~3", "3~4", "풀타임")),
        ("contact", "게시용 연락처", 60),
        ("note", "안내 문구", 500),
    )
    if kind not in ("opponent", "guest"):
        abort(404)
    team = db.get_or_404(Team, g.me.team_id)
    column = "opponent_recruitment_defaults" if kind == "opponent" else "guest_recruitment_defaults"
    fields = opponent_fields if kind == "opponent" else guest_fields
    values = getattr(team, column) or {}
    if request.method == "POST":
        values = {}
        for name, _, allowed in fields:
            value = request.form.get(name, "").strip()
            if isinstance(allowed, tuple):
                if value and value not in allowed:
                    abort(400)
            else:
                value = value[:allowed]
            if value:
                values[name] = value
        if kind == "guest":
            positions = request.form.getlist("position")
            if any(position not in POSITIONS for position in positions):
                abort(400)
            values["positions"] = [position for position in POSITIONS if position in positions]
        setattr(team, column, values)
        db.session.commit()
        flash("모집글 기본값을 저장했어요.")
        return redirect(url_for("views.recruitment_defaults", kind=kind))
    return render_template("recruitment_defaults.html", kind=kind, fields=fields, values=values,
                           positions=POSITIONS, tab="team", m=None)


@bp.post("/team/match-settings")
@perm_required("schedule")
def save_team_match_settings():
    target_attendance = request.form.get("target_attendance", type=int)
    if target_attendance is None or not 11 <= target_attendance <= 30:
        flash("기본 참석 정원은 11~30명으로 입력해 주세요.")
    else:
        team = db.get_or_404(Team, g.me.team_id)
        team.target_attendance = target_attendance
        db.session.commit()
        flash("기본 참석 정원을 저장했어요.")
    return redirect(url_for("views.team_page", _anchor="team-match-settings"))


@bp.post("/team/<int:member_id>/delete")
@perm_required("team")
def delete_inactive_member(member_id):
    token = session.get("member_delete_token")
    submitted = request.form.get("delete_token", "")
    if not token or not submitted.isascii() or not compare_digest(token, submitted):
        abort(403)
    if member_id == g.me.id:
        abort(403)
    member = Member.query.filter_by(id=member_id, team_id=g.me.team_id, is_guest=False,
                                   is_active=False, role="member", deleted_at=None).with_for_update().first_or_404()
    checks = (
        ("경기 참석 투표", Attendance.member_id == member_id),
        ("스쿼드 배정", QuarterAssignment.member_id == member_id),
        ("득점·도움", (Goal.scorer_id == member_id) | (Goal.assist_id == member_id)),
        ("MOM 투표", (MvpVote.voter_id == member_id) | (MvpVote.candidate_id == member_id)),
        ("팀 투표", TeamBallot.member_id == member_id),
        ("회비", (DuesHistory.member_id == member_id) | (DuesHistory.actor_id == member_id)),
        ("기존 회비", DuesPayment.member_id == member_id),
        ("초대한 용병", Member.invited_by_id == member_id),
    )
    linked = [label for label, condition in checks if db.session.scalar(db.select(db.exists().where(condition)))]
    name = member.nickname
    if linked:
        member.deleted_at = match_now()
        member.kakao_id = None
        member.nickname = f"삭제된 팀원 #{member_id}"
        member.age = member.foot = member.status = None
        member.position = "MF"
        member.position2 = member.position3 = member.invited_by_id = None
    else:
        db.session.delete(member)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("연결 기록이 있어 계정을 삭제할 수 없어요.")
    else:
        suffix = " 연결 기록에는 삭제된 팀원으로 표시돼요." if linked else ""
        flash(f"{name} (#{member_id}) 계정을 영구 삭제했어요.{suffix}")
    return redirect(url_for("views.team_page"))


def _dues_month(value):
    try:
        return date.fromisoformat(f"{value}-01")
    except ValueError:
        return None


ANNUAL_DUES_AMOUNT = 200_000


def _annual_amount(team):
    return (team.annual_dues if team and team.annual_dues else None) or ANNUAL_DUES_AMOUNT


def _unreversed_dues(team_id, kind):
    reversed_ids = db.select(DuesHistory.reversal_of).where(
        DuesHistory.team_id == team_id, DuesHistory.reversal_of.is_not(None))
    return DuesHistory.query.filter_by(team_id=team_id, kind=kind).filter(DuesHistory.id.not_in(reversed_ids))


def _annual_payments(team_id, year):
    return _unreversed_dues(team_id, "payment").filter_by(month=date(year, 1, 1), annual=True)


@bp.get("/team/dues")
@login_required
def team_dues():
    month = _dues_month(request.args.get("month")) or _today().replace(day=1)
    year = request.args.get("year", _today().year, type=int)
    if not 1 <= year <= 9999:
        abort(400)
    team_id = g.me.team_id
    annual = _annual_payments(team_id, year)
    mine = annual.filter_by(member_id=g.me.id).first() is not None
    members, paid = [], set()
    manager = g.me.can("dues")
    view = request.args.get("view", "payments")
    if view not in ("payments", "expenses", "history"):
        view = "history"
    if manager and view == "payments":
        members = Member.query.filter_by(team_id=team_id, is_guest=False, is_active=True).order_by(Member.nickname).all()
        paid = {payment.member_id for payment in annual}
    history = DuesHistory.query.filter_by(team_id=team_id)
    totals = dict(history.with_entities(DuesHistory.kind, func.sum(DuesHistory.amount)).group_by(DuesHistory.kind))
    if not manager and view != "expenses":
        history = history.filter_by(member_id=g.me.id)
    opening = totals.get("opening", 0) - totals.get("opening_reversal", 0)
    recent_expenses = (_unreversed_dues(team_id, "expense")
                       .order_by(DuesHistory.occurred_on.desc().nulls_last(), DuesHistory.id.desc()).limit(3).all()
                       if view == "payments" else [])
    has_opening = manager and _unreversed_dues(team_id, "opening").first() is not None
    monthly = request.args.get("history") == "month"
    history = history.filter_by(month=month) if monthly else history
    if view == "expenses":
        history = history.filter(DuesHistory.kind.in_(("expense", "expense_reversal")))
    entries = history.order_by(func.coalesce(DuesHistory.occurred_on, DuesHistory.month).desc(), DuesHistory.id.desc()) \
        .paginate(page=max(1, request.args.get("page", 1, type=int)), per_page=30, error_out=False)
    reversed_ids = {row.reversal_of for row in DuesHistory.query.filter(
        DuesHistory.team_id == team_id, DuesHistory.reversal_of.in_([entry.id for entry in entries.items]))}
    team = db.session.get(Team, team_id)
    return render_template("team_dues.html", month=month, year=year, annual_amount=_annual_amount(team), mine=mine, members=members, paid=paid,
                           entries=entries, reversed_ids=reversed_ids, monthly=monthly, today=_today(), view=view,
                           expense_key=token_hex(16) if view == "expenses" else None,
                           income=totals.get("payment", 0) - totals.get("payment_reversal", 0),
                           expenses=totals.get("expense", 0) - totals.get("expense_reversal", 0),
                           opening=opening, has_opening=has_opening, recent_expenses=recent_expenses, tab="team",
                           team=team,
                           notice_sig=_dues_notice_sig(team_id, year) if manager and view == "payments" else None)


def _dues_notice_sig(team_id, year):
    return hmac.new(app.secret_key.encode(), f"dues:{team_id}:{year}".encode(), "sha256").hexdigest()[:16]


@bp.get("/t/<int:tid>/dues/<int:year>.png")
def dues_notice_card(tid, year):
    """미납 알림 카톡 썸네일. 카카오 서버가 로그인 없이 가져가므로 서명으로 확인."""
    if not compare_digest(request.args.get("s", ""), _dues_notice_sig(tid, year)):
        abort(404)
    t = db.get_or_404(Team, tid)
    total = Member.query.filter_by(team_id=tid, is_guest=False, is_active=True).count()
    paid = _annual_payments(tid, year).join(Member, Member.id == DuesHistory.member_id) \
        .filter(Member.is_guest.is_(False), Member.is_active.is_(True)).count()
    r = make_response(card.render_dues_notice(t.name, year, _annual_amount(t), paid, total, card.team_share_theme(t), crest=t))
    r.headers["Content-Type"] = "image/png"
    r.headers["Cache-Control"] = "public, max-age=300"
    return r


@bp.post("/team/dues")
@perm_required("dues")
def save_dues():
    month = _dues_month(request.form.get("month"))
    if not month:
        abort(400)
    team_id = g.me.team_id
    team = db.session.get(Team, team_id, with_for_update=True)
    action = request.form.get("action")
    return_view = request.form.get("view")
    if return_view not in ("payments", "expenses", "history"):
        return_view = "expenses" if action == "expense" else "payments"
    back = url_for("views.team_dues", month=month.strftime("%Y-%m"), view=return_view,
                   history="month" if request.form.get("history") == "month" else None)
    if action == "amount":
        flash("월회비는 현재 운영하지 않아요.")
        return redirect(back)
    elif action == "annual_amount":
        year = request.form.get("year", _today().year, type=int)
        amount = request.form.get("annual_dues", type=int)
        if amount is None or not 0 < amount <= 10_000_000:
            flash("연회비는 1원부터 1,000만 원까지 입력할 수 있어요.")
        else:
            team.annual_dues = amount
            db.session.commit()
            flash(f"연회비를 {amount:,}원으로 바꿨어요. 이미 낸 회비 기록은 그대로예요.")
        return redirect(url_for("views.team_dues", view="payments", year=year, month=month.strftime("%Y-%m")))
    elif action in ("paid", "unpaid"):
        year = request.form.get("year", type=int)
        if year is None or not 1 <= year <= 9999:
            abort(400)
        annual_period = date(year, 1, 1)
        back = url_for("views.team_dues", view="payments", year=year, month=month.strftime("%Y-%m"))
        member = Member.query.filter_by(id=request.form.get("member_id", type=int), team_id=team_id,
                                        is_guest=False, is_active=True).first_or_404()
        entry = _annual_payments(team_id, year).filter_by(member_id=member.id).first()
        if action == "paid" and entry is None:
            _write_dues("payment", annual_period, _annual_amount(team), _today(), member_id=member.id, annual=True)
        elif action == "unpaid" and entry is not None:
            _write_dues("payment_reversal", annual_period, entry.amount, _today(), member_id=member.id,
                        annual=True, reversal_of=entry.id)
        flash("납부 상태를 저장했어요.")
    elif action == "expense":
        amount = request.form.get("expense_amount", type=int)
        memo = request.form.get("memo", "").strip()
        key = request.form.get("expense_key", "")
        try:
            occurred = date.fromisoformat(request.form.get("occurred_on", ""))
        except ValueError:
            abort(400)
        if (not amount or not 0 < amount <= 2147483647 or not 1 <= len(memo) <= 120 or occurred > _today()
                or len(key) != 32 or any(c not in "0123456789abcdef" for c in key)):
            abort(400)
        if DuesHistory.query.filter_by(team_id=team_id, request_key=key).first():
            return redirect(back)
        _write_dues("expense", occurred.replace(day=1), amount, occurred, memo=memo, request_key=key)
        flash("사용 내역을 등록했어요.")
    elif action == "opening":
        amount = request.form.get("opening_amount", type=int)
        try:
            occurred = date.fromisoformat(request.form.get("occurred_on", ""))
        except ValueError:
            abort(400)
        if not amount or abs(amount) > 2147483647 or occurred > _today():
            abort(400)
        if _unreversed_dues(team_id, "opening").first():
            flash("등록된 이월 잔액을 취소한 뒤 다시 등록해 주세요.")
            return redirect(back)
        memo = request.form.get("memo", "").strip()[:120] or None
        _write_dues("opening", occurred.replace(day=1), amount, occurred, memo=memo)
        flash("기존 회비 잔액을 이월했어요.")
    elif action in ("reverse_expense", "reverse_opening"):
        kind = "expense" if action == "reverse_expense" else "opening"
        original = DuesHistory.query.filter_by(id=request.form.get("entry_id", type=int), team_id=team_id,
                                               kind=kind).first_or_404()
        if not DuesHistory.query.filter_by(team_id=team_id, reversal_of=original.id).first():
            _write_dues(kind + "_reversal", original.month, original.amount, _today(),
                        memo=original.memo, reversal_of=original.id)
        flash("취소했어요. 원래 내역과 취소 기록은 모두 남아요.")
    else:
        abort(400)
    db.session.commit()
    return redirect(back)


def _write_dues(kind, month, amount, occurred_on, **details):
    row = DuesHistory(team_id=g.me.team_id, actor_id=g.me.id, kind=kind, month=month, amount=amount,
                      occurred_on=occurred_on, created_at=match_now(), **details)
    db.session.add(row)
    db.session.flush()
    return row


@bp.post("/team/<int:member_id>/status")
@perm_required("lineup")
def team_status(member_id):
    """운영자 전용 팀원 상태 (장기불참·부상은 미투표 독려 대상에서 빠짐)."""
    x = Member.query.filter_by(id=member_id, team_id=g.me.team_id, is_guest=False, is_active=True).first_or_404()
    s = request.form.get("status", "")
    role = request.form.get("role")
    if s not in ("", *STATUSES):
        abort(400)
    if role is not None:
        if not g.me.can("team") or x.id == g.me.id:
            abort(403)
        if role not in ("coach", "treasurer", "member"):
            abort(400)
        x.role = role
    x.status = s or None
    db.session.commit()
    flash("팀원 정보를 저장했어요.")
    return redirect(url_for("views.team_page"))


@bp.post("/team/<int:member_id>")
@perm_required("team")
def team_update(member_id):
    x = Member.query.filter_by(id=member_id, team_id=g.me.team_id, is_guest=False,
                               deleted_at=None).with_for_update().first_or_404()
    act = request.form["action"]
    if x.id == g.me.id and act != "owner":
        flash("본인 역할은 구단주를 넘길 때만 바뀌어요")
    elif act == "owner":  # 구단주 위임 → 나는 감독으로
        x.role, g.me.role = "owner", "coach"
    elif act in ("coach", "treasurer", "member"):
        x.role = act
    elif act == "remove":
        x.is_active, x.role = False, "member"
    elif act == "restore":
        x.is_active = True
    db.session.commit()
    return redirect(url_for("views.team_page"))
