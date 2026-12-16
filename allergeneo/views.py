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


@bp.route("/audit")
@login_required
def audit():
    import json

    from flask import request

    from .models import AuditEntry

    entity = request.args.get("entity") or None
    entity_id = request.args.get("id", type=int)
    action = request.args.get("action") or None
    by_user = request.args.get("user", type=int)
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 50
    stmt = db.select(AuditEntry).order_by(AuditEntry.id.desc())
    if entity:
        stmt = stmt.where(AuditEntry.entity_type == entity)
    if entity_id:
        stmt = stmt.where(AuditEntry.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditEntry.action == action)
    if by_user:
        stmt = stmt.where(AuditEntry.user_id == by_user)
    date_from = request.args.get("from") or None
    date_to = request.args.get("to") or None
    if date_from:
        stmt = stmt.where(AuditEntry.timestamp >= date_from)
    if date_to:
        stmt = stmt.where(AuditEntry.timestamp < f"{date_to} 23:59:59.999999")
    entries = list(db.session.scalars(stmt.limit(per_page + 1).offset((page - 1) * per_page)))
    has_more = len(entries) > per_page
    entries = entries[:per_page]
    entity_types = list(db.session.scalars(db.select(AuditEntry.entity_type).distinct().order_by(AuditEntry.entity_type)))
    actions = list(db.session.scalars(db.select(AuditEntry.action).distinct().order_by(AuditEntry.action)))

    def diff(e):
        before = json.loads(e.before) if e.before else {}
        after = json.loads(e.after) if e.after else {}
        keys = [k for k in dict.fromkeys(list(before) + list(after)) if k not in ("id", "created_at", "updated_at")]
        return [(k, before.get(k), after.get(k)) for k in keys]

    return render_template("audit.html", entries=entries, diff=diff, page=page, has_more=has_more,
                           entity=entity, entity_id=entity_id, action=action, entity_types=entity_types,
                           actions=actions, date_from=date_from, date_to=date_to, by_user=by_user)
