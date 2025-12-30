from datetime import datetime, timedelta, date
from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Notification

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


def _group_notifications(items):
    """Group into Today / Yesterday / Older (by local server date)."""
    today = date.today()
    yesterday = today - timedelta(days=1)

    groups = {"Today": [], "Yesterday": [], "Older": []}

    for n in items:
        d = n.created_at.date()
        if d == today:
            groups["Today"].append(n)
        elif d == yesterday:
            groups["Yesterday"].append(n)
        else:
            groups["Older"].append(n)

    # remove empty groups for cleaner UI
    return [(k, v) for k, v in groups.items() if v]


@notifications_bp.get("/")
@login_required
def index():
    items = (
        Notification.query
        .filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(80)
        .all()
    )

    unread_count = (
        Notification.query
        .filter_by(user_id=current_user.id, is_read=False)
        .count()
    )

    grouped = _group_notifications(items)
    return render_template("notifications/index.html", grouped=grouped, unread_count=unread_count)


@notifications_bp.get("/open/<int:notification_id>")
@login_required
def open_notification(notification_id):
    n = Notification.query.get_or_404(notification_id)

    if n.user_id != current_user.id:
        flash("Not authorized.")
        return redirect(url_for("notifications.index"))

    n.is_read = True
    db.session.commit()

    if n.link:
        return redirect(n.link)

    return redirect(url_for("notifications.index"))


@notifications_bp.post("/mark-all-read")
@login_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    flash("All notifications marked as read.")
    return redirect(url_for("notifications.index"))
