"""여러 팀: 팀 만들기, 초대 링크, 가입 신청, 팀 바꾸기."""
from hashlib import sha256
from types import SimpleNamespace

from flask import (Blueprint, abort, flash, g, jsonify, make_response, redirect,
                   render_template, request, session, url_for)
from sqlalchemy.exc import IntegrityError

from . import card
from .auth import current_member, login_required, memberships, perm_required, sign_in
from .models import db, Attendance, Match, Member, Team, match_now, new_invite_code
from .themes import DEFAULT_COLORS, KIT_COLORS, valid_color

bp = Blueprint("teams", __name__)
MAX_OWNED = 5  # 한 사람이 만들 수 있는 팀 수


def next_match(team_id):
    """초대·승인 대기 화면에 보일 다음 경기 (오늘 경기는 시작 전까지)."""
    return Match.query.filter(Match.team_id == team_id, Match.cancelled.is_(False), Match.status != "done",
                              Match.date_time >= match_now()).order_by(Match.date_time, Match.id).first()


def invite_info(team):
    """초대 창과 링크 미리보기에 쓰는 값."""
    m = next_match(team.id)
    key = (team.name, team.skin, team.color1, team.color2, team.mascot, team.crest_v,
           m and (m.date_time.isoformat(), m.place), card.EMBLEM_VERSION, "invite1")
    return {"match": m, "url": url_for("teams.invite", code=team.invite_code),
            "img": url_for("teams.invite_card", code=team.invite_code, v=sha256(repr(key).encode()).hexdigest()[:12])}


def join_team(team, kakao_id, nickname):
    """가입 신청 줄을 찾거나 만듦. 내보낸 사람이면 None."""
    x = Member.query.filter_by(team_id=team.id, kakao_id=kakao_id, deleted_at=None).first()
    if x:
        return x if x.usable else None
    known = next(iter(memberships(kakao_id)), None)  # 다른 팀 프로필이 있으면 그대로 가져옴
    x = Member(team_id=team.id, kakao_id=kakao_id, nickname=(known.nickname if known else nickname)[:30],
               position=known.position if known else "MF", role="member", pending=True, is_active=False)
    if known:
        for k in ("position2", "position3", "foot", "age"):
            setattr(x, k, getattr(known, k))
        x.profile_done = not known.needs_profile
    db.session.add(x)
    try:
        db.session.commit()
    except IntegrityError:  # 두 번 눌러 동시에 들어온 경우
        db.session.rollback()
        x = Member.query.filter_by(team_id=team.id, kakao_id=kakao_id, deleted_at=None).first()
    return x


def prevote_match(x):
    """승인 전에 미리 투표한 경기. 그사이 취소·종료되거나 일정이 바뀌었으면 None."""
    if x.prevote not in ("attend", "absent") or not x.prevote_match_id:
        return None
    m = db.session.get(Match, x.prevote_match_id)
    ok = m and m.team_id == x.team_id and not m.cancelled and m.status != "done" and m.schedule_revision == x.prevote_revision
    return m if ok else None


def approve(x):
    """승인하고, 기다리는 동안 해 둔 투표를 넣음."""
    x.pending, x.is_active = False, True
    m = prevote_match(x)
    if m and not Attendance.query.filter_by(match_id=m.id, member_id=x.id).first():
        Attendance.cast(m.id, x.id, x.prevote)
    x.prevote = x.prevote_match_id = x.prevote_revision = None


# ---------- 팀 만들기 ----------
@bp.route("/team/new", methods=["GET", "POST"])
def create():
    g.me = current_member()
    kid = session.get("kakao_id")
    if not kid:
        return redirect(url_for("auth.login"))
    error = None
    if request.method == "POST":
        name = " ".join(request.form.get("name", "").split())
        c1, c2 = (valid_color(request.form.get(k)) for k in ("color1", "color2"))
        if not 1 <= len(name) <= 20:
            error = "팀 이름을 1~20자로 입력해 주세요."
        elif not c1 or not c2:
            error = "유니폼 색을 골라 주세요."
        elif Member.query.filter_by(kakao_id=kid, role="owner", is_active=True, deleted_at=None).count() >= MAX_OWNED:
            error = f"한 사람이 만들 수 있는 팀은 {MAX_OWNED}개까지예요."
        else:
            known = next(iter(memberships(kid)), None)
            team = Team(name=name, skin="c", color1=c1, color2=c2, mascot="lt", target_attendance=16)
            db.session.add(team)
            db.session.flush()
            x = Member(team_id=team.id, kakao_id=kid, role="owner", is_active=True, pending=False,
                       nickname=(known.nickname if known else session.get("kakao_nick") or "운영자")[:30],
                       position=known.position if known else "MF")
            if known:
                for k in ("position2", "position3", "foot", "age"):
                    setattr(x, k, getattr(known, k))
                x.profile_done = not known.needs_profile
            db.session.add(x)
            db.session.commit()
            session["next"] = url_for("views.home")
            return sign_in(x)
    has_team = bool(g.me)
    c1 = valid_color(request.form.get("color1")) or DEFAULT_COLORS[0]
    c2 = valid_color(request.form.get("color2")) or DEFAULT_COLORS[1]
    preview = SimpleNamespace(name=request.form.get("name") or "우리 팀", skin="c", color1=c1, color2=c2, mascot="lt",
                              crest_png=None, id=None)
    g.me = None  # 이 화면은 어느 팀에도 속하지 않은 모습으로
    page = render_template("team_new.html", error=error, KIT=KIT_COLORS, has_team=has_team,
                           name=request.form.get("name", ""), preview=preview,
                           c1=c1, c2=c2)
    return page, 400 if error else 200


