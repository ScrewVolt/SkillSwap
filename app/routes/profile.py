from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func
from app.models import Achievement

from app.extensions import db
from app.models import (
    User,
    Profile,
    Skill,
    UserSkill,
    Session,
    Review,
)

profile_bp = Blueprint("profile", __name__, url_prefix="/profile")


def _get_mentor_rating_data(mentor_id: int):
    """Return (avg_rating, review_count, recent_reviews_list) for a given mentor."""
    reviews = (
        Review.query.join(Session, Review.session_id == Session.id)
        .filter(Session.mentor_id == mentor_id)
        .order_by(Review.created_at.desc())
        .all()
    )

    avg_rating = (
        db.session.query(func.avg(Review.rating))
        .join(Session, Review.session_id == Session.id)
        .filter(Session.mentor_id == mentor_id)
        .scalar()
    )

    avg_rating = round(avg_rating, 2) if avg_rating else None
    return avg_rating, len(reviews), reviews


@profile_bp.get("/")
@login_required
def view_profile():
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    offered = UserSkill.query.filter_by(user_id=current_user.id, type="offered").all()
    sought = UserSkill.query.filter_by(user_id=current_user.id, type="sought").all()
    achievements = Achievement.query.filter_by(user_id=current_user.id).order_by(Achievement.created_at.desc()).all()

    # Reviews for current user as mentor
    avg_rating, review_count, reviews = _get_mentor_rating_data(current_user.id)

    return render_template(
        "profile/view.html",
        profile=profile,
        offered=offered,
        sought=sought,
        avg_rating=avg_rating,
        review_count=review_count,
        reviews=reviews[:5],
        achievements=achievements,
    )


@profile_bp.get("/edit")
@login_required
def edit_profile():
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    return render_template("profile/edit.html", profile=profile)


@profile_bp.post("/edit")
@login_required
def edit_profile_post():
    bio = request.form.get("bio", "")
    availability = request.form.get("availability", "")

    visibility = request.form.get("visibility", "platform")
    request_policy = request.form.get("request_policy", "anyone")
    school = request.form.get("school", "").strip()

    show_email = True if request.form.get("show_email") == "on" else False

    if visibility not in ("platform", "private"):
        visibility = "platform"

    if request_policy not in ("anyone", "same_school_only"):
        request_policy = "anyone"

    profile = Profile.query.filter_by(user_id=current_user.id).first()
    if not profile:
        profile = Profile(user_id=current_user.id)
        db.session.add(profile)

    profile.bio = bio
    profile.availability = availability
    profile.visibility = visibility
    profile.request_policy = request_policy
    profile.school = school
    profile.show_email = show_email

    db.session.commit()

    flash("Profile updated.")
    return redirect(url_for("profile.view_profile"))


@profile_bp.post("/add-skill")
@login_required
def add_skill():
    skill_name = request.form.get("skill", "").strip().lower()
    skill_type = request.form.get("type")

    if not skill_name or skill_type not in ("offered", "sought"):
        flash("Invalid skill.")
        return redirect(url_for("profile.view_profile"))

    skill = Skill.query.filter_by(name=skill_name).first()
    if not skill:
        skill = Skill(name=skill_name)
        db.session.add(skill)
        db.session.commit()

    existing = UserSkill.query.filter_by(
        user_id=current_user.id,
        skill_id=skill.id,
        type=skill_type,
    ).first()

    if not existing:
        db.session.add(
            UserSkill(
                user_id=current_user.id,
                skill_id=skill.id,
                type=skill_type,
            )
        )
        db.session.commit()

    flash("Skill added.")
    return redirect(url_for("profile.view_profile"))


@profile_bp.post("/remove-skill")
@login_required
def remove_skill():
    us_id = request.form.get("id")
    us = UserSkill.query.filter_by(id=us_id, user_id=current_user.id).first()

    if us:
        db.session.delete(us)
        db.session.commit()

    flash("Skill removed.")
    return redirect(url_for("profile.view_profile"))


@profile_bp.get("/<int:user_id>")
@login_required
def public_profile(user_id):
    user = User.query.get_or_404(user_id)
    profile = Profile.query.filter_by(user_id=user.id).first()

    # Private profile: only owner or admin can view
    if profile and profile.visibility == "private":
        if current_user.id != user.id and getattr(current_user, "role", "") != "admin":
            flash("This profile is private.")
            return redirect(url_for("sessions.dashboard"))


    avg_rating, review_count, reviews = _get_mentor_rating_data(user.id)
    achievements = Achievement.query.filter_by(user_id=user.id).order_by(Achievement.created_at.desc()).all()

    return render_template(
        "profile/public.html",
        user=user,
        reviews=reviews[:5],  # show top 5 for polish
        avg_rating=avg_rating,
        review_count=review_count,
        achievements=achievements,
        profile=profile,
    )
