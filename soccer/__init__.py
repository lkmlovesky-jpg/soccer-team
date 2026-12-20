import hashlib
import hmac
import os
from datetime import timedelta
from urllib.parse import urlsplit
from flask import Flask, abort, g, jsonify, request, url_for
from .card import mvp_vote_image, share_version
from .models import db, Team, Member, auto_migrate, import_dues_history
from .themes import COLOR_PRESETS, THEMES, theme_font, theme_meta_color
from .emblem import svg as emblem_svg, preview as emblem_preview
from .emblem import BAEKHO, BAEKHO_CLASSIC, BAEKHO_PURPLE, ink as emblem_ink

WEEK = "월화수목금토일"


def share_signature(mid):
    from flask import current_app
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, f"share-image:{int(mid)}".encode(), hashlib.sha256).hexdigest()[:20]


def create_app(config="config.Config"):
    app = Flask(__name__)
    app.jinja_env.globals["share_version"] = share_version
    app.jinja_env.globals["mvp_vote_image"] = mvp_vote_image

    def mvp_vote_url(match, **kw):
        """MOM 투표 링크 썸네일 주소: 팀 테마가 있으면 테마 색으로 그린 카드, 아니면 기본 그림."""
        from hashlib import sha256
        from .card import EMBLEM_VERSION, team_share_theme
        team = db.session.get(Team, match.team_id)
        theme = team_share_theme(team)
        if theme:
            v = sha256(repr((theme, match.date_time, match.opponent, team.name, team.mascot, team.crest_v, EMBLEM_VERSION, "mom5")).encode()).hexdigest()[:12]
            return url_for("views.mvp_vote_card", mid=match.id, v=v, **kw)
        return url_for("static", filename=mvp_vote_image(match), v="mom", **kw)
    app.jinja_env.globals["mvp_vote_url"] = mvp_vote_url
    app.config.from_object(config)
    app.config.setdefault("DEV_LOGIN", os.getenv("DEV_LOGIN") == "1")
    app.permanent_session_lifetime = timedelta(days=90)
    if not app.config.get("SECRET_KEY"):
        local = app.config["DEV_LOGIN"] or app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite")
        if not local:
            raise RuntimeError("SECRET_KEY 환경 변수를 설정해 주세요.")
        app.config["SECRET_KEY"] = "dev"
    db.init_app(app)
    with app.app_context():
        db.create_all()
        auto_migrate()
        if not Team.query.first():
            db.session.add(Team(name=os.getenv("TEAM_NAME", "우리팀")))
        Member.query.filter_by(role="admin").update({"role": "owner"})  # 구버전 호환
        # 구단주가 없으면 가장 먼저 가입한 팀원을 구단주로
        if not Member.query.filter_by(role="owner").first():
            first = Member.query.filter_by(is_guest=False).order_by(Member.id).first()
            if first:
                first.role = "owner"
        import_dues_history()
        db.session.commit()

    from . import auth, views, polls
    app.register_blueprint(auth.bp)
    app.register_blueprint(views.bp)
    app.register_blueprint(polls.bp)

    @app.before_request
    def same_origin_only():
        """CSRF 방어: 다른 사이트에서 보낸 POST 등은 거절."""
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return
        source = request.headers.get("Origin") or request.headers.get("Referer")
        if source and urlsplit(source).netloc != request.host:
            abort(403)

    @app.url_defaults
    def sign_share_images(endpoint, values):
        """공유 이미지 주소에 서명을 붙여 경기 번호만 바꿔서는 열리지 않게 함."""
        if endpoint in ("views.match_card", "views.mvp_card", "views.mvp_vote_card") and "mid" in values:
            values.setdefault("s", share_signature(values["mid"]))

    @app.template_filter("kdate")
    def kdate(d):
        return f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]}) {d:%H:%M}"

    @app.template_filter("kday")
    def kday(d):
        return f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]})"

    @app.template_filter("short_holiday")
    def short_holiday(name):
        """달력 칸에 들어가게 공휴일 이름을 줄임 (전체 이름은 title·aria-label에)."""
        if name.endswith("대체 휴일"):
            return "대체휴일"
        for full, short in (("기독탄신일", "성탄절"), ("신정연휴", "신정"), ("부처님오신날", "부처님"),
                            ("설날 ", "설 연휴"), ("추석 ", "추석 연휴"), ("지방선거일", "선거일")):
            if name.startswith(full):
                return short
        return name

    @app.template_filter("ktime")
    def ktime(d):
        return f"{d:%H:%M}"

    @app.context_processor
    def ctx():
        from .models import Match, match_now
        # 하단 탭용: 다가오는 경기(없으면 최근 경기)
        team = db.session.get(Team, g.me.team_id) if g.get("me") else Team.query.first()
        nav_m = None
        today_match = None
        next_vote_match = None
        today_vote_match = None
        vote_today = None
        if team and g.get("me"):
            matches = Match.query.filter_by(team_id=team.id)
            today = match_now().replace(hour=0, minute=0, second=0, microsecond=0)
            vote_today = today.date()
            active = matches.filter(Match.cancelled.is_(False), Match.status != "done")
            next_vote_match = active.filter(Match.date_time >= today + timedelta(days=1)) \
                .order_by(Match.date_time, Match.id).first()
            today_vote_match = active.filter(Match.date_time >= today, Match.date_time < today + timedelta(days=1)) \
                .order_by(Match.date_time, Match.id).first()
            nav_m = today_vote_match or next_vote_match or matches.order_by(Match.date_time.desc()).first()
            today_match = matches.filter(Match.cancelled.is_(False), Match.status != "done", Match.date_time >= today,
                                         Match.date_time < today + timedelta(days=1)).order_by(Match.date_time, Match.id).first()
            if not (today_match and today_match.date_time <= match_now()):
                today_match = matches.filter(Match.cancelled.is_(False), Match.status == "done", Match.wrapped.is_(False),
                                             Match.date_time >= today - timedelta(days=3)) \
                    .order_by(Match.date_time.desc(), Match.id.desc()).first()
        pending_mom, pending_mom_candidates = None, []
        if team and g.get("me") and not g.me.is_guest:
            from .models import Attendance, MvpVote
            recent = Match.query.join(Attendance, (Attendance.match_id == Match.id) & (Attendance.member_id == g.me.id)) \
                .filter(Match.team_id == team.id, Match.status == "done", Match.cancelled.is_(False),
                        Attendance.vote == "attend", Match.date_time >= match_now() - timedelta(days=14)) \
                .order_by(Match.date_time.desc()).limit(3).all()
            for rm in recent:
                if rm.mvp_open() and not MvpVote.query.filter_by(match_id=rm.id, voter_id=g.me.id).first():
                    pending_mom = rm
                    break
            if pending_mom:
                pending_mom_candidates = Member.query.join(Attendance, Attendance.member_id == Member.id) \
                    .filter(Attendance.match_id == pending_mom.id, Attendance.vote == "attend", Member.id != g.me.id) \
                    .order_by(Member.nickname).all()
        join_requests = []
        if team and g.get("me") and g.me.can("schedule"):
            join_requests = Member.query.filter_by(team_id=team.id, pending=True, deleted_at=None) \
                .order_by(Member.id).all()
        return {"join_requests": join_requests, "nav_m": nav_m, "next_vote_match": next_vote_match,
                "today_vote_match": today_vote_match, "vote_today": vote_today, "today_match": today_match,
                "match_started": lambda x: bool(x) and not x.cancelled and (x.status == "done" or x.date_time <= match_now()), "pending_mom": pending_mom, "pending_mom_candidates": pending_mom_candidates,
                "kakao_js_key": app.config["KAKAO_JS_KEY"], "team": team,
                "THEMES": THEMES, "emblem": emblem_svg, "emblem_preview": emblem_preview, "BAEKHO": BAEKHO, "BAEKHO_CLASSIC": BAEKHO_CLASSIC, "BAEKHO_PURPLE": BAEKHO_PURPLE, "emblem_ink": emblem_ink, "COLOR_PRESETS": COLOR_PRESETS, "theme_color": theme_meta_color(team), "theme_font": theme_font(team)}

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/static/app.webmanifest")
    def web_manifest():
        team = Team.query.first()
        name = team.name
        start_url = url_for("views.index")
        response = jsonify(
            name=name, short_name=name, lang="ko", start_url=start_url, scope=start_url,
            theme_color=theme_meta_color(team), background_color="#f3f6f2",
            icons=[dict(src=url_for("static", filename=f"icon-{size}.png"), sizes=f"{size}x{size}",
                        type="image/png", purpose="any maskable") for size in (192, 512)],
        )
        response.mimetype = "application/manifest+json"
        response.headers["Cache-Control"] = "no-cache"
        return response

    return app
