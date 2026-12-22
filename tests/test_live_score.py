"""팀원 화면 실시간 점수: 경기 중 점수 표시와 /m/<id>/live 자동 갱신."""
from datetime import datetime

import pytest

from config import TestConfig
from soccer import create_app, models, views
from soccer.models import db, Match, Member, Team

NOW = datetime(2026, 12, 27, 9, 5)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(models, "match_now", lambda: NOW)
    monkeypatch.setattr(views, "match_now", lambda: NOW)
    app = create_app(TestConfig)
    app.config["DEV_LOGIN"] = True
    with app.app_context():
        team = Team.query.first()
        other = Team(name="다른팀")
        db.session.add(other)
        db.session.flush()
        db.session.add_all([
            Member(team_id=team.id, kakao_id="1", nickname="구단주", position="MF", age=30, role="owner"),
            Member(team_id=team.id, kakao_id="2", nickname="팀원", position="DF", age=30),
            Member(team_id=other.id, kakao_id="3", nickname="남", position="DF", age=30),
            Match(team_id=team.id, date_time=NOW.replace(hour=8, minute=0), place="구장", status="assigned"),
            Match(team_id=team.id, date_time=NOW.replace(hour=20, minute=0), place="구장", status="assigned"),
        ])
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def _client(app, mid):
    c = app.test_client()
    c.get(f"/auth/dev/{mid}")
    return c


def test_member_sees_live_score_and_operator_keeps_own_controls(app):
    owner, player = _client(app, 1), _client(app, 2)
    owner.post("/m/1/goal", data={"kind": "goal", "quarter": 1, "scorer_id": 2, "assist_id": 1})
    page = player.get("/m/1/record").get_data(as_text=True)
    assert 'class="hero-score"' in page and "결과 입력 대기" not in page
    assert "3쿼터 · 점수가 자동으로 바뀌어요" in page and 'data-live-url="/m/1/live"' in page
    assert "<b data-live-seg>1:0</b>" in player.get("/m/1?vote=1").get_data(as_text=True)
    page = owner.get("/m/1/record").get_data(as_text=True)
    assert "data-live-url" not in page and "data-live-note" not in page


def test_live_reports_changes_only(app):
    owner, player = _client(app, 1), _client(app, 2)
    first = player.get("/m/1/live").get_json()
    assert first["score"] == [0, 0] and first["wait"] == 10
    assert player.get(f"/m/1/live?v={first['v']}").get_json() == {"v": first["v"], "wait": 10}
    owner.post("/m/1/goal", data={"kind": "goal", "quarter": 3, "scorer_id": 2, "assist_id": 1})
    owner.post("/m/1/goal", data={"kind": "own_goal", "quarter": 3, "scorer_id": 2})
    response = player.get(f"/m/1/live?v={first['v']}")
    state = response.get_json()
    assert response.headers["Cache-Control"] == "no-store"
    assert state["score"] == [1, 1] and [g["title"] for g in state["goals"]] == ["팀원 골!", "자책골"]
    assert state["goals"][0]["sub"] == "도움 구단주"
    assert "골 1 · 도움 1 · 실점 1" in state["summary"]
    assert "/delete" not in state["timeline"] and "3Q · 지금" in state["timeline"]
    owner.post(f"/m/1/goal/{state['ids'][0]}/delete")
    assert player.get(f"/m/1/live?v={state['v']}").get_json()["score"] == [0, 1]


def test_live_before_kickoff_and_after_finish(app):
    owner, player = _client(app, 1), _client(app, 2)
    before = player.get("/m/2/live").get_json()
    assert before["quarter"] is None and before["wait"] == 600
    assert "결과 입력 대기" in player.get("/m/2/record").get_data(as_text=True)
    owner.post("/m/1/finish")
    done = player.get("/m/1/live").get_json()
    assert done["quarter"] is None and done["wait"] == 0
    assert "data-live-url" not in player.get("/m/1/record").get_data(as_text=True)


def test_live_access(app):
    assert _client(app, 3).get("/m/1/live").status_code == 404
    guest = app.test_client()
    assert guest.get("/m/1/live").status_code == 401
    with guest.session_transaction() as s:
        assert "next" not in s
