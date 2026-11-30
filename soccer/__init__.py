import os
from datetime import timedelta
from flask import Flask
from .models import db, Team, Member, auto_migrate

WEEK = "월화수목금토일"


def create_app(config="config.Config"):
    app = Flask(__name__)
    app.config.from_object(config)
    app.config.setdefault("DEV_LOGIN", os.getenv("DEV_LOGIN") == "1")
    app.permanent_session_lifetime = timedelta(days=90)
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
        db.session.commit()

    from . import auth, views
    app.register_blueprint(auth.bp)
    app.register_blueprint(views.bp)

    @app.template_filter("kdate")
    def kdate(d):
        return f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]}) {d:%H:%M}"

    @app.template_filter("kday")
    def kday(d):
        return f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]})"

    @app.template_filter("ktime")
    def ktime(d):
        h = d.hour
        return f"{'오전' if h < 12 else '오후'} {h if h <= 12 else h - 12}:{d:%M}"

    @app.context_processor
    def ctx():
        from datetime import datetime
        from .models import Match
        # 하단 탭용: 다가오는 경기(없으면 최근 경기)
        nav_m = (Match.query.filter(Match.date_time >= datetime.now().replace(hour=0, minute=0))
                 .order_by(Match.date_time).first()
                 or Match.query.order_by(Match.date_time.desc()).first())
        return {"nav_m": nav_m, "kakao_js_key": app.config["KAKAO_JS_KEY"], "team": Team.query.first()}

    @app.get("/health")
    def health():
        return {"ok": True}

    return app
