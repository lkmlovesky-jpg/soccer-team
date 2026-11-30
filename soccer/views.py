from datetime import datetime
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import func
from .assign import AssignError, Player, assign, MIN_N, MAX_N, summary
from .auth import login_required
from .models import (db, Attendance, Match, MatchStat, Member, MvpVote,
                     QuarterAssignment, POSITIONS)

bp = Blueprint("views", __name__)


def _attendees(match):
    """참석자. 도착한 사람 먼저(도착순), 그다음 투표순."""
    rows = Attendance.query.filter_by(match_id=match.id, vote="attend").all()
    return sorted(rows, key=lambda a: (a.arrived_at is None, a.arrived_at or a.voted_at))


@bp.get("/")
@login_required
def home():
    m = Match.query.order_by(Match.date_time.desc()).first()
    return redirect(url_for("views.match", mid=m.id)) if m else render_template("empty.html")


@bp.post("/matches")
@login_required
def create_match():
    m = Match(team_id=g.me.team_id, place=request.form["place"],
              date_time=datetime.fromisoformat(request.form["date_time"]))
    db.session.add(m)
    db.session.commit()
    return redirect(url_for("views.match", mid=m.id))


# ---------- 화면 1: 경기/투표 ----------
@bp.get("/m/<int:mid>")
@login_required
def match(mid):
    m = db.get_or_404(Match, mid)
    att = _attendees(m)
    absent = Attendance.query.filter_by(match_id=mid, vote="absent").all()
    mine = db.session.get(Attendance, (mid, g.me.id))
    return render_template("match.html", m=m, att=att, absent=absent, mine=mine,
                           n=len(att), MIN_N=MIN_N, MAX_N=MAX_N, positions=POSITIONS, tab="vote")


@bp.post("/m/<int:mid>/vote")
@login_required
def vote(mid):
    Attendance.cast(mid, g.me.id, request.form["vote"])
    db.session.commit()
    return redirect(url_for("views.match", mid=mid))


@bp.post("/m/<int:mid>/guest")
@login_required
def add_guest(mid):
    gm = Member(team_id=g.me.team_id, nickname=request.form["nickname"], is_guest=True,
                position=request.form["position"], invited_by_id=g.me.id)
    db.session.add(gm)
    db.session.flush()
    Attendance.cast(mid, gm.id, "attend")
    db.session.commit()
    return redirect(url_for("views.match", mid=mid))


# ---------- 화면 2: 쿼터 배정 ----------
@bp.get("/m/<int:mid>/quarters")
@login_required
def quarters(mid):
    m = db.get_or_404(Match, mid)
    att = _attendees(m)
    rows = QuarterAssignment.query.filter_by(match_id=mid).all()
    qs = {q: [r for r in rows if r.quarter == q] for q in range(1, 5)}
    order = {p: i for i, p in enumerate(POSITIONS)}
    for q in qs.values():
        q.sort(key=lambda r: order[r.position_slot])
    played = {}
    for r in rows:
        played[r.member_id] = played.get(r.member_id, 0) + 1
    names = {a.member_id: a.member for a in att}
    return render_template("quarters.html", m=m, att=att, qs=qs, played=played,
                           names=names, n=len(att), tab="quarters")


@bp.post("/m/<int:mid>/arrive/<int:member_id>")
@login_required
def arrive(mid, member_id):
    a = db.get_or_404(Attendance, (mid, member_id))
    a.arrived_at = None if a.arrived_at else datetime.utcnow()
    db.session.commit()
    return redirect(url_for("views.quarters", mid=mid))


@bp.post("/m/<int:mid>/assign")
@login_required
def do_assign(mid):
    att = _attendees(db.get_or_404(Match, mid))
    players = [Player(a.member_id, a.member.position, i) for i, a in enumerate(att)]
    q1 = [int(x) for x in request.form.getlist("q1")] or None
    try:
        res = assign(players, q1)
    except AssignError as e:
        flash(str(e))
        return redirect(url_for("views.quarters", mid=mid))
    QuarterAssignment.query.filter_by(match_id=mid).delete()
    for q, slots in res.items():
        for pid, slot in slots.items():
            db.session.add(QuarterAssignment(match_id=mid, quarter=q, member_id=pid,
                                             position_slot=slot))
    db.get_or_404(Match, mid).status = "assigned"
    db.session.commit()
    return redirect(url_for("views.quarters", mid=mid))


