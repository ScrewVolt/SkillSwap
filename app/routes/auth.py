from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user

from app import db
from app.models import User

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

@auth_bp.get("/register")
def register():
    return render_template("auth/register.html", title="Register")

@auth_bp.post("/register")
def register_post():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not name or not email or not password:
        flash("All fields are required.")
        return redirect(url_for("auth.register"))

    if User.query.filter_by(email=email).first():
        flash("Email already registered.")
        return redirect(url_for("auth.register"))

    user = User(name=name, email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    flash("Account created! Please log in.")
    return redirect(url_for("auth.login"))

@auth_bp.get("/login")
def login():
    return render_template("auth/login.html", title="Login")

@auth_bp.post("/login")
def login_post():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        flash("Invalid email or password.")
        return redirect(url_for("auth.login"))

    if not user.active:
        flash("This account has been deactivated.")
        return redirect(url_for("auth.login"))

    login_user(user)
    flash("Logged in!")
    return redirect(url_for("main.home"))

@auth_bp.get("/logout")
def logout():
    logout_user()
    flash("Logged out.")
    return redirect(url_for("main.home"))
