import re
import secrets
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode, urlsplit

import requests
from flask import (Blueprint, abort, current_app as app, flash, redirect, render_template,
                   request, session, url_for, g)
from .models import db, Match, Member, Team, POSITIONS

bp = Blueprint("auth", __name__)
KAUTH, KAPI = "https://kauth.kakao.com", "https://kapi.kakao.com"


# 승인 대기 중에도 쓸 수 있는 화면
PENDING_OK = {"auth.profile", "teams.prevote", "teams.switch"}


def memberships(kakao_id):
    """이 카카오 계정이 들어갈 수 있는 팀원 줄 (활동 중인 팀 먼저)."""
    if not kakao_id:
        return []
    rows = Member.query.filter_by(kakao_id=kakao_id, is_guest=False, deleted_at=None).order_by(Member.id).all()
    return sorted((x for x in rows if x.usable), key=lambda x: x.pending)


def use_member(x):
    if session.get("member_id") != x.id:
        session["member_id"] = x.id
        for k in ("as_member", "calendar_month", "member_delete_token"):  # 팀마다 따로인 값
            session.pop(k, None)
    if x.kakao_id:
        session["kakao_id"] = x.kakao_id


def current_member():
    """지금 보고 있는 팀의 내 팀원 줄. 그 팀에서 빠졌으면 내 다른 팀으로."""
    x = db.session.get(Member, session.get("member_id") or 0)
    if x and x.usable:
        if x.kakao_id and session.get("kakao_id") != x.kakao_id:
            session["kakao_id"] = x.kakao_id
        return x
    gone = session.pop("member_id", None)
    if gone and session.pop("waiting", None):
        flash("가입 신청이 승인되지 않았어요. 운영진에게 문의해 주세요.")
    for x in memberships(session.get("kakao_id")):
        use_member(x)
        return x
    return None


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        is_record = request.endpoint == "views.record"
        mvp_vote = is_record and request.args.get("mvp") == "vote"
        vote_url = url_for("views.record", mid=request.view_args["mid"], mvp="vote", _anchor="mvp") if mvp_vote else None
        mid = (request.view_args or {}).get("mid")
        g.me = current_member()
        if not g.me:
            if request.endpoint == "views.match_live":  # 자동 갱신 요청: 로그인 뒤 돌아갈 주소를 바꾸지 않음
                abort(401)
            if session.get("kakao_id") and not _link_team(request.path):  # 로그인은 했지만 들어간 팀이 없음
                return redirect(url_for("teams.create"))
            session["next"] = vote_url or request.path
            # 링크 미리보기(카톡 등)가 경기 정보를 읽도록
            mvp = "vote" if mvp_vote else 1 if is_record else None
            return redirect(url_for("auth.login", m=mid, v=request.args.get("v"), notice=request.args.get("notice"), mvp=mvp,
                                    n=request.args.get("n", type=int)) if mid else url_for("auth.login"))
        if mid and request.method == "GET" and request.endpoint in ("views.match", "views.record"):
            # 내 다른 팀 경기 링크면 그 팀으로 바꿔서 보여줌
            team_id = db.session.query(Match.team_id).filter_by(id=mid).scalar()
            if team_id and team_id != g.me.team_id:
                other = next((x for x in memberships(g.me.kakao_id) if x.team_id == team_id), None)
                if not other:
                    return render_template("other_team.html", m=None), 404
                use_member(other)
                g.me = other
        if g.me.needs_profile and request.endpoint != "auth.profile":
            if vote_url:
                session["next"] = vote_url
            return redirect(url_for("auth.profile"))
        if g.me.pending and request.endpoint not in PENDING_OK:
            from .teams import next_match
            session["waiting"] = 1
            back = next((x for x in memberships(g.me.kakao_id) if not x.pending), None)
            return render_template("pending.html", m=None, pv=next_match(g.me.team_id), back=back)
        if not g.me.pending:
            session.pop("waiting", None)
        return f(*a, **k)
    return w


def perm_required(perm):
    def deco(f):
        @wraps(f)
        @login_required
        def w(*a, **k):
            if not g.me.can(perm):
                abort(403)
            return f(*a, **k)
        return w
    return deco


def sign_in(m):
    session.permanent = True  # 90일 유지 (create_app 설정)
    use_member(m)
    return redirect(session.pop("next", None) or url_for("views.index"))


@bp.get("/login")
def login():
    session.pop("join", None)  # 초대 링크로 들어오다 그만둔 기록은 지움
    ogm = db.session.get(Match, request.args.get("m", 0, type=int) or 0)
    mvp_preview = ogm if request.args.get("mvp") and ogm and not ogm.cancelled and ogm.status == "done" and not ogm.mvp_open() else None
    mvp_vote_preview = ogm if request.args.get("mvp") == "vote" and ogm and not ogm.cancelled and ogm.mvp_open() else None
    if ogm:
        g.page_team = db.session.get(Team, ogm.team_id)
    return render_template("login.html" if ogm else "start.html", dev=app.config["DEV_LOGIN"], ogm=ogm, mvp_preview=mvp_preview,
                           mvp_vote_preview=mvp_vote_preview,
                           mvp_version=request.args.get("v", "mvp-details"),
                           members=Member.query.filter_by(is_guest=False).all() if app.config["DEV_LOGIN"] else [])


@bp.get("/auth/kakao")
def kakao():
    session["kakao_state"] = state = secrets.token_urlsafe(24)  # 로그인 위조(CSRF) 방지
    q = urlencode({"client_id": app.config["KAKAO_REST_API_KEY"], "response_type": "code",
                   "redirect_uri": app.config["KAKAO_REDIRECT_URI"], "state": state})
    return redirect(f"{KAUTH}/oauth/authorize?{q}")