@bp.post("/m/<int:mid>/swap")
@login_required
def swap(mid):
    """수동 수정: 해당 쿼터의 out 선수를 벤치의 in 선수로 교체 (슬롯 유지)."""
    r = QuarterAssignment.query.filter_by(match_id=mid, quarter=int(request.form["quarter"]),
                                          member_id=int(request.form["out_id"])).first_or_404()
    r.member_id = int(request.form["in_id"])
    db.session.commit()
    return redirect(url_for("views.quarters", mid=mid) + f"#q{r.quarter}")


# ---------- 화면 3: 기록 + MVP ----------
def _season():
    goals = dict(db.session.query(MatchStat.member_id, func.sum(MatchStat.goals))
                 .group_by(MatchStat.member_id).all())
    assists = dict(db.session.query(MatchStat.member_id, func.sum(MatchStat.assists))
                   .group_by(MatchStat.member_id).all())
    apps = dict(db.session.query(Attendance.member_id, func.count())
                .join(Match).filter(Attendance.vote == "attend", Match.status == "done")
                .group_by(Attendance.member_id).all())
    mvps = {}
    for m in Match.query.filter_by(status="done"):
        top = (db.session.query(MvpVote.candidate_id, func.count().label("c"))
               .filter_by(match_id=m.id).group_by(MvpVote.candidate_id)
               .order_by(func.count().desc()).first())
        if top:
            mvps[top[0]] = mvps.get(top[0], 0) + 1
    rows = [dict(m=mb, apps=apps.get(mb.id, 0), g=goals.get(mb.id, 0) or 0,
                 a=assists.get(mb.id, 0) or 0, mvp=mvps.get(mb.id, 0))
            for mb in Member.query.filter_by(is_guest=False, is_active=True)]
    return sorted(rows, key=lambda r: (-r["g"], -r["a"], -r["mvp"]))


@bp.get("/m/<int:mid>/record")
@login_required
def record(mid):
    m = db.get_or_404(Match, mid)
    att = _attendees(m)
    stats = {s.member_id: s for s in MatchStat.query.filter_by(match_id=mid)}
    tally = dict(db.session.query(MvpVote.candidate_id, func.count())
                 .filter_by(match_id=mid).group_by(MvpVote.candidate_id).all())
    my_vote = db.session.get(MvpVote, (mid, g.me.id))
    total = sum(tally.values())
    return render_template("record.html", m=m, att=att, stats=stats, tally=tally,
                           total=total, my_vote=my_vote, season=_season(), tab="record")


@bp.post("/m/<int:mid>/stats")
@login_required
def save_stats(mid):
    for a in _attendees(db.get_or_404(Match, mid)):
        s = db.session.get(MatchStat, (mid, a.member_id)) or MatchStat(match_id=mid, member_id=a.member_id)
        s.goals = int(request.form.get(f"g{a.member_id}", 0))
        s.assists = int(request.form.get(f"a{a.member_id}", 0))
        db.session.add(s)
    db.session.commit()
    return redirect(url_for("views.record", mid=mid))


@bp.post("/m/<int:mid>/finish")
@login_required
def finish(mid):
    db.get_or_404(Match, mid).status = "done"
    db.session.commit()
    return redirect(url_for("views.record", mid=mid) + "#mvp")


@bp.post("/m/<int:mid>/mvp")
@login_required
def mvp(mid):
    m = db.get_or_404(Match, mid)
    cid = int(request.form["candidate_id"])
    if m.status != "done" or cid == g.me.id:
        abort(400)
    v = db.session.get(MvpVote, (mid, g.me.id)) or MvpVote(match_id=mid, voter_id=g.me.id)
    v.candidate_id, v.voted_at = cid, datetime.utcnow()
    db.session.add(v)
    db.session.commit()
    return redirect(url_for("views.record", mid=mid) + "#mvp")
