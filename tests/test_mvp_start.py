"""경기 종료 = 결과만 확정, MOM 투표는 운영자가 따로 연다."""
from datetime import timedelta

import pytest

from config import TestConfig
from soccer import create_app, share_signature
from soccer.models import db, Attendance, Match, Member, Team, match_now


@pytest.fixture
def app():
    app = create_app(TestConfig)
    app.config["DEV_LOGIN"] = True
    with app.app_context():
        team = Team.query.first()
        owner = Member(team_id=team.id, kakao_id="1", nickname="구단주", position="MF", age=30, role="owner")
        player = Member(team_id=team.id, kakao_id="2", nickname="팀원", position="DF", age=30)
        m = Match(team_id=team.id, date_time=match_now() - timedelta(hours=2), place="구장")
        db.session.add_all([owner, player, m])
        db.session.flush()
        Attendance.cast(m.id, owner.id, "attend")
        Attendance.cast(m.id, player.id, "attend")
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def _client(app, mid):
    c = app.test_client()
    c.get(f"/auth/dev/{mid}")
    return c


def test_finish_shares_result_before_mvp_vote(app):
    owner, player = _client(app, 1), _client(app, 2)
    r = owner.post("/m/1/finish")
    assert r.status_code == 302 and r.headers["Location"].endswith("#result-share")
    with app.app_context():
        m = db.session.get(Match, 1)
        assert m.mvp_state == "ready" and not m.mvp_open()

    page = owner.get("/m/1/record").get_data(as_text=True)
    assert "MOM 투표 열기" in page and "경기 결과 공유" in page and "참가 명단 공유" in page
    assert "전체 공유" not in page and "카카오톡으로 MOM 투표 공유" not in page
    assert "운영진이 투표를 열면" in player.get("/m/1/record").get_data(as_text=True)

    player.post("/m/1/mvp", data={"candidate_id": 1})
    with app.app_context():
        from soccer.models import MvpVote
        assert MvpVote.query.count() == 0  # 열기 전에는 투표 안 됨

    with app.app_context():
        sig = share_signature(1)
    assert owner.get(f"/m/1/mvp.png?recap=1&s={sig}").status_code == 200


def test_start_opens_vote_and_result_share_stays(app):
    owner, player = _client(app, 1), _client(app, 2)
    owner.post("/m/1/finish")
    assert player.post("/m/1/mvp/start").status_code == 403  # 팀원은 못 엶
    r = owner.post("/m/1/mvp/start")
    assert r.headers["Location"].endswith("#share")
    with app.app_context():
        m = db.session.get(Match, 1)
        assert m.mvp_state is None and m.mvp_open()

    page = owner.get("/m/1/record").get_data(as_text=True)
    assert "카카오톡으로 MOM 투표 공유" in page and "경기 결과 공유" in page
    with app.app_context():
        sig = share_signature(1)
    assert owner.get(f"/m/1/mvp.png?recap=1&s={sig}").status_code == 200
    assert owner.get(f"/m/1/mvp.png?roster=1&s={sig}").status_code == 200
    assert owner.get(f"/m/1/mvp.png?podium=1&s={sig}").status_code == 404  # MOM 결과는 마감 뒤에만


def test_start_after_match_day_stays_open_until_closed(app):
    owner = _client(app, 1)
    with app.app_context():
        m = db.session.get(Match, 1)
        m.date_time = match_now() - timedelta(days=2)
        db.session.commit()
    owner.post("/m/1/finish")
    owner.post("/m/1/mvp/start")
    with app.app_context():
        m = db.session.get(Match, 1)
        assert m.mvp_state == "open" and m.mvp_open()


def test_mom_headline_rotates_per_match():
    from types import SimpleNamespace
    from soccer.card import MOM_HEADLINES, mom_headline
    assert len(MOM_HEADLINES) == 30
    seen = {mom_headline(SimpleNamespace(id=i)) for i in range(30)}
    assert len(seen) == 30
    assert mom_headline(SimpleNamespace(id=3)) == mom_headline(SimpleNamespace(id=3))


def test_mom_pin_on_vote_tab_until_voted(app):
    owner, player = _client(app, 1), _client(app, 2)
    with app.app_context():
        team = Team.query.first()
        nxt = Match(team_id=team.id, date_time=match_now() + timedelta(days=3), place="다음 구장")
        db.session.add(nxt)
        db.session.commit()
        nid = nxt.id
    owner.post("/m/1/finish")
    assert "mom-pin" not in player.get(f"/m/{nid}").get_data(as_text=True)  # 아직 투표 안 열림
    owner.post("/m/1/mvp/start")
    assert "mom-pin" in player.get(f"/m/{nid}").get_data(as_text=True)
    assert "mom-pin" not in player.get("/records").get_data(as_text=True)  # 투표 탭에서만
    page = player.get(f"/m/{nid}").get_data(as_text=True)
    assert 'id="mom-pin-sheet"' in page and 'value="1"' in page
    r = player.post("/m/1/mvp", data={"candidate_id": 1, "back": f"/m/{nid}"})
    assert r.headers["Location"].endswith(f"/m/{nid}")
    assert "mom-pin" not in player.get(f"/m/{nid}").get_data(as_text=True)
    assert player.post("/m/1/mvp", data={"candidate_id": 1, "back": "//evil.example"}).headers["Location"].endswith("#mvp")


def test_mom_pin_hidden_after_vote_closed(app):
    owner, player = _client(app, 1), _client(app, 2)
    owner.post("/m/1/finish")
    owner.post("/m/1/mvp/start")
    owner.post("/m/1/mvp/close")
    with app.app_context():
        assert db.session.get(Match, 1).mvp_state == "closed"
    with app.app_context():
        team = Team.query.first()
        nxt = Match(team_id=team.id, date_time=match_now() + timedelta(days=3), place="다음 구장")
        db.session.add(nxt)
        db.session.commit()
        nid = nxt.id
    assert "mom-pin" not in player.get(f"/m/{nid}").get_data(as_text=True)


def test_records_card_shows_mom_after_close(app):
    from soccer.models import MvpVote
    owner, player = _client(app, 1), _client(app, 2)
    owner.post("/m/1/finish")
    owner.post("/m/1/mvp/start")
    player.post("/m/1/mvp", data={"candidate_id": 1})
    assert "MOM 구단주" not in owner.get("/records").get_data(as_text=True)  # 투표 중엔 안 보임
    owner.post("/m/1/mvp/close")
    assert "MOM 구단주" in owner.get("/records").get_data(as_text=True)
