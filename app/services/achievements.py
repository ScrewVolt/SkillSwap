from sqlalchemy import func
from app.extensions import db
from app.models import Achievement, Session, Review

BADGES = {
    "first_request": ("First Request", "You requested your first session."),
    "first_review": ("First Review", "You left your first review."),
    "mentor_first_complete": ("First Mentor Session", "You completed your first session as a mentor."),
    "mentor_3_complete": ("3 Mentor Sessions", "You completed 3 sessions as a mentor."),
    "top_mentor": ("Top Mentor", "Avg rating ≥ 4.5 with 3+ reviews."),
}


def award(user_id: int, key: str):
    """Create achievement if user doesn't already have it."""
    if key not in BADGES:
        return

    exists = Achievement.query.filter_by(user_id=user_id, key=key).first()
    if exists:
        return

    title, description = BADGES[key]
    db.session.add(Achievement(user_id=user_id, key=key, title=title, description=description))
    db.session.commit()


def check_user_achievements(user_id: int):
    """Evaluate and award achievements based on current database state."""
    # first request
    requested_count = Session.query.filter_by(learner_id=user_id).count()
    if requested_count >= 1:
        award(user_id, "first_request")

    # first review
    reviewed_count = (
        Review.query.join(Session, Review.session_id == Session.id)
        .filter(Session.learner_id == user_id)
        .count()
    )
    if reviewed_count >= 1:
        award(user_id, "first_review")

    # mentor completed sessions
    mentor_completed = Session.query.filter_by(mentor_id=user_id, status="completed").count()
    if mentor_completed >= 1:
        award(user_id, "mentor_first_complete")
    if mentor_completed >= 3:
        award(user_id, "mentor_3_complete")

    # top mentor: avg rating >= 4.5 and 3+ reviews
    avg = (
        db.session.query(func.avg(Review.rating))
        .join(Session, Review.session_id == Session.id)
        .filter(Session.mentor_id == user_id)
        .scalar()
    )
    review_count = (
        Review.query.join(Session, Review.session_id == Session.id)
        .filter(Session.mentor_id == user_id)
        .count()
    )

    if avg and review_count >= 3 and float(avg) >= 4.5:
        award(user_id, "top_mentor")