def _login_failed(message):
    flash(message)
    return redirect(url_for("auth.login"))


@bp.get("/auth/kakao/callback")
def kakao_callback():
    expected = session.pop("kakao_state", None)
    state = request.args.get("state", "")
    if not expected or not secrets.compare_digest(state, expected):
        return _login_failed("로그인 요청이 만료됐어요. 다시 시도해 주세요.")
    code = request.args.get("code")
    if request.args.get("error") or not code:  # 사용자가 동의 화면에서 취소
        return _login_failed("카카오 로그인을 취소했어요.")
    data = {"grant_type": "authorization_code", "client_id": app.config["KAKAO_REST_API_KEY"],
            "redirect_uri": app.config["KAKAO_REDIRECT_URI"], "code": code}
    if app.config["KAKAO_CLIENT_SECRET"]:  # 콘솔에서 Client Secret 켰을 때만 전송
        data["client_secret"] = app.config["KAKAO_CLIENT_SECRET"]
    try:
        tok = requests.post(f"{KAUTH}/oauth/token", data=data, timeout=5).json()
        me = requests.get(f"{KAPI}/v2/user/me", timeout=5,
                          headers={"Authorization": f"Bearer {tok['access_token']}"}).json()
        kid = str(me["id"])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return _login_failed("카카오 로그인에 실패했어요. 잠시 후 다시 시도해 주세요.")
    nick = me.get("kakao_account", {}).get("profile", {}).get("nickname", "팀원")
    session.permanent = True
    session["kakao_id"], session["kakao_nick"] = kid, nick[:30]
    from .teams import join_team
    code = session.pop("join", None)
    team = Team.query.filter_by(invite_code=code).first() if code else None
    rows = memberships(kid)
    if not team:
        team_id = _link_team(session.get("next") or "")
        mine = next((x for x in rows if x.team_id == team_id), None) or next(iter(rows), None)
        if mine:
            return sign_in(mine)
        team = db.session.get(Team, team_id) if team_id else None  # 처음 온 사람이 경기·투표 링크로 들어옴 → 그 팀에 신청
    if not team:
        session.pop("next", None)
        return redirect(url_for("teams.create"))
    m = join_team(team, kid, nick)
    if not m:
        return "팀에서 나간 계정이에요. 구단주에게 문의하세요.", 403
    return sign_in(m)


def _link_team(path):
    """로그인 전에 열려던 경기·팀 투표 링크의 팀 번호."""
    from .models import TeamPoll
    hit = re.match(r"/(m|polls)/(\d{1,9})(?:/|$)", path)
    if not hit:
        return None
    return db.session.query((Match if hit[1] == "m" else TeamPoll).team_id).filter_by(id=int(hit[2])).scalar()


@bp.get("/as-member")
@login_required
def as_member():
    if not g.me.is_admin:
        abort(403)
    mode = request.args.get("mode")
    if mode not in ("operator", "member"):
        abort(400)
    session["as_member"] = mode == "member"
    previous = urlsplit(request.referrer or "")
    if previous.netloc == request.host and previous.path.startswith("/") and not previous.path.startswith("//"):
        return redirect(previous.path + ("?" + previous.query if previous.query else ""))
    return redirect(url_for("views.index"))


@bp.get("/auth/dev/<int:mid>")
def dev(mid):
    """카카오 키 없이 테스트용. DEV_LOGIN=1 일 때만."""
    if not app.config["DEV_LOGIN"]:
        return "disabled", 404
    return sign_in(db.get_or_404(Member, mid))


def _bad_profile():
    """포지션과 나이(선택) 확인."""
    raw = request.form.get("age", "").strip()
    age = request.form.get("age", type=int)
    return request.form.get("position") not in POSITIONS or bool(raw) and (age is None or not 10 <= age <= 80)


def _update_profile(member):
    name = request.form.get("nickname", "").strip()[:30]
    if name:
        member.nickname = name
    member.position = request.form["position"]
    p2 = request.form.get("position2") or None
    p3 = request.form.get("position3") or None
    p2 = p2 if p2 in POSITIONS and p2 != member.position else None
    p3 = p3 if p3 in POSITIONS and p3 not in (member.position, p2) else None
    member.position2, member.position3 = p2 or p3, p3 if p2 else None
    member.foot = request.form.get("foot") if request.form.get("foot") in ("L", "R", "B") else None
    member.age = request.form.get("age", type=int)
    member.profile_done = True


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    page = "profile_quick.html" if g.me.needs_profile else "profile.html"
    if request.method == "POST":
        if _bad_profile():
            return render_template(page, positions=POSITIONS,
                                   error="기본 포지션과 나이(10~80세)를 확인해 주세요."), 400
        _update_profile(g.me)
        db.session.commit()
        return redirect(session.pop("next", None) or url_for("views.index"))
    return render_template(page, positions=POSITIONS)


@bp.route("/team/members/<int:member_id>/profile", methods=["GET", "POST"])
@perm_required("member_profile")
def member_profile(member_id):
    member = Member.query.filter_by(id=member_id, team_id=g.me.team_id, is_guest=False, deleted_at=None).first_or_404()
    if request.method == "POST":
        if not request.form.get("nickname", "").strip() or _bad_profile():
            return render_template("profile.html", positions=POSITIONS, subject=member,
                                   error="이름, 기본 포지션, 나이(10~80세)를 확인해 주세요."), 400
        _update_profile(member)
        db.session.commit()
        flash(f"{member.nickname}님의 프로필을 저장했어요.")
        return redirect(url_for("views.team_page"))
    return render_template("profile.html", positions=POSITIONS, subject=member)


@bp.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
