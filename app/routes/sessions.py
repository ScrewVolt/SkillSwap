from datetime import datetime, timedelta
from urllib.parse import quote

from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Profile, Session, Skill, User, Review, Message
from app.services.achievements import check_user_achievements
from app.services.notifications import notify

sessions_bp = Blueprint("sessions", __name__, url_prefix="/sessions")


# -----------------------------
# Dashboard
# -----------------------------
@sessions_bp.get("/")
@login_required
def dashboard():
    outgoing = (
        Session.query.filter_by(learner_id=current_user.id)
        .order_by(Session.created_at.desc())
        .all()
    )
    incoming = (
        Session.query.filter_by(mentor_id=current_user.id)
        .order_by(Session.created_at.desc())
        .all()
    )
    return render_template("sessions/dashboard.html", outgoing=outgoing, incoming=incoming)


# -----------------------------
# Request a session
# -----------------------------
@sessions_bp.get("/request")
@login_required
def request_page():
    mentors = User.query.filter(User.id != current_user.id, User.active == True).all()

    # Hide private profiles from request list
    filtered = []
    for m in mentors:
        mp = Profile.query.filter_by(user_id=m.id).first()
        if mp and mp.visibility == "private":
            continue
        filtered.append(m)

    skills = Skill.query.order_by(Skill.name.asc()).all()
    return render_template("sessions/request.html", mentors=filtered, skills=skills)


@sessions_bp.post("/request")
@login_required
def request_post():
    mentor_id = request.form.get("mentor_id")
    skill_id = request.form.get("skill_id")

    if not mentor_id or not skill_id:
        flash("Missing mentor or skill selection.")
        return redirect(url_for("sessions.request_page"))

    mentor = User.query.get_or_404(int(mentor_id))

    if mentor.id == current_user.id:
        flash("You cannot request a session with yourself.")
        return redirect(url_for("sessions.request_page"))

    if hasattr(mentor, "active") and not mentor.active:
        flash("That user is currently inactive.")
        return redirect(url_for("sessions.request_page"))

    mentor_profile = Profile.query.filter_by(user_id=mentor.id).first()
    learner_profile = Profile.query.filter_by(user_id=current_user.id).first()

    # Block private profiles
    if mentor_profile and mentor_profile.visibility == "private":
        flash("This mentor's profile is private.")
        return redirect(url_for("sessions.request_page"))

    # Same-school-only enforcement
    if mentor_profile and mentor_profile.request_policy == "same_school_only":
        mentor_school = (mentor_profile.school or "").strip().lower()
        learner_school = ((learner_profile.school if learner_profile else "") or "").strip().lower()

        if not mentor_school or mentor_school != learner_school:
            flash("This mentor only accepts requests from the same school.")
            return redirect(url_for("sessions.request_page"))

    session = Session(
        mentor_id=mentor.id,
        learner_id=current_user.id,
        skill_id=int(skill_id),
        status="requested",
    )
    db.session.add(session)
    db.session.commit()

    # Achievements: learner made a request
    check_user_achievements(current_user.id)

    # Notify mentor
    notify(
        user_id=mentor.id,
        ntype="request",
        title="New session request",
        body=f"{current_user.name} requested help with {session.skill.name}.",
        link=f"/sessions/{session.id}",
    )

    flash("Session request sent!")
    return redirect(url_for("sessions.dashboard"))


# -----------------------------
# Update status (accept/decline/complete)
# -----------------------------
@sessions_bp.post("/<int:session_id>/status")
@login_required
def update_status(session_id):
    s = Session.query.get_or_404(session_id)

    # Only mentor can change status
    if s.mentor_id != current_user.id:
        flash("Not authorized.")
        return redirect(url_for("sessions.dashboard"))

    new_status = request.form.get("status", "").strip().lower()
    if new_status not in ("accepted", "declined", "completed"):
        flash("Invalid status.")
        return redirect(url_for("sessions.dashboard"))

    # Optional: allow mentor to set scheduled time on accept
    # If you don't have this input, it safely does nothing.
    if new_status == "accepted":
        scheduled_str = request.form.get("scheduled_for", "").strip()
        if scheduled_str:
            # Expecting HTML datetime-local: "YYYY-MM-DDTHH:MM"
            try:
                s.scheduled_for = datetime.strptime(scheduled_str, "%Y-%m-%dT%H:%M")
            except ValueError:
                flash("Invalid date/time format.")
                return redirect(url_for("sessions.dashboard"))
        else:
            # fallback so calendar buttons can work
            if not s.scheduled_for:
                s.scheduled_for = datetime.utcnow()

    s.status = new_status
    db.session.commit()

    # Notify learner based on status
    if new_status == "accepted":
        notify(
            user_id=s.learner_id,
            ntype="accepted",
            title="Session accepted",
            body=f"{s.mentor.name} accepted your request for {s.skill.name}.",
            link=f"/sessions/{s.id}",
        )

    elif new_status == "declined":
        notify(
            user_id=s.learner_id,
            ntype="declined",
            title="Session declined",
            body=f"{s.mentor.name} declined your request for {s.skill.name}.",
            link="/sessions",
        )

    elif new_status == "completed":
        # Achievements: mentor completed a session
        check_user_achievements(s.mentor_id)

        notify(
            user_id=s.learner_id,
            ntype="accepted",
            title="Session completed",
            body=f"Your {s.skill.name} session was marked completed. You can leave a review!",
            link=f"/sessions/{s.id}/review",
        )

    flash(f"Session updated to {new_status}.")
    return redirect(url_for("sessions.dashboard"))


