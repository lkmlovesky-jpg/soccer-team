from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
import requests

from config import TestConfig
from soccer import create_app, share_signature
from soccer.models import db, Match, Member, Team


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        team = Team.query.first()
        db.session.add(Member(team_id=team.id, kakao_id="1", nickname="구단주", position="MF", age=30, role="owner"))
        db.session.add(Match(team_id=team.id, date_time=datetime.now() + timedelta(days=1), place="구장"))
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def _start(c):
    c.get("/auth/kakao")
    with c.session_transaction() as s:
        return s["kakao_state"]


class FakeResp:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def test_kakao_cancel_and_bad_state_redirect(app):
    c = app.test_client()
    state = _start(c)
    r = c.get(f"/auth/kakao/callback?error=access_denied&state={state}")
    assert r.status_code == 302 and "/login" in r.location
    _start(c)
    r = c.get("/auth/kakao/callback?code=x&state=forged")
    assert r.status_code == 302 and "/login" in r.location
    r = c.get("/auth/kakao/callback?code=x")  # state 없음
    assert r.status_code == 302


def test_kakao_token_failure_redirects(app):
    c = app.test_client()
    state = _start(c)
    with patch("soccer.auth.requests.post", return_value=FakeResp({"error": "invalid_grant"})):
        r = c.get(f"/auth/kakao/callback?code=x&state={state}")
    assert r.status_code == 302 and "/login" in r.location
    state = _start(c)
    with patch("soccer.auth.requests.post", side_effect=requests.Timeout):
        r = c.get(f"/auth/kakao/callback?code=x&state={state}")
    assert r.status_code == 302


def _kakao_login(c, kid):
    state = _start(c)
    with patch("soccer.auth.requests.post", return_value=FakeResp({"access_token": "t"})), \
            patch("soccer.auth.requests.get", return_value=FakeResp({"id": kid, "kakao_account": {"profile": {"nickname": "새사람"}}})):
        return c.get(f"/auth/kakao/callback?code=x&state={state}")


def test_new_member_waits_for_approval(app):
    c = app.test_client()
    _kakao_login(c, 99)
    with app.app_context():
        new = Member.query.filter_by(kakao_id="99").one()
        assert new.pending and not new.is_active
        new.age = 25
        db.session.commit()
        new_id = new.id
    r = c.get("/")
    assert "가입 신청을 보냈어요" in r.get_data(as_text=True)
    assert c.get("/team").status_code == 200 and "가입 신청을 보냈어요" in c.get("/team").get_data(as_text=True)

    admin = app.test_client()
    with admin.session_transaction() as s:
        s["member_id"] = 1
    assert "가입 신청 1명" in admin.get("/team").get_data(as_text=True)
    admin.post(f"/team/members/{new_id}/approval", data={"action": "approve"})
    with app.app_context():
        new = db.session.get(Member, new_id)
        assert new.is_active and not new.pending
    assert "가입 신청을 보냈어요" not in c.get("/team").get_data(as_text=True)


def test_member_cannot_approve(app):
    with app.app_context():
        team = Team.query.first()
        db.session.add(Member(team_id=team.id, kakao_id="2", nickname="팀원", position="DF", age=30))
        db.session.add(Member(team_id=team.id, kakao_id="3", nickname="대기", position="DF", age=30,
                              pending=True, is_active=False))
        db.session.commit()
    c = app.test_client()
    with c.session_transaction() as s:
        s["member_id"] = 2
    assert c.post("/team/members/3/approval", data={"action": "approve"}).status_code == 403


def test_cross_site_post_blocked(app):
    c = app.test_client()
    with c.session_transaction() as s:
        s["member_id"] = 1
    r = c.post("/m/1/delete", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = c.post("/m/1/delete", headers={"Origin": "http://localhost"})
    assert r.status_code == 302


def test_share_image_needs_signature(app):
    c = app.test_client()
    assert c.get("/m/1/card.png").status_code == 404
    assert c.get("/m/1/card.png?s=wrong").status_code == 404
    with app.app_context():
        sig = share_signature(1)
    r = c.get(f"/m/1/card.png?s={sig}")
    assert r.status_code == 200 and r.mimetype == "image/png"
    with app.test_request_context():
        from flask import url_for
        assert f"s={sig}" in url_for("views.match_card", mid=1)


def test_secret_key_required_outside_local(monkeypatch):
    class Prod(TestConfig):
        SECRET_KEY = ""
        SQLALCHEMY_DATABASE_URI = "postgresql+psycopg://x@localhost/none"
    with pytest.raises(RuntimeError):
        create_app(Prod)
