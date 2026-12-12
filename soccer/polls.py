from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import login_required, perm_required
from .models import Member, TeamBallot, TeamPoll, db, match_now

bp = Blueprint("polls", __name__, url_prefix="/team-polls")


def team_polls(member, *, include_deleted=False):
    if not member.is_active or member.is_guest:
        abort(403)
    query = TeamPoll.query.filter_by(team_id=member.team_id)
    return query if include_deleted else query.filter(TeamPoll.deleted_at.is_(None))


def active_poll_notices(member):
    if not member.is_active or member.is_guest:
        return [], False
    query = team_polls(member)
    polls = query.filter(TeamPoll.closed.is_(False), TeamPoll.deadline > match_now()).order_by(TeamPoll.deadline).all()
    if not polls:
        return [], query.first() is not None
    voted = {row.poll_id: row.choices for row in TeamBallot.query.filter(
        TeamBallot.member_id == member.id, TeamBallot.poll_id.in_([poll.id for poll in polls]))}
    return [(poll, [poll.options[i] for i in voted.get(poll.id, [])]) for poll in polls], True


@bp.get("")
@login_required
def index():
    now = match_now()
    polls = team_polls(g.me).order_by(TeamPoll.deadline.desc(), TeamPoll.id.desc()).all()
    active = [poll for poll in polls if poll.is_open(now)]
    voted = {poll_id for (poll_id,) in db.session.query(TeamBallot.poll_id).filter(
        TeamBallot.member_id == g.me.id, TeamBallot.poll_id.in_([poll.id for poll in active]))} if active else set()
    active.sort(key=lambda poll: (poll.id in voted, poll.deadline, poll.id))
    closed = [poll for poll in polls if not poll.is_open(now)]
    keep = request.args.get("manage") == "1" and g.me.can("schedule")
    deleted = (team_polls(g.me, include_deleted=True).filter(TeamPoll.deleted_at.isnot(None))
               .order_by(TeamPoll.deleted_at.desc(), TeamPoll.id.desc()).all()) if keep else []
    return render_template("team_polls.html", active=active, closed=closed, deleted=deleted, manage=keep, voted=voted,
                           tab="team" if keep else "vote")


@bp.route("/new", methods=["GET", "POST"])
@perm_required("schedule")
def create():
    team_polls(g.me)
    fields = request.form
    options = fields.getlist("option")[:12] if request.method == "POST" else []
    options += [""] * max(0, 2 - len(options))
    deadline_value = fields.get("deadline", (match_now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"))
    if request.method == "POST":
        question = fields.get("question", "").strip()
        description = fields.get("description", "").strip()
        choices = [item.strip() for item in options if item.strip()]
        try:
            deadline = datetime.fromisoformat(deadline_value)
        except ValueError:
            deadline = None
        if not question or len(question) > 100 or len(description) > 600:
            flash("질문은 1~100자, 설명은 최대 600자로 입력해 주세요.")
        elif not 2 <= len(choices) <= 12 or len(set(choices)) != len(choices) or any(len(item) > 80 for item in choices):
            flash("서로 다른 선택지를 2~12개 입력해 주세요. 한 항목은 최대 80자예요.")
        elif not deadline or deadline.tzinfo is not None or deadline <= match_now():
            flash("마감 시각을 현재보다 뒤로 설정해 주세요.")
        else:
            poll = TeamPoll(team_id=g.me.team_id, question=question, description=description, options=choices,
                            deadline=deadline, multiple=fields.get("multiple") == "1",
                            live_results=fields.get("live_results") == "1", roster_visible=fields.get("roster_visible") == "1")
            db.session.add(poll)
            db.session.commit()
            flash("팀 투표를 만들었어요.")
            return redirect(url_for("polls.detail", poll_id=poll.id, manage=1))
    return render_template("team_poll_new.html", fields=fields, options=options, deadline=deadline_value, tab="team")


@bp.get("/<int:poll_id>")
@login_required
def detail(poll_id):
    poll = team_polls(g.me).filter_by(id=poll_id).first_or_404()
    opened = poll.is_open(match_now())
    ballots = TeamBallot.query.filter_by(poll_id=poll_id)
    mine = db.session.get(TeamBallot, (poll_id, g.me.id))
    results = None
    roster = None
    if poll.live_results or not opened:
        results = [0 for _ in poll.options]
        if not opened and poll.roster_visible and g.me.can("schedule"):
            roster = [[] for _ in poll.options]
            rows = ballots.with_entities(TeamBallot.choices, Member.nickname) \
                .join(Member, TeamBallot.member_id == Member.id).order_by(Member.nickname)
        else:
            rows = ((choices, None) for (choices,) in ballots.with_entities(TeamBallot.choices))
        for choices, name in rows:
            for choice in choices:
                results[choice] += 1
                if roster is not None:
                    roster[choice].append(name)
    manage = request.args.get("manage") == "1" and g.me.can("schedule")
    return render_template("team_poll.html", poll=poll, opened=opened, results=results, roster=roster, total=ballots.count(),
                           mine=mine.choices if mine else [], manage=manage, tab="team" if manage else "vote")


@bp.post("/<int:poll_id>/vote")
@login_required
def vote(poll_id):
    poll = team_polls(g.me).filter_by(id=poll_id).with_for_update().first_or_404()
    back = url_for("polls.detail", poll_id=poll_id)
    if not poll.is_open(match_now()):
        flash("마감된 투표예요.")
        return redirect(back)
    raw = request.form.getlist("choice")
    try:
        choices = sorted({int(item) for item in raw})
    except ValueError:
        choices = []
    if not choices or any(i < 0 or i >= len(poll.options) for i in choices) or (not poll.multiple and len(choices) != 1):
        flash("선택 가능한 항목을 골라 주세요.")
        return redirect(back)
    ballot = db.session.get(TeamBallot, (poll_id, g.me.id))
    if ballot is None:
        ballot = TeamBallot(poll_id=poll_id, member_id=g.me.id)
        db.session.add(ballot)
    ballot.choices = choices
    db.session.commit()
    flash("투표를 저장했어요.")
    return redirect(back)


@bp.post("/<int:poll_id>/close")
@perm_required("schedule")
def close(poll_id):
    poll = team_polls(g.me).filter_by(id=poll_id).with_for_update().first_or_404()
    if poll.is_open(match_now()):
        poll.closed = True
        db.session.commit()
        flash("팀 투표를 마감했어요.")
    return redirect(url_for("polls.detail", poll_id=poll.id, manage=1))


@bp.post("/<int:poll_id>/visibility")
@perm_required("schedule")
def set_visibility(poll_id):
    action = request.form.get("action")
    if action not in ("delete", "restore"):
        abort(400)
    poll = team_polls(g.me, include_deleted=True).filter_by(id=poll_id).with_for_update().first_or_404()
    if action == "delete" and poll.deleted_at is None:
        poll.deleted_at = match_now()
        db.session.commit()
        flash("팀 투표를 삭제했어요. 삭제된 투표에서 복구할 수 있어요.")
    elif action == "restore" and poll.deleted_at is not None:
        poll.deleted_at = None
        db.session.commit()
        flash("팀 투표를 복구했어요.")
    return redirect(url_for("polls.index", manage=1))