# ---------- 초대 링크 ----------
def _by_code(code):
    return Team.query.filter_by(invite_code=code).first() if code else None


@bp.get("/j/<code>")
def invite(code):
    team = _by_code(code)
    g.me = current_member()
    if not team:
        back = g.me
        g.me = None
        return render_template("invite.html", mode="expired", back=back), 404
    kid = session.get("kakao_id")
    x = kid and Member.query.filter_by(team_id=team.id, kakao_id=kid, deleted_at=None).first()
    if x and x.usable:  # 이미 이 팀 사람
        return sign_in(x)
    known = g.me
    g.me, g.page_team = None, team
    info = invite_info(team)
    owner = Member.query.filter_by(team_id=team.id, role="owner", is_active=True, deleted_at=None).first()
    return render_template("invite.html", mode="left" if x else "known" if kid else "new", known=known, code=code,
                           owner=owner, invite_og=info, nxt=info["match"],
                           cnt=Member.query.filter_by(team_id=team.id, is_guest=False, is_active=True).count())


@bp.get("/j/<code>/kakao")
def invite_login(code):
    if not _by_code(code):
        return redirect(url_for("teams.invite", code=code))
    session["join"] = code
    session.pop("next", None)
    return redirect(url_for("auth.kakao"))


@bp.post("/j/<code>")
def invite_join(code):
    """이미 로그인한 사람의 가입 신청."""
    team = _by_code(code)
    current_member()
    kid = session.get("kakao_id")
    if not team or not kid:
        return redirect(url_for("teams.invite", code=code))
    x = join_team(team, kid, session.get("kakao_nick") or "팀원")
    if not x:
        return redirect(url_for("teams.invite", code=code))
    session["next"] = url_for("views.index")
    return sign_in(x)


@bp.get("/j/<code>/card.png")
def invite_card(code):
    team = _by_code(code) or abort(404)
    r = make_response(card.render_invite(team, next_match(team.id)))
    r.headers["Content-Type"] = "image/png"
    r.headers["Cache-Control"] = "public, max-age=300"
    return r


@bp.post("/team/invite/renew")
@perm_required("schedule")
def renew_invite():
    db.session.get(Team, g.me.team_id).invite_code = new_invite_code()
    db.session.commit()
    flash("새 초대 링크를 만들었어요. 예전 링크로는 가입할 수 없어요.", "ok")
    return redirect(url_for("views.team_page"))


# ---------- 가입 신청 ----------
@bp.post("/team/approvals")
@perm_required("schedule")
def approve_all():
    """화면에 보였던 신청만 한꺼번에 승인 (그 사이 새로 온 신청은 남겨 둠)."""
    ids = request.form.getlist("member_id", type=int)
    rows = Member.query.filter(Member.team_id == g.me.team_id, Member.id.in_(ids), Member.pending.is_(True),
                               Member.is_guest.is_(False), Member.deleted_at.is_(None)).with_for_update().all()
    for x in rows:
        approve(x)
    db.session.commit()
    flash(f"{len(rows)}명의 가입을 승인했어요.", "ok")
    return redirect(url_for("views.team_page"))


@bp.post("/pending/vote")
@login_required
def prevote():
    if not g.me.pending:
        return jsonify(pending=False), 409
    m = Match.query.filter_by(id=request.form.get("match_id", type=int), team_id=g.me.team_id).first_or_404()
    v = request.form.get("vote")
    if v not in ("attend", "absent"):
        abort(400)
    if m.cancelled or m.status == "done" or m.schedule_revision != request.form.get("schedule_revision", type=int):
        abort(409)
    g.me.prevote_match_id, g.me.prevote_revision, g.me.prevote = m.id, m.schedule_revision, v
    db.session.commit()
    if request.accept_mimetypes.best == "application/json":
        return jsonify(vote=v)
    return redirect(url_for("views.index"))


@bp.get("/pending/status")
def pending_status():
    """승인 대기 화면이 저절로 넘어가도록 확인하는 주소."""
    x = db.session.get(Member, session.get("member_id") or 0)
    r = jsonify(pending=bool(x and x.pending and not x.deleted_at))
    r.headers["Cache-Control"] = "no-store"
    return r


# ---------- 팀 바꾸기 ----------
@bp.post("/team/switch/<int:member_id>")
@login_required
def switch(member_id):
    kid = g.me.kakao_id
    x = Member.query.filter_by(id=member_id, kakao_id=kid, deleted_at=None).first() if kid else None
    if not x or not x.usable:
        abort(404)
    session["next"] = url_for("views.index" if x.pending else "views.home")
    return sign_in(x)
