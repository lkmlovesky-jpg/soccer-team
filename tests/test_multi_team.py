"""여러 팀: 팀 만들기, 초대 링크, 미리 투표, 팀 바꾸기, 팀 사이 격리."""
import re
from datetime import datetime, timedelta

import pytest

from config import TestConfig
from soccer import create_app
from soccer.models import db, Attendance, Match, Member, Team
from soccer.themes import _white_contrast, KIT_COLORS, team_colors
from tests.test_security import _client, _kakao_login


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        a = Team.query.first()
        a.name = "백호"
        db.session.add(Member(team_id=a.id, kakao_id="1", nickname="구단주", position="MF", age=30, role="owner"))
        db.session.add(Match(team_id=a.id, date_time=datetime.now() + timedelta(days=2), place="백호구장"))
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def code(app, team_id=1):
    with app.app_context():
        return db.session.get(Team, team_id).invite_code


def text(r):
    return r.get_data(as_text=True)


def join(app, kid, team_id=1):
    c = app.test_client()
    c.get(f"/j/{code(app, team_id)}/kakao")
    _kakao_login(c, kid)
    return c


def new_team(app, kid=50, name="새벽 FC", c1="#1d2d63", c2="#d63a3a"):
    c = app.test_client()
    assert _kakao_login(c, kid).location.endswith("/team/new")
    r = c.post("/team/new", data={"name": name, "color1": c1, "color2": c2})
    assert r.status_code == 302
    c.post("/profile", data={"nickname": "운영자", "position": "DF"})
    return c


def test_first_login_creates_team_not_joins_first(app):
    c = app.test_client()
    r = _kakao_login(c, 50)
    assert r.location.endswith("/team/new")
    assert "팀 만들기" in text(c.get("/team/new"))
    assert c.get("/calendar").location.endswith("/team/new")
    assert c.post("/team/new", data={"name": " ", "color1": "#111111", "color2": "#ffffff"}).status_code == 400
    assert c.post("/team/new", data={"name": "새벽 FC", "color1": "red", "color2": "#ffffff"}).status_code == 400
    c.post("/team/new", data={"name": "새벽  FC", "color1": "#111111", "color2": "#ffffff"})
    assert "이름과 포지션만" in text(c.get("/profile"))
    r = c.post("/profile", data={"nickname": "운영자", "position": "DF"})  # 나이 없이 저장
    assert r.status_code == 302
    home = text(c.get("/calendar"))
    assert "첫 경기 만들기" in home and "팀원 초대" in home and "백호구장" not in home
    with app.app_context():
        x = Member.query.filter_by(kakao_id="50").one()
        t = db.session.get(Team, x.team_id)
        assert (x.role, x.is_active, x.pending, x.age) == ("owner", True, False, None)
        assert (t.name, t.color1, t.mascot, t.target_attendance) == ("새벽 FC", "#111111", "lt", 16)


def test_invite_page_card_and_renew(app):
    c = app.test_client()
    old = code(app)
    r = c.get(f"/j/{old}")
    assert r.status_code == 200 and "백호에 초대합니다" in text(r) and "백호구장" in text(r)
    img = c.get(f"/j/{old}/card.png")
    assert img.status_code == 200 and img.mimetype == "image/png"
    join(app, 60)
    with app.app_context():
        x = Member.query.filter_by(kakao_id="60").one()
        x.pending, x.is_active, x.age, mid = False, True, 20, x.id
        db.session.commit()
    assert _client(app, mid).post("/team/invite/renew").status_code == 403
    _client(app, 1).post("/team/invite/renew")
    assert code(app) != old
    assert c.get(f"/j/{old}").status_code == 404 and "새 링크가 필요해요" in text(c.get(f"/j/{old}"))
    assert c.get(f"/j/{old}/card.png").status_code == 404


def test_prevote_is_applied_on_approval(app):
    c = join(app, 60)
    c.post("/profile", data={"nickname": "민수", "position": "FW"})
    assert "가입 신청을 보냈어요" in text(c.get("/"))
    assert c.post("/pending/vote", data={"match_id": 1, "schedule_revision": 0, "vote": "attend"}).status_code == 302
    assert c.get("/pending/status").json == {"pending": True}
    with app.app_context():
        assert Attendance.query.count() == 0
    boss = _client(app, 1)
    assert "일 참석" in text(boss.get("/team"))
    d = join(app, 61)
    d.post("/profile", data={"nickname": "철수", "position": "GK"})
    with app.app_context():
        ids = [x.id for x in Member.query.filter_by(pending=True)]
    boss.post("/team/approvals", data={"member_id": ids})
    assert c.get("/pending/status").json == {"pending": False}
    with app.app_context():
        assert Member.query.filter_by(pending=True).count() == 0
        a = Attendance.query.one()
        assert a.vote == "attend" and a.member.nickname == "민수"


def test_prevote_dropped_when_schedule_changed(app):
    c = join(app, 60)
    c.post("/profile", data={"nickname": "민수", "position": "FW"})
    c.post("/pending/vote", data={"match_id": 1, "schedule_revision": 0, "vote": "attend"})
    with app.app_context():
        db.session.get(Match, 1).schedule_revision = 1
        db.session.commit()
        mid = Member.query.filter_by(kakao_id="60").one().id
    _client(app, 1).post(f"/team/members/{mid}/approval", data={"action": "approve"})
    with app.app_context():
        assert db.session.get(Member, mid).is_active and Attendance.query.count() == 0


