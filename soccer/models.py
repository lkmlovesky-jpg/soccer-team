import secrets
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import has_request_context, session
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
KOREA_TIME = ZoneInfo("Asia/Seoul")


def match_now():
    """Return the current time in the same local format as stored match times."""
    return datetime.now(KOREA_TIME).replace(tzinfo=None)


class TeamPoll(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False, index=True)
    question = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(600), nullable=False)
    options = db.Column(db.JSON, nullable=False)
    deadline = db.Column(db.DateTime, nullable=False)
    closed = db.Column(db.Boolean, nullable=False, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    multiple = db.Column(db.Boolean, nullable=False, default=False)
    live_results = db.Column(db.Boolean, nullable=False, default=False)
    roster_visible = db.Column(db.Boolean, nullable=False, default=False)

    def is_open(self, now):
        return not self.closed and now < self.deadline


class TeamBallot(db.Model):
    poll_id = db.Column(db.Integer, db.ForeignKey("team_poll.id"), primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), primary_key=True)
    choices = db.Column(db.JSON, nullable=False)


class DuesMonth(db.Model):
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), primary_key=True)
    month = db.Column(db.Date, primary_key=True)
    amount = db.Column(db.Integer, nullable=False)
    __table_args__ = (db.CheckConstraint("amount > 0"),)


class DuesPayment(db.Model):
    team_id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.Date, primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), primary_key=True)
    history_id = db.Column(db.Integer, db.ForeignKey("dues_history.id"))
    __table_args__ = (db.ForeignKeyConstraint(["team_id", "month"], ["dues_month.team_id", "dues_month.month"]),)


class DuesHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False, index=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"))
    actor_id = db.Column(db.Integer, db.ForeignKey("member.id"))
    kind = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Date, nullable=False)
    annual = db.Column(db.Boolean, nullable=False, default=False, server_default=db.text("false"))
    occurred_on = db.Column(db.Date)
    created_at = db.Column(db.DateTime)
    memo = db.Column(db.String(120))
    reversal_of = db.Column(db.Integer, db.ForeignKey("dues_history.id"), unique=True)
    request_key = db.Column(db.String(32), unique=True)
    member = db.relationship("Member", foreign_keys=[member_id])
    actor = db.relationship("Member", foreign_keys=[actor_id])


def import_dues_history():
    teams = db.session.query(DuesPayment.team_id).filter(DuesPayment.history_id.is_(None)).distinct().all()
    for team_id, in teams:
        db.session.get(Team, team_id, with_for_update=True)
        for payment in DuesPayment.query.filter_by(team_id=team_id, history_id=None):
            period = db.session.get(DuesMonth, (team_id, payment.month))
            if not period:
                continue
            row = DuesHistory(team_id=team_id, member_id=payment.member_id, kind="payment",
                              month=payment.month, amount=period.amount)
            db.session.add(row)
            db.session.flush()
            payment.history_id = row.id

POSITIONS = ("GK", "DF", "MF", "FW")
MAX_MEMBERS = 20
# 역할: 구단주 > 감독 = 총무 (같은 권한) > 팀원
ROLES = {"owner": "구단주", "coach": "감독", "treasurer": "총무", "member": "팀원"}
PERMS = {"schedule": ("owner", "coach", "treasurer"),  # 경기 만들기·수정, 참석 독려
         "member_profile": ("owner", "coach"),
         "lineup": ("owner", "coach", "treasurer"),     # 도착 체크, 배정·공개, 기록, 경기 종료
    "team": ("owner",),                            # 역할 지정, 내보내기
    "theme": ("owner", "coach"),                   # 팀 테마·팀 컬러
    "dues": ("owner", "treasurer")}                 # 회비 장부 등록 및 취소


def new_invite_code():
    """초대 링크 코드: 헷갈리는 글자(0/o, 1/l/i)를 뺀 10자."""
    return "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))


