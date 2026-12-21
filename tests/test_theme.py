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


def test_share_cards_follow_team_theme(app):
    from datetime import datetime, timedelta
    from soccer import card
    from soccer.models import Match
    with app.app_context():
        t = Team.query.first()
        m = Match(team_id=t.id, date_time=datetime.now() + timedelta(days=3), place="구장", status="open", max_attend=20)
        db.session.add(m); db.session.commit()
        base_png, base_ver, base_variant = card.render(m, t.name, 5, palette=card.team_match_palette(t)), \
            card.share_version(m, t.name), card.mvp_card_variant(m)
        assert isinstance(base_variant, int)
        t.skin = "k"; db.session.commit()
        assert card.render(m, t.name, 5, palette=card.team_match_palette(t)) != base_png
        assert card.share_version(m, t.name) != base_ver
        assert card.mvp_card_variant(m) == card.THEME_SHARE["k"]
        assert card.mvp_vote_image(m).startswith("mvp-vote/")
        t.skin, t.color1, t.color2 = "c", "#ffffff", "#111111"; db.session.commit()
        assert card.team_match_palette(t).text == "#141414"  # 밝은 주색이면 글자는 어둡게


def test_mvp_vote_thumbnail_follows_theme(app):
    from datetime import datetime
    from soccer.models import Match
    with app.app_context():
        t = Team.query.first()
        m = Match(team_id=t.id, date_time=datetime(2026, 12, 19, 10), place="구장", status="done", max_attend=20)
        db.session.add(m); db.session.commit(); mid = m.id
        from soccer import share_signature
        sig = share_signature(mid)
    c = login(app, "1")
    assert c.get(f"/m/{mid}/mvp-vote.png").status_code == 404  # 서명 없는 주소는 열리지 않음
    assert c.get(f"/m/{mid}/mvp-vote.png?s={sig}").status_code == 302  # 기본 테마는 기존 그림
    c.post("/team/theme", data={"skin": "l"})
    r = c.get(f"/m/{mid}/mvp-vote.png?s={sig}")
    assert r.status_code == 200 and r.mimetype == "image/png"


def test_coach_can_change_theme_but_treasurer_cannot(app):
    coach = login(app, "3")
    assert "팀 테마" in coach.get("/team").get_data(as_text=True)
    assert coach.post("/team/theme", data={"skin": "l"}).status_code == 302
    treasurer = login(app, "4")
    assert "id=\"team-theme\"" not in treasurer.get("/team").get_data(as_text=True)
    assert treasurer.post("/team/theme", data={"skin": "a"}).status_code == 403


def test_emblem_shape_and_color_are_saved_together(app):
    owner = login(app, "1")
    owner.post("/team/theme", data={"skin": "k", "mascot": "b3", "ecolor": "classic"})
    with app.app_context():
        assert Team.query.first().mascot == "b3c"
    page = owner.get("/team/style").get_data(as_text=True)
    assert 'value="classic" checked' in page and 'value="b3" checked' in page
    owner.post("/team/theme", data={"skin": "k", "mascot": "b3", "ecolor": "theme"})
    with app.app_context():
        assert Team.query.first().mascot == "b3"
    owner.post("/team/theme", data={"skin": "", "mascot": "b4", "ecolor": "purple"})
    with app.app_context():
        assert Team.query.first().mascot == "b4p"
    owner.post("/team/theme", data={"skin": "k", "mascot": "b1", "ecolor": "classic"})
    with app.app_context():
        assert Team.query.first().mascot is None


def test_team_style_one_save_for_image_and_shape(app):
    from io import BytesIO
    from PIL import Image
    owner = login(app, "1")
    assert "팀 꾸미기" in owner.get("/team").get_data(as_text=True)
    page = owner.get("/team/style").get_data(as_text=True)
    assert "data-tk-save" in page and 'data-tk-tab="e"' in page
    buf = BytesIO(); Image.new("RGBA", (40, 40), (200, 0, 0, 255)).save(buf, "PNG"); buf.seek(0)
    r = owner.post("/team/theme", data={"skin": "a", "mascot": "b2", "ecolor": "theme", "crest": (buf, "c.png")},
                   content_type="multipart/form-data")
    assert r.status_code == 302 and r.headers["Location"].endswith("/team/style")
    with app.app_context():
        t = Team.query.first(); assert t.crest_v and t.skin == "a"
    owner.post("/team/theme", data={"skin": "a", "mascot": "crest", "ecolor": "theme"})
    with app.app_context():
        assert Team.query.first().crest_v
    owner.post("/team/theme", data={"skin": "a", "mascot": "b5", "ecolor": "theme"})
    with app.app_context():
        t = Team.query.first(); assert t.crest_v is None and t.mascot == "b5"
