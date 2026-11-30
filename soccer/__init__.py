import os
from datetime import timedelta
from flask import Flask
from .models import db, Team

WEEK = "월화수목금토일"


def create_app(config="config.Config"):
    app = Flask(__name__)
    app.config.from_object(config)
    app.config.setdefault("DEV_LOGIN", os.getenv("DEV_LOGIN") == "1")
    app.permanent_session_lifetime = timedelta(days=90)
    db.init_app(app)
    with app.app_context():
        db.create_all()
        if not Team.query.first():
            db.session.add(Team(name=os.getenv("TEAM_NAME", "우리팀")))
            db.session.commit()

    from . import auth, views
    app.register_blueprint(auth.bp)
    app.register_blueprint(views.bp)

    @app.template_filter("kdate")
    def kdate(d):
        return f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]}) {d:%H:%M}"

    @app.context_processor
    def ctx():
        return {"kakao_js_key": app.config["KAKAO_JS_KEY"], "team": Team.query.first()}

    @app.get("/health")
    def health():
        return {"ok": True}

    return app
