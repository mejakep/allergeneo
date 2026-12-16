from flask import Blueprint, render_template
from flask_login import login_required

from .extensions import db
from .models import MenuItem, Outlet, StockItem

bp = Blueprint("main", __name__)


@bp.route("/")
@login_required
def dashboard():
    counts = {
        "stock": db.session.scalar(db.select(db.func.count(StockItem.id)).where(StockItem.archived.is_(False))),
        "menu": db.session.scalar(db.select(db.func.count(MenuItem.id)).where(MenuItem.archived.is_(False))),
        "outlets": db.session.scalar(db.select(db.func.count(Outlet.id)).where(Outlet.archived.is_(False))),
    }
    return render_template("dashboard.html", counts=counts)


@bp.route("/healthz")
def healthz():
    db.session.execute(db.text("SELECT 1"))
    return {"status": "ok"}
