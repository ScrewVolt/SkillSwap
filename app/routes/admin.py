from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user

from app.extensions import db
from app.models import User, Session, AdminLog

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def require_admin():
    if not current_user.is_authenticated or current_user.role != "admin":
        abort(403)

@admin_bp.get("/")
@login_required
def dashboard():
    require_admin()

    users = User.query.order_by(User.created_at.desc()).all()
    sessions = Session.query.order_by(Session.created_at.desc()).limit(30).all()
    logs = AdminLog.query.order_by(AdminLog.created_at.desc()).limit(30).all()

    return render_template("admin/dashboard.html", users=users, sessions=sessions, logs=logs)

@admin_bp.post("/toggle-user")
@login_required
def toggle_user():
    require_admin()

    user_id = request.form.get("user_id")
    if not user_id:
        flash("Missing user id.")
        return redirect(url_for("admin.dashboard"))

    user = User.query.get(int(user_id))
    if not user:
        flash("User not found.")
        return redirect(url_for("admin.dashboard"))

    if user.id == current_user.id:
        flash("You cannot deactivate yourself.")
        return redirect(url_for("admin.dashboard"))

    # toggle active
    user.active = not user.active

    action = "Reactivated user" if user.active else "Deactivated user"
    db.session.add(AdminLog(
        admin_id=current_user.id,
        action=action,
        target=f"user_id={user.id} email={user.email}"
    ))

    db.session.commit()
    flash(f"{action}: {user.email}")
    return redirect(url_for("admin.dashboard"))
