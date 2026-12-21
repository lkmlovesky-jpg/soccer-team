"""P1-2 가입 신청 배지, P1-7 연회비 금액 설정, P1-8 기록 화면 머리말."""
from datetime import timedelta

import pytest

from config import TestConfig
from soccer import create_app
from soccer.models import db, Match, Member, Team, DuesHistory, match_now


@pytest.fixture
def app():
    app = create_app(TestConfig)
    app.config["DEV_LOGIN"] = True
    with app.app_context():
        team = Team.query.first()
        db.session.add_all([
            Member(team_id=team.id, kakao_id="1", nickname="구단주", position="MF", age=30, role="owner"),
            Member(team_id=team.id, kakao_id="2", nickname="팀원", position="DF", age=30),
            Member(team_id=team.id, kakao_id="3", nickname="신청자", position="DF", age=30, pending=True),
            Match(team_id=team.id, date_time=match_now() - timedelta(days=3), place="구장", status="done"),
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


def test_join_request_badge_on_team_tab(app):
    page = _client(app, 1).get("/records").get_data(as_text=True)
    assert 'class="tab-badge">1<' in page and "join-notice" not in page
    assert "tab-badge" not in _client(app, 2).get("/records").get_data(as_text=True)


def test_annual_dues_amount_setting(app):
    owner, player = _client(app, 1), _client(app, 2)
    y = match_now().year
    assert player.post("/team/dues", data={"action": "annual_amount", "annual_dues": "1", "month": f"{y}-01"}).status_code == 403
    owner.post("/team/dues", data={"action": "annual_amount", "annual_dues": "150000", "year": y, "month": f"{y}-01"})
    page = owner.get(f"/team/dues?view=payments&year={y}").get_data(as_text=True)
    assert "연회비 150,000원" in page and f"{y - 1}년 보기" in page
    owner.post("/team/dues", data={"action": "paid", "member_id": 2, "year": y, "month": f"{y}-01"})
    with app.app_context():
        assert DuesHistory.query.filter_by(member_id=2, kind="payment").one().amount == 150000
        assert db.session.get(Team, 1).annual_dues == 150000


def test_record_header_back_to_records(app):
    page = _client(app, 1).get("/m/1/record?from=records").get_data(as_text=True)
    assert 'aria-label="경기 기록 목록으로"' in page and 'class="record-hero-when"' in page


def test_record_entry_live_bar_and_undo(app):
    from soccer.models import Goal
    owner = _client(app, 1)
    with app.app_context():
        team = Team.query.first()
        live = Match(team_id=team.id, date_time=match_now() - timedelta(minutes=35), place="구장", status="assigned")
        db.session.add(live)
        db.session.commit()
        mid = live.id
    page = owner.get(f"/m/{mid}/record").get_data(as_text=True)
    assert 'id="live-score"' in page and "2Q · 지금" in page  # 35분 → 2쿼터
    assert 'data-open="record-event-2" data-live-add' in page and 'class="card timeline"' in page
    r = owner.post(f"/m/{mid}/goal", data={"kind": "conceded", "quarter": 2})
    assert f"added=" in r.headers["Location"]
    page = owner.get(r.headers["Location"]).get_data(as_text=True)
    assert "data-undo-toast" in page and "2Q 실점 기록했어요" in page
    with app.app_context():
        gid = Goal.query.filter_by(match_id=mid).one().id
    owner.post(f"/m/{mid}/goal/{gid}/delete")
    with app.app_context():
        assert Goal.query.filter_by(match_id=mid, deleted_at=None).count() == 0


def test_absent_inside_match_info_sheet(app):
    from soccer.models import Attendance
    owner = _client(app, 1)
    with app.app_context():
        team = Team.query.first()
        live = Match(team_id=team.id, date_time=match_now() - timedelta(minutes=10), place="구장", status="assigned")
        db.session.add(live)
        db.session.flush()
        Attendance.cast(live.id, 1, "attend")
        Attendance.cast(live.id, 2, "attend")
        db.session.commit()
        mid = live.id
    page = owner.get(f"/m/{mid}/record").get_data(as_text=True)
    assert 'class="form absent-edit"' in page and "당일 불참 처리</a>" not in page
    r = owner.post(f"/m/{mid}/attendance/absent", data={"member_id": 2, "source": "record", "schedule_revision": 0})
    assert r.headers["Location"].endswith(f"/m/{mid}/record")
    with app.app_context():
        assert db.session.get(Attendance, (mid, 2)).vote == "absent"


def test_add_record_from_all_tab_with_quarter_switch(app):
    c = _client(app, 1)
    c.post("/m/1/goal", data={"kind": "conceded", "quarter": "3"})
    page = c.get("/m/1/record").get_data(as_text=True)
    # 끝난 경기는 '전체' 탭이 기본이어도 기록 추가가 보이고, 마지막 기록 쿼터(3Q) 창을 연다
    assert 'id="record-add-event" data-open="record-event-3"' in page
    assert "전체 기록" in page
    # 기록 창 안에서 쿼터를 바꿀 수 있다
    assert page.count('class="qswitch"') == 4 and 'data-switch-q="4"' in page


def test_match_tab_moves_to_match_page_after_kickoff(app):
    c = _client(app, 1)
    # 이미 시작(종료)한 경기의 투표 주소는 경기 진행 화면으로
    r = c.get("/m/1")
    assert r.status_code == 302 and r.headers["Location"].endswith("/m/1/record")
    assert c.get("/m/1?vote=1").status_code == 200
    page = c.get("/m/1/record").get_data(as_text=True)
    assert 'aria-label="일정으로"' in page and "경기</a>" in page and "투표</a>" not in page


def test_wrap_match_moves_it_to_records(app):
    c = _client(app, 1)
    with app.app_context():
        m = db.session.get(Match, 1)
        m.date_time = match_now() - timedelta(hours=3)
        db.session.commit()
    page = c.get("/m/1/record").get_data(as_text=True)
    assert "경기 마무리 · 기록으로 보내기" in page
    assert 'href="/m/1/record"' in page  # 경기 탭이 마무리 전 경기를 가리킴
    r = c.post("/m/1/wrap")
    assert r.status_code == 302 and r.headers["Location"].endswith("/records")
    page = c.get("/m/1/record").get_data(as_text=True)
    assert "경기 마무리 · 기록으로 보내기" not in page and 'href="/m/1/record"' not in page.split('<nav class="tabs"')[1]
    assert _client(app, 2).post("/m/1/wrap").status_code in (302, 403)


def test_records_list_match_keeps_record_tab(app):
    c = _client(app, 1)
    page = c.get("/m/1/record?from=records").get_data(as_text=True)
    nav = page.split('<nav class="tabs"')[1]
    assert 'class="on" aria-current="page"><b aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 20V9' in nav
    assert 'href="/m/1?vote=1&amp;from=records"' in page
    info = c.get("/m/1?vote=1&from=records").get_data(as_text=True).split('<nav class="tabs"')[1]
    assert 'class="on" aria-current="page"><b aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 20V9' in info
    # 마무리한 경기는 그냥 열어도 기록 탭
    c.post("/m/1/wrap")
    nav = c.get("/m/1/record").get_data(as_text=True).split('<nav class="tabs"')[1]
    assert 'class="on" aria-current="page"><b aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 20V9' in nav


def test_vote_share_turns_urgent_two_days_before(app):
    from datetime import date, datetime
    from types import SimpleNamespace
    from soccer.card import vote_urgent
    m = SimpleNamespace(date_time=datetime(2026, 12, 23, 8), cancelled=False, status="open")
    assert not vote_urgent(m, date(2026, 12, 20))
    assert vote_urgent(m, date(2026, 12, 21)) and vote_urgent(m, date(2026, 12, 23))
    m.status = "done"
    assert not vote_urgent(m, date(2026, 12, 22))
    with app.app_context():
        team = Team.query.first()
        db.session.add(Match(team_id=team.id, date_time=match_now() + timedelta(days=1), place="구장"))
        db.session.commit()
        mid = Match.query.order_by(Match.id.desc()).first().id
    page = _client(app, 1).get(f"/m/{mid}").get_data(as_text=True)
    assert "[투표 마감 임박]" in page and "&amp;u=1" in page


def test_match_page_simple_attendance_and_my_vote(app):
    from soccer.models import Attendance
    with app.app_context():
        team = Team.query.first()
        db.session.add(Match(team_id=team.id, date_time=match_now() + timedelta(days=5), place="구장", address="인천"))
        db.session.commit()
        mid = Match.query.order_by(Match.id.desc()).first().id
        db.session.add_all([Attendance(match_id=mid, member_id=1, vote="attend"),
                            Attendance(match_id=mid, member_id=2, vote="absent")])
        db.session.commit()
    page = _client(app, 2).get(f"/m/{mid}").get_data(as_text=True)
    assert "포메이션" not in page and "나: " not in page and "팀 투표 내역" not in page
    assert '<details class="card att-fold" id="match-attendance">' in page and "명단 보기" in page
    assert "votebar done is-out" in page and "<b>불참</b>" in page
    assert 'href="#venue"' in page and 'id="venue"' in page and "이 구장 전적 ›" in page
    page = _client(app, 1).get(f"/m/{mid}").get_data(as_text=True)
    assert "votebar done is-in" in page and "<b>참석</b>" in page


def test_team_and_dues_lists_are_simple(app):
    page = _client(app, 1).get("/team").get_data(as_text=True)
    assert 'class="role r-member"' not in page.split('<ul class="roster">')[1]
    page = _client(app, 1).get("/team/dues").get_data(as_text=True)
    assert '최근 사용 내역' not in page and '납부 표시">납부</button>' in page


def test_match_goal_follows_match_max_attend(app):
    with app.app_context():
        team = Team.query.first()
        team.target_attendance = 16
        db.session.add(Match(team_id=team.id, date_time=match_now() + timedelta(days=5), place="구장", max_attend=12))
        db.session.commit()
        mid = Match.query.order_by(Match.id.desc()).first().id
    page = _client(app, 1).get(f"/m/{mid}").get_data(as_text=True)
    assert "목표 12명" in page and "/12</small>" in page and "목표 16명" not in page
    assert 'value="16"' in _client(app, 1).get("/calendar").get_data(as_text=True)


def test_squad_entry_at_bottom_of_match_info(app):
    with app.app_context():
        team = Team.query.first()
        db.session.add(Match(team_id=team.id, date_time=match_now() + timedelta(days=5), place="구장"))
        db.session.commit()
        mid = Match.query.order_by(Match.id.desc()).first().id
    page = _client(app, 1).get(f"/m/{mid}").get_data(as_text=True)
    assert 'id="lineup"' in page and f'class="lu-edit" href="/m/{mid}/quarters"' in page
    assert "/quarters" not in page.split('<nav class="tabs"')[1]
    page = _client(app, 2).get(f"/m/{mid}").get_data(as_text=True)
    assert "op-list" not in page and 'id="lineup"' not in page  # 라인업 공개 전 팀원에겐 안 보임


def test_squad_back_arrow_returns_to_match(app):
    with app.app_context():
        team = Team.query.first()
        db.session.add(Match(team_id=team.id, date_time=match_now() + timedelta(days=5), place="구장"))
        db.session.commit()
        mid = Match.query.order_by(Match.id.desc()).first().id
    html = _client(app, 1).get(f"/m/{mid}/quarters").get_data(as_text=True)
    assert f'href="/m/{mid}" class="back" aria-label="경기 정보로"' in html


def test_guest_recruitment_sheet_prefills_shortfall(app):
    with app.app_context():
        team = Team.query.first()
        db.session.add(Match(team_id=team.id, date_time=match_now() + timedelta(days=3), place="구장", max_attend=16))
        db.session.commit()
        mid = Match.query.order_by(Match.id.desc()).first().id
    html = _client(app, 1).get(f"/m/{mid}").get_data(as_text=True)
    assert 'id="guest-recruitment"' in html
    assert 'name="count" value="' in html and "명 부족" in html
    assert 'class="gr-bar"' in html and "전체 복사" in html


def test_sheets_follow_theme_card_color():
    import pathlib
    css = pathlib.Path("soccer/static/app.css").read_text()
    assert ".sheet{border:0;" in css and "background:var(--card);color:var(--ink)}" in css


def test_scrim_excluded_from_standings(app):
    from soccer.views import _standings, _result
    from soccer.models import Match
    a, b = Match(opponent="자체경기"), Match(opponent="FC 청라")
    a.id, b.id = 1, 2
    t = _standings([a, b], {1: (3, 1), 2: (2, 0)})
    assert (t["wins"], t["draws"], t["losses"], t["ours"], t["theirs"]) == (1, 0, 0, 2, 0)
    assert t["rows"][0]["result"] == "자체경기" and _result(1, 0, b) == "승리"
