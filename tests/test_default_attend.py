import pytest
from config import TestConfig
from soccer import create_app
from soccer.models import db, Match, Member, Team


@pytest.fixture
def app():
    class C(TestConfig):
        DEV_LOGIN = True
    app = create_app(C)
    with app.app_context():
        t = Team.query.first()
        db.session.add_all([Member(team_id=t.id, kakao_id="1", nickname="구단주", position="DF", age=30, role="owner"),
                            Member(team_id=t.id, kakao_id="2", nickname="팀원", position="MF", age=30, role="member"),
                            Member(team_id=t.id, kakao_id="3", nickname="감독", position="FW", age=30, role="coach"),
                            Member(team_id=t.id, kakao_id="4", nickname="총무", position="FW", age=30, role="treasurer")])
        db.session.commit()
    yield app


def login(app, kakao_id):
    c = app.test_client()
    with app.app_context():
        c.get(f"/auth/dev/{Member.query.filter_by(kakao_id=kakao_id).first().id}")
    return c


def test_new_match_uses_team_attendance_setting(app):
    owner = login(app, "1")
    with app.app_context():
        Team.query.first().target_attendance = 16
        db.session.commit()
    assert 'name="max_attend" type="number" value="16"' in owner.get("/calendar").get_data(as_text=True)
    owner.post("/matches", data={"place": "구장", "date": "2027-01-09", "time": "08:00"})
    with app.app_context():
        assert Match.query.order_by(Match.id.desc()).first().max_attend == 16
