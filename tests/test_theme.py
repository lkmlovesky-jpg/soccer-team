import pytest
from config import TestConfig
from soccer import create_app
from soccer.models import db, Member, Team


@pytest.fixture
def app():
    class C(TestConfig):
        DEV_LOGIN = True
    app = create_app(C)
    with app.app_context():
        t = Team.query.first()
        db.session.add_all([Member(team_id=t.id, kakao_id="1", nickname="구단주", position="DF", age=30, role="owner"),
                            Member(team_id=t.id, kakao_id="2", nickname="팀원", position="MF", age=30, role="member")])
        db.session.commit()
    yield app


def login(app, kakao_id):
    c = app.test_client()
    with app.app_context():
        c.get(f"/auth/dev/{Member.query.filter_by(kakao_id=kakao_id).first().id}")
    return c


def test_owner_sets_theme_and_everyone_sees_it(app):
    owner = login(app, "1")
    assert owner.post("/team/theme", data={"skin": "k"}).status_code == 302
    page = login(app, "2").get("/team").get_data(as_text=True)
    assert 'data-skin="k"' in page and "themes.css" in page and 'content="#38003c"' in page


def test_team_color_keeps_only_valid_hex(app):
    owner = login(app, "1")
    owner.post("/team/theme", data={"skin": "c", "color1": "#4B2A83", "color2": "red;}<x>"})
    with app.app_context():
        t = Team.query.first()
        assert (t.skin, t.color1, t.color2) == ("c", "#4b2a83", "#d63a3a")
    assert "--tc1:#4b2a83" in owner.get("/team").get_data(as_text=True)


def test_member_cannot_change_theme_and_unknown_theme_rejected(app):
    assert login(app, "2").post("/team/theme", data={"skin": "a"}).status_code == 403
    assert login(app, "1").post("/team/theme", data={"skin": "zz"}).status_code == 400


def test_default_theme_has_no_skin(app):
    owner = login(app, "1")
    owner.post("/team/theme", data={"skin": "a"})
    owner.post("/team/theme", data={"skin": ""})
    assert "data-skin" not in owner.get("/team").get_data(as_text=True).split("<head>")[0]
