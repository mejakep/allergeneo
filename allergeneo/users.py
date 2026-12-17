"""User management (admins only). Users are admins or view-only, and are
archived, never deleted, so the audit log keeps pointing at real people."""
from __future__ import annotations

import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .extensions import db
from .helpers import get_or_404
from .models import ROLES, User

bp = Blueprint("users", __name__, url_prefix="/users")
bp.before_request(login_required(lambda: None))

MIN_PASSWORD = 10
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _find_by_email(email: str) -> User | None:
    return db.session.scalar(db.select(User).where(db.func.lower(User.email) == email.lower()))


def _apply_details(user: User, data) -> str | None:
    email = (data.get("email") or "").strip().lower()
    if not EMAIL_RE.match(email):
        return "Enter a valid email address."
    other = _find_by_email(email)
    if other is not None and other.id != user.id:
        return f"{email} already has an account{' (archived)' if other.archived else ''}."
    role = data.get("role") or user.role
    if role not in ROLES:
        return "Choose a role."
    if user.id is not None and user.id == current_user.id and role != user.role:
        return "You can't change your own role. Ask another admin to do it."
    user.email = email
    user.name = (data.get("name") or "").strip() or None
    user.role = role
    return None


def _password_error(data) -> str | None:
    password = data.get("password") or ""
    if len(password) < MIN_PASSWORD:
        return f"Passwords must be at least {MIN_PASSWORD} characters."
    if password != (data.get("confirm") or ""):
        return "Passwords must match."
    return None


@bp.route("/")
def index():
    show = request.args.get("show", "active")
    stmt = db.select(User).order_by(db.func.lower(db.func.coalesce(User.name, User.email)))
    if show == "archived":
        stmt = stmt.where(User.archived.is_(True))
    elif show != "all":
        stmt = stmt.where(User.archived.is_(False))
    return render_template("users/index.html", users=list(db.session.scalars(stmt)), show=show)


@bp.route("/new", methods=["GET", "POST"])
def new():
    user = User(email="", archived=False, role="viewer")
    if request.method == "POST":
        error = _apply_details(user, request.form) or _password_error(request.form)
        if error:
            flash(error, "error")
        else:
            user.set_password(request.form["password"])
            db.session.add(user)
            db.session.commit()
            flash(f"Added {user.display_name}. Give them their password so they can log in.", "success")
            return redirect(url_for("users.index"))
    return render_template("users/form.html", user=user, is_new=True, roles=ROLES)


@bp.route("/<int:user_id>", methods=["GET", "POST"])
def edit(user_id: int):
    user = get_or_404(User, user_id)
    if request.method == "POST":
        error = _apply_details(user, request.form)
        if error:
            db.session.rollback()
            flash(error, "error")
        else:
            db.session.commit()
            flash(f"Saved {user.display_name}.", "success")
            return redirect(url_for("users.edit", user_id=user.id))
    return render_template("users/form.html", user=user, is_new=False, roles=ROLES)


@bp.route("/<int:user_id>/password", methods=["POST"])
def set_password(user_id: int):
    user = get_or_404(User, user_id)
    error = _password_error(request.form)
    if error:
        flash(error, "error")
    else:
        user.set_password(request.form["password"])
        db.session.commit()
        flash(f"Set a new password for {user.display_name}.", "success")
    return redirect(url_for("users.edit", user_id=user.id))


@bp.route("/<int:user_id>/archive", methods=["POST"])
def archive(user_id: int):
    user = get_or_404(User, user_id)
    if user.id == current_user.id:
        flash("You can't archive yourself. Ask another user to do it.", "error")
        return redirect(url_for("users.edit", user_id=user.id))
    user.archived = True
    db.session.commit()
    flash(f"Archived {user.display_name}. They can no longer log in.", "success")
    return redirect(url_for("users.index"))


@bp.route("/<int:user_id>/restore", methods=["POST"])
def restore(user_id: int):
    user = get_or_404(User, user_id)
    user.archived = False
    db.session.commit()
    flash(f"Restored {user.display_name}. They can log in again.", "success")
    return redirect(url_for("users.edit", user_id=user.id))
