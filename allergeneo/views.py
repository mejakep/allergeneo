from flask import Blueprint, render_template, url_for
from flask_login import login_required

from .extensions import db
from .models import MenuItem, Outlet, StockItem

bp = Blueprint("main", __name__)


@bp.route("/")
@login_required
def dashboard():
    from datetime import date, timedelta

    from . import documents
    from .helpers import keyword_pairs
    from .models import AuditEntry
    from .stock import untagged_warnings

    stock = list(db.session.scalars(db.select(StockItem).where(StockItem.archived.is_(False))))
    menu = list(db.session.scalars(db.select(MenuItem).where(MenuItem.archived.is_(False))))
    outlets = list(db.session.scalars(
        db.select(Outlet).where(Outlet.archived.is_(False)).order_by(Outlet.name)))
    counts = {"stock": len(stock), "menu": len(menu), "outlets": len(outlets)}

    keywords = keyword_pairs()
    cutoff = date.today() - timedelta(days=365)
    unprinted = [o for o in outlets if o.menu_items
                 and documents.content_fingerprint(o) != documents.last_printed_ref(o)]
    attention = [  # (count, text, link); only non-zero rows are shown
        (len(unprinted), "outlet{s} with documents that changed since last printed", url_for("admin.print_all")),
        (sum(1 for s in stock if untagged_warnings(s, keywords)),
         "stock item{s} mentioning an allergen that isn't tagged", url_for("stock.index", problems="untagged")),
        (sum(1 for s in stock if not s.ingredients),
         "stock item{s} with no ingredients", url_for("stock.index", problems="empty")),
        (sum(1 for s in stock if s.last_checked is None or s.last_checked < cutoff),
         "stock item{s} not checked against the supplier spec for a year", url_for("stock.index", stale=12)),
        (sum(1 for o in outlets if not o.menu_items),
         "outlet{s} with nothing on the menu", url_for("outlets.index")),
    ]
    attention = [(n, text.replace("{s}", "" if n == 1 else "s"), link) for n, text, link in attention if n]

    recent = list(db.session.scalars(
        db.select(AuditEntry)
        .where(AuditEntry.entity_type.in_(list(_RECORD_ENDPOINTS) + ["Settings"]),
               AuditEntry.action.not_in(("login", "logout", "login_failed")))
        .order_by(AuditEntry.id.desc()).limit(8)))
    return render_template("dashboard.html", counts=counts, attention=attention, recent=recent, outlets=outlets,
                           record_url=record_url, local_time=documents.local_time)


_RECORD_ENDPOINTS = {
    "StockItem": ("stock.edit", "stock_id"), "MenuItem": ("menu.edit", "item_id"),
    "Outlet": ("outlets.show", "outlet_id"), "Supplier": ("suppliers.edit", "supplier_id"),
    "User": ("users.edit", "user_id"),
}


def record_url(entry) -> str:
    """Link an audit entry to the record itself where there's a page for it."""
    target = _RECORD_ENDPOINTS.get(entry.entity_type)
    if target and entry.entity_id and entry.action != "delete":
        return url_for(target[0], **{target[1]: entry.entity_id})
    return url_for("main.audit", entity=entry.entity_type, id=entry.entity_id)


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
