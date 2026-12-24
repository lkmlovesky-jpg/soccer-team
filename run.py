from datetime import datetime

from soccer import create_app
from soccer.models import Match, Team, db


app = create_app()


def restore_verified_previous_schedule():
    """Restore the previous time shown on the original FC연폴 Kakao card."""
    matches = (
        Match.query.join(Team)
        .filter(
            Team.name == "FC연폴",
            Match.date_time == datetime(2027, 1, 2, 10, 0),
            Match.place == "송도 문화4지구 축구장",
            Match.opponent == "자체경기",
            Match.schedule_revision > 0,
            Match.vote_reset_only.is_(False),
            Match.cancelled.is_(False),
        )
        .with_for_update(of=Match)
        .limit(2)
        .all()
    )
    if len(matches) != 1:
        app.logger.warning("January schedule recovery skipped: %d matching games", len(matches))
        return
    match = matches[0]
    if match.schedule_previous:
        app.logger.warning("January schedule recovery found an existing snapshot: match %s", match.id)
        return
    match.schedule_previous = {"date_time": "2027-01-02T08:00:00"}
    db.session.commit()
    app.logger.warning("January schedule recovery saved previous time: match %s", match.id)


with app.app_context():
    if db.engine.dialect.name == "postgresql":
        restore_verified_previous_schedule()

if __name__ == "__main__":
    app.run(debug=True)