class Team(db.Model):
    __table_args__ = (db.Index("uq_team_invite_code", "invite_code", unique=True),)
    invite_code = db.Column(db.String(16), default=new_invite_code)  # /j/<코드>. 새로 만들면 예전 링크는 끊김
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    next_mvp_vote_card = db.Column(db.Integer, nullable=False, default=0, server_default=db.text("0"))
    opponent_recruitment_defaults = db.Column(db.JSON)
    guest_recruitment_defaults = db.Column(db.JSON)
    target_attendance = db.Column(db.Integer, default=15, server_default=db.text("15"), nullable=False)
    annual_dues = db.Column(db.Integer, default=200000, server_default=db.text("200000"), nullable=False)
    skin = db.Column(db.String(12))     # 팀 테마 키 (themes.THEMES). 비면 기본
    color1 = db.Column(db.String(7))    # 팀 컬러 테마 주색 #rrggbb
    mascot = db.Column(db.String(12))   # 고른 백호 엠블럼 키 (emblem.BAEKHO). 비면 기본 백호
    crest = db.Column(db.LargeBinary)   # 팀이 올린 엠블럼 (512px PNG로 다시 저장)
    crest_v = db.Column(db.String(12))  # 엠블럼 바뀔 때마다 새 값 (캐시 무효화)

    @property
    def crest_png(self):
        return self.crest
    color2 = db.Column(db.String(7))    # 팀 컬러 테마 보조색
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Member(db.Model):
    """한 사람(kakao_id)이 팀마다 한 줄씩 가짐."""
    __table_args__ = (db.Index("uq_member_team_kakao", "team_id", "kakao_id", unique=True),)
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False)
    kakao_id = db.Column(db.String(32), index=True)  # 게스트는 NULL
    nickname = db.Column(db.String(30), nullable=False)
    position = db.Column(db.Enum(*POSITIONS, name="position_enum"), nullable=False)
    age = db.Column(db.Integer)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    deleted_at = db.Column(db.DateTime)
    # 용병(게스트): 참석 14명 이하일 때 초대해 인원 보충
    is_guest = db.Column(db.Boolean, default=False, nullable=False)
    invited_by_id = db.Column(db.Integer, db.ForeignKey("member.id"))
    invited_by = db.relationship("Member", remote_side=[id])
    role = db.Column(db.String(10), default="member", server_default="member", nullable=False)
    position2 = db.Column(db.String(2))  # 선호 포지션 2·3순위 (선택)
    position3 = db.Column(db.String(2))
    foot = db.Column(db.String(1))  # 주발 L(왼발) / R(오른발) / B(양발)
    pending = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)  # 가입 승인 대기
    profile_done = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)
    # 승인을 기다리며 미리 한 참석 투표 (승인되면 Attendance로 옮김)
    prevote = db.Column(db.String(6))
    prevote_match_id = db.Column(db.Integer)
    prevote_revision = db.Column(db.Integer)
    status = db.Column(db.String(10))  # 운영자만 보는 상태: None 활동 / away 장기불참 / injured 부상

    @property
    def needs_profile(self):
        """첫 프로필 입력 전인지 (예전 팀원은 나이가 있으면 입력을 마친 것)."""
        return not self.age and not self.profile_done

    @property
    def usable(self):
        """이 줄로 앱에 들어올 수 있는지 (활동 중이거나 승인 대기)."""
        return not self.deleted_at and bool(self.is_active or self.pending)

    @property
    def prefs(self):
        return tuple(p for p in (self.position2, self.position3) if p)

    def plays(self, group):
        """선호 포지션(1~3순위)에 들어가는지."""
        return group in (self.position,) + self.prefs

    @property
    def role_name(self):
        return ROLES.get(self.role, "팀원")

    def can(self, perm):
        """perm: schedule(일정) / lineup(경기 운영) / team(팀원 관리)
        운영자가 '팀원 화면으로 보기'를 켜면 모든 권한이 꺼진 것처럼 보임."""
        if has_request_context() and session.get("as_member"):
            return False
        return self.role in PERMS.get(perm, ())

    @property
    def is_admin(self):
        """실제 운영자(구단주/감독/총무) 여부 (팀원 화면 보기와 무관)."""
        return self.role in PERMS.get("lineup", ())


class OpponentProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False, index=True)
    name = db.Column(db.String(40), nullable=False)
    aliases = db.Column(db.JSON, nullable=False, default=list)
    notes = db.Column(db.Text, nullable=False, default="")


SCRIM = "자체경기"


class Match(db.Model):
    @property
    def is_scrim(self):
        return (self.opponent or "").strip() == SCRIM

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False)
    date_time = db.Column(db.DateTime, nullable=False)
    place = db.Column(db.String(100), nullable=False)
    opponent = db.Column(db.String(40))  # 상대팀 이름
    mvp_vote_card = db.Column(db.Integer)
    wrapped = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)  # 운영자 '경기 마무리' 후 기록 탭으로
    mvp_state = db.Column(db.String(10))  # MOM 투표: None 자동(경기 당일 밤 마감) / ready 경기 종료 후 열기 전 / closed 수동 마감 / open 수동 재개

    def mvp_deadline(self):
        return datetime.combine(self.date_time.date(), datetime.max.time().replace(microsecond=0))

    def mvp_open(self, now=None):
        """경기 종료 후 열리고, 당일 23:59:59에 자동 마감. 운영자가 마감/재개하면 그게 우선."""
        if self.status != "done" or self.mvp_state in ("closed", "ready"):
            return False
        return self.mvp_state == "open" or (now or match_now()) <= self.mvp_deadline()
    status = db.Column(db.Enum("open", "closed", "assigned", "done", name="match_status"),
                       default="open", nullable=False)
    cancelled = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)
    schedule_revision = db.Column(db.Integer, default=0, server_default=db.text("0"), nullable=False)
    lineup_cleared = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)
    lineup_draft = db.Column(db.JSON)
    quarter_totals = db.Column(db.JSON)
    schedule_previous = db.Column(db.JSON)
    vote_reset_only = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)
    address = db.Column(db.String(200))
    lat = db.Column(db.Float)
    lon = db.Column(db.Float)
    formation = db.Column(db.String(10), default="4-4-2", server_default="4-4-2", nullable=False)
    max_attend = db.Column(db.Integer, default=16, server_default="16", nullable=False)
    quarter_minutes = db.Column(db.Integer, default=25, server_default="25", nullable=False)
    lineup_published = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)


class FavPlace(db.Model):
    """팀 즐겨찾기 구장 (경기 만들 때 한 번에 선택)."""
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(200))
    lat = db.Column(db.Float)
    lon = db.Column(db.Float)
    __table_args__ = (db.UniqueConstraint("team_id", "name"),)


STATUSES = {"away": "장기불참", "injured": "부상"}
NOTES = {"early": "선착순", "late": "지각"}


class Attendance(db.Model):
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), primary_key=True)
    vote = db.Column(db.Enum("attend", "absent", name="vote_enum"), nullable=False)
    voted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    arrived_at = db.Column(db.DateTime)  # (미사용) 예전 현장 도착 체크
    first_come_at = db.Column(db.DateTime)
    note = db.Column(db.String(10))  # early 일찍옴 / late 늦음
    leave = db.Column(db.Integer)  # N쿼터부터 조퇴 (2/3/4), 일찍옴과 같이 쓸 수 있음
    member = db.relationship("Member")

    @staticmethod
    def cast(match_id, member_id, vote):
        """1인 1표, 재투표 시 덮어쓰기 (voted_at 갱신)."""
        a = db.session.get(Attendance, (match_id, member_id))
        if a is None:
            a = Attendance(match_id=match_id, member_id=member_id)
            db.session.add(a)
        a.vote, a.voted_at = vote, datetime.utcnow()
        return a


class QuarterAssignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), nullable=False)
    quarter = db.Column(db.Integer, nullable=False)  # 1~4
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), nullable=False)
    position_slot = db.Column(db.String(4), nullable=False)  # 세부 포지션(LCB, RM ...)
    pinned = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)
    __table_args__ = (db.UniqueConstraint("match_id", "quarter", "member_id"),
                      db.CheckConstraint("quarter BETWEEN 1 AND 4"))


class Goal(db.Model):
    """쿼터별 득점 이벤트. kind: goal(우리 득점) / own_goal(우리 자책 → 상대 +1) / conceded(실점)"""
    id = db.Column(db.Integer, primary_key=True)
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), nullable=False, index=True)
    quarter = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(10), default="goal", nullable=False)
    scorer_id = db.Column(db.Integer, db.ForeignKey("member.id"))
    deleted_at = db.Column(db.DateTime)
    assist_id = db.Column(db.Integer, db.ForeignKey("member.id"))
    scorer_guest = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)
    assist_guest = db.Column(db.Boolean, default=False, server_default=db.text("false"), nullable=False)
    minute = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    scorer = db.relationship("Member", foreign_keys=[scorer_id])
    assist = db.relationship("Member", foreign_keys=[assist_id])


class MvpVote(db.Model):
    """경기 종료(status=done) 후 MOM 투표. 1인 1표, 재투표 시 덮어쓰기, 본인 투표 불가."""
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), primary_key=True)
    voter_id = db.Column(db.Integer, db.ForeignKey("member.id"), primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("member.id"), nullable=False)
    voted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (db.CheckConstraint("voter_id <> candidate_id"),)


def auto_migrate():
    """기존 테이블에 새 컬럼만 추가 (간이 마이그레이션). 타입 변경/삭제는 하지 않음."""
    from sqlalchemy import inspect, text
    insp = inspect(db.engine)
    tables = set(insp.get_table_names())
    with db.engine.begin() as conn:
        for t in db.metadata.sorted_tables:
            if t.name not in tables:
                continue
            cols = {c["name"]: c for c in insp.get_columns(t.name)}
            have = set(cols)
            for c in t.columns:
                if c.name in have:
                    # PostgreSQL: Enum → String 으로 바뀐 컬럼 (예: position_slot)
                    old = cols[c.name]["type"]
                    if (db.engine.dialect.name == "postgresql" and isinstance(c.type, db.String)
                            and not isinstance(c.type, db.Enum) and old.__class__.__name__ == "ENUM"):
                        conn.execute(text(f'ALTER TABLE "{t.name}" ALTER COLUMN "{c.name}" '
                                          f'TYPE VARCHAR({c.type.length}) USING "{c.name}"::text'))
                    continue
                typ = c.type.compile(dialect=db.engine.dialect)
                dflt = ""
                if c.server_default is not None:
                    a = c.server_default.arg
                    a = a.text if hasattr(a, "text") else (a if a.isdigit() else f"'{a}'")
                    dflt = f" DEFAULT {a}"
                elif not c.nullable:
                    continue  # 기본값 없는 NOT NULL 컬럼은 수동 처리 필요
                conn.execute(text(f'ALTER TABLE "{t.name}" ADD COLUMN "{c.name}" {typ}{dflt}'))
        # 한 사람이 여러 팀에 들어갈 수 있게: kakao_id 단독 유일 조건을 (팀, kakao_id)로 바꿈
        if "member" in tables:
            dropped = set()
            if db.engine.dialect.name == "postgresql":
                for c in insp.get_unique_constraints("member"):
                    if c["column_names"] == ["kakao_id"]:
                        conn.execute(text(f'ALTER TABLE member DROP CONSTRAINT "{c["name"]}"'))
                        dropped.add(c["name"])
            for i in insp.get_indexes("member"):
                if i["unique"] and i["column_names"] == ["kakao_id"] and i["name"] not in dropped:
                    conn.execute(text(f'DROP INDEX "{i["name"]}"'))
        for t in (Member.__table__, Team.__table__):
            if t.name in tables:
                for i in t.indexes:
                    i.create(conn, checkfirst=True)
