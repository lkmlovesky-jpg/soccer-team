from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

POSITIONS = ("GK", "DF", "MF", "FW")
MAX_MEMBERS = 20


class Team(db.Model):
    """멀티팀 확장(수익화) 대비. MVP는 팀 1개."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Member(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False)
    kakao_id = db.Column(db.String(32), unique=True)  # 게스트는 NULL
    nickname = db.Column(db.String(30), nullable=False)
    position = db.Column(db.Enum(*POSITIONS, name="position_enum"), nullable=False)
    age = db.Column(db.Integer)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    # 용병(게스트): 참석 14명 이하일 때 초대해 인원 보충
    is_guest = db.Column(db.Boolean, default=False, nullable=False)
    invited_by_id = db.Column(db.Integer, db.ForeignKey("member.id"))
    invited_by = db.relationship("Member", remote_side=[id])


class Match(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False)
    date_time = db.Column(db.DateTime, nullable=False)
    place = db.Column(db.String(100), nullable=False)
    status = db.Column(db.Enum("open", "closed", "assigned", "done", name="match_status"),
                       default="open", nullable=False)


class Attendance(db.Model):
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), primary_key=True)
    vote = db.Column(db.Enum("attend", "absent", name="vote_enum"), nullable=False)
    voted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    arrived_at = db.Column(db.DateTime)  # 현장 도착 체크인 시각 = 1쿼터 선착순 기준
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
    position_slot = db.Column(db.Enum(*POSITIONS, name="slot_enum"), nullable=False)
    __table_args__ = (db.UniqueConstraint("match_id", "quarter", "member_id"),
                      db.CheckConstraint("quarter BETWEEN 1 AND 4"))


class MatchStat(db.Model):
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), primary_key=True)
    goals = db.Column(db.Integer, default=0, nullable=False)
    assists = db.Column(db.Integer, default=0, nullable=False)


class MvpVote(db.Model):
    """경기 종료(status=done) 후 MVP 투표. 1인 1표, 재투표 시 덮어쓰기, 본인 투표 불가."""
    match_id = db.Column(db.Integer, db.ForeignKey("match.id"), primary_key=True)
    voter_id = db.Column(db.Integer, db.ForeignKey("member.id"), primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("member.id"), nullable=False)
    voted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (db.CheckConstraint("voter_id <> candidate_id"),)