def test_rejected_member_is_told(app):
    c = join(app, 60)
    c.post("/profile", data={"nickname": "민수", "position": "FW"})
    c.get("/")
    with app.app_context():
        mid = Member.query.filter_by(kakao_id="60").one().id
    _client(app, 1).post(f"/team/members/{mid}/approval", data={"action": "reject"})
    assert "승인되지 않았어요" in text(c.get("/", follow_redirects=True))


def test_one_person_two_teams_and_switch(app):
    c = new_team(app)
    r = c.get(f"/j/{code(app)}")
    assert "가입 신청하기" in text(r) and "새벽 FC 프로필 그대로" in text(r)
    c.post(f"/j/{code(app)}")
    c.post(f"/j/{code(app)}")  # 두 번 눌러도 한 줄
    assert "가입 신청을 보냈어요" in text(c.get("/calendar"))
    with app.app_context():
        rows = {x.team_id: x.id for x in Member.query.filter_by(kakao_id="50")}
        assert Member.query.filter_by(kakao_id="50").count() == 2
    _client(app, 1).post(f"/team/members/{rows[1]}/approval", data={"action": "approve"})
    home = text(c.get("/calendar"))
    assert "백호구장" in home and "내 팀" in home
    c.post(f"/team/switch/{rows[2]}")
    assert "백호구장" not in text(c.get("/calendar"))
    assert c.post("/team/switch/1").status_code == 404  # 남의 줄로는 못 바꿈
    assert c.get("/m/1").status_code == 200  # 내 다른 팀 경기 링크는 그 팀으로 열림
    assert "백호구장" in text(c.get("/calendar"))


def test_removed_member_loses_access(app):
    c = join(app, 60)
    c.post("/profile", data={"nickname": "민수", "position": "FW"})
    with app.app_context():
        x = Member.query.filter_by(kakao_id="60").one()
        x.pending, x.is_active = False, False
        db.session.commit()
    assert c.get("/calendar").status_code == 302 and "백호구장" not in text(c.get("/calendar", follow_redirects=True))
    assert "나간 계정" in text(c.get(f"/j/{code(app)}"))
    c.post(f"/j/{code(app)}")
    with app.app_context():
        assert not Member.query.filter_by(kakao_id="60").one().pending


def test_vote_link_still_joins_that_team(app):
    new_team(app)
    with app.app_context():
        db.session.add(Match(team_id=2, date_time=datetime.now() + timedelta(days=3), place="새벽구장"))
        db.session.commit()
    c = app.test_client()
    c.get("/m/2")
    _kakao_login(c, 70)
    with app.app_context():
        x = Member.query.filter_by(kakao_id="70").one()
        assert x.team_id == 2 and x.pending


def test_other_team_cannot_touch_anything(app):
    """새 팀 구단주가 첫 팀의 경기·팀원 번호로 모든 주소를 눌러도 바뀌거나 보이는 게 없음."""
    c = new_team(app)
    member = join(app, 60)
    member.post("/profile", data={"nickname": "비밀이름", "position": "FW"})

    def snap():
        with app.app_context():
            return [[tuple(getattr(r, k.name) for k in M.__table__.columns)
                     for r in M.query.filter_by(team_id=1).order_by(M.id)] for M in (Match, Member)] + [Attendance.query.count()]
    before = snap()
    tried = 0
    for rule in app.url_map.iter_rules():
        if not {"mid", "member_id", "match_id"} & rule.arguments or rule.endpoint.startswith(("static", "auth.dev")):
            continue
        for ident in (1, 2, 3):
            url = re.sub(r"<[^>]*>", str(ident), rule.rule)
            for method in rule.methods & {"GET", "POST"}:
                with app.app_context():
                    own = Member.query.filter_by(team_id=2).one().id
                if ident == own and "member_id" in rule.arguments:
                    continue
                r = c.open(url, method=method, data={"action": "approve", "vote": "attend", "schedule_revision": 0,
                                                    "nickname": "x", "position": "DF", "role": "owner"})
                tried += 1
                assert "백호구장" not in text(r) if "image" not in r.mimetype else False, url
                assert "비밀이름" not in text(r), url
    assert tried > 40 and snap() == before
    for page in ("/calendar", "/team", "/records", "/polls"):
        body = text(c.get(page, follow_redirects=True))
        assert "비밀이름" not in body and "백호구장" not in body


def test_manifest_uses_my_team(app):
    assert app.test_client().get("/static/app.webmanifest").json["name"] == "축구클럽매니저"
    assert _client(app, 1).get("/static/app.webmanifest").json["name"] == "백호"


def test_every_kit_colour_keeps_white_text_readable():
    for a, _ in KIT_COLORS:
        for b, _ in KIT_COLORS:
            base, _sub = team_colors(type("T", (), {"color1": a, "color2": b}))
            assert _white_contrast(base) >= 4.5, (a, b)