# -----------------------------
# Reviews
# -----------------------------
@sessions_bp.get("/<int:session_id>/review")
@login_required
def review_page(session_id):
    s = Session.query.get_or_404(session_id)

    if s.learner_id != current_user.id:
        flash("Not authorized.")
        return redirect(url_for("sessions.dashboard"))

    if s.status != "completed":
        flash("You can only review completed sessions.")
        return redirect(url_for("sessions.dashboard"))

    existing = Review.query.filter_by(session_id=s.id).first()
    if existing:
        flash("You already reviewed this session.")
        return redirect(url_for("sessions.dashboard"))

    return render_template("sessions/review.html", session=s)


@sessions_bp.post("/<int:session_id>/review")
@login_required
def review_post(session_id):
    s = Session.query.get_or_404(session_id)

    if s.learner_id != current_user.id:
        flash("Not authorized.")
        return redirect(url_for("sessions.dashboard"))

    if s.status != "completed":
        flash("You can only review completed sessions.")
        return redirect(url_for("sessions.dashboard"))

    existing = Review.query.filter_by(session_id=s.id).first()
    if existing:
        flash("You already reviewed this session.")
        return redirect(url_for("sessions.dashboard"))

    rating = int(request.form.get("rating", "0"))
    feedback = request.form.get("feedback", "").strip()

    if rating < 1 or rating > 5:
        flash("Rating must be between 1 and 5.")
        return redirect(url_for("sessions.review_page", session_id=s.id))

    review = Review(session_id=s.id, rating=rating, feedback=feedback)
    db.session.add(review)
    db.session.commit()

    # Achievements checks
    check_user_achievements(current_user.id)
    check_user_achievements(s.mentor_id)

    # Notify mentor
    notify(
        user_id=s.mentor_id,
        ntype="review",
        title="New review received",
        body=f"You received a {rating}/5 review for {s.skill.name}.",
        link=f"/profile/{s.mentor_id}",
    )

    flash("Review submitted!")
    return redirect(url_for("sessions.dashboard"))


# -----------------------------
# Session detail + messaging
# -----------------------------
@sessions_bp.get("/<int:session_id>")
@login_required
def session_detail(session_id):
    s = Session.query.get_or_404(session_id)

    if current_user.id not in (s.mentor_id, s.learner_id):
        flash("Not authorized.")
        return redirect(url_for("sessions.dashboard"))

    messages = (
        Message.query.filter_by(session_id=s.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    return render_template("sessions/detail.html", session=s, messages=messages)


@sessions_bp.post("/<int:session_id>/message")
@login_required
def post_message(session_id):
    s = Session.query.get_or_404(session_id)

    if current_user.id not in (s.mentor_id, s.learner_id):
        flash("Not authorized.")
        return redirect(url_for("sessions.dashboard"))

    content = (request.form.get("content") or "").strip()
    if not content:
        flash("Message cannot be empty.")
        return redirect(url_for("sessions.session_detail", session_id=s.id))

    db.session.add(Message(session_id=s.id, sender_id=current_user.id, content=content))
    db.session.commit()

    # Notify the other participant
    other_id = s.mentor_id if current_user.id == s.learner_id else s.learner_id
    notify(
        user_id=other_id,
        ntype="message",
        title="New message",
        body=f"New message in your {s.skill.name} session thread.",
        link=f"/sessions/{s.id}",
    )

    return redirect(url_for("sessions.session_detail", session_id=s.id))


# -----------------------------
# Calendar integration
# -----------------------------
@sessions_bp.get("/<int:session_id>/ics")
@login_required
def download_ics(session_id):
    s = Session.query.get_or_404(session_id)

    if current_user.id not in (s.mentor_id, s.learner_id):
        flash("Not authorized.")
        return redirect(url_for("sessions.dashboard"))

    if not s.scheduled_for:
        flash("Session is not scheduled yet.")
        return redirect(url_for("sessions.session_detail", session_id=s.id))

    dtstart = s.scheduled_for.strftime("%Y%m%dT%H%M%S")
    dtend = (s.scheduled_for + timedelta(minutes=30)).strftime("%Y%m%dT%H%M%S")
    uid = f"skillswap-session-{s.id}@skillswap"

    title = f"SkillSwap: {s.skill.name} session"
    desc = f"Mentor: {s.mentor.name}\\nLearner: {s.learner.name}\\nStatus: {s.status}"

    ics = "\n".join([
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SkillSwap//BPA//EN",
        "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstart}",
        f"DTSTART:{dtstart}",
        f"DTEND:{dtend}",
        f"SUMMARY:{title}",
        f"DESCRIPTION:{desc}",
        "END:VEVENT",
        "END:VCALENDAR",
    ])

    return Response(
        ics,
        mimetype="text/calendar",
        headers={"Content-Disposition": f"attachment; filename=session_{s.id}.ics"},
    )


@sessions_bp.get("/<int:session_id>/google")
@login_required
def google_calendar_link(session_id):
    s = Session.query.get_or_404(session_id)

    if current_user.id not in (s.mentor_id, s.learner_id):
        flash("Not authorized.")
        return redirect(url_for("sessions.dashboard"))

    if not s.scheduled_for:
        flash("Session is not scheduled yet.")
        return redirect(url_for("sessions.session_detail", session_id=s.id))

    start = s.scheduled_for.strftime("%Y%m%dT%H%M%S")
    end = (s.scheduled_for + timedelta(minutes=30)).strftime("%Y%m%dT%H%M%S")

    text = quote(f"SkillSwap: {s.skill.name} session")
    details = quote(f"Mentor: {s.mentor.name}\nLearner: {s.learner.name}\nSession #{s.id}")
    dates = f"{start}/{end}"

    url = f"https://calendar.google.com/calendar/render?action=TEMPLATE&text={text}&dates={dates}&details={details}"
    return redirect(url)
