"""Supplier list, editing, and quick-add from the stock item form."""
from __future__ import annotations

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required

from .extensions import db
from .helpers import form_str, get_or_404
from .models import StockItem, Supplier

bp = Blueprint("suppliers", __name__, url_prefix="/suppliers")
bp.before_request(login_required(lambda: None))

FIELDS = ("address", "email", "phone", "website")


def _find_by_name(name: str) -> Supplier | None:
    return db.session.scalar(db.select(Supplier).where(db.func.lower(Supplier.name) == name.lower()))


def _apply(supplier: Supplier, data) -> str | None:
    name = (data.get("name") or "").strip()
    if not name:
        return "Supplier name is required."
    other = _find_by_name(name)
    if other is not None and other.id != supplier.id:
        return f"A supplier called \u201c{other.name}\u201d already exists."
    supplier.name = name
    for f in FIELDS:
        value = (data.get(f) or "").strip()
        setattr(supplier, f, value or None)
    return None


@bp.route("/")
def index():
    q = (request.args.get("q") or "").strip()
    stmt = db.select(Supplier).order_by(Supplier.name)
    if q:
        stmt = stmt.where(Supplier.name.ilike(f"%{q}%"))
    suppliers = list(db.session.scalars(stmt))
    counts = dict(db.session.execute(
        db.select(StockItem.supplier_id, db.func.count(StockItem.id))
        .where(StockItem.archived.is_(False)).group_by(StockItem.supplier_id)).all())
    return render_template("suppliers/index.html", suppliers=suppliers, counts=counts, q=q)


@bp.route("/new", methods=["GET", "POST"])
def new():
    supplier = Supplier(name="")
    if request.method == "POST":
        error = _apply(supplier, request.form)
        if error:
            flash(error, "error")
        else:
            db.session.add(supplier)
            db.session.commit()
            flash(f"Added {supplier.name}.", "success")
            return redirect(url_for("suppliers.index"))
    return render_template("suppliers/form.html", supplier=supplier, is_new=True)


@bp.route("/quick", methods=["POST"])
def quick_add():
    """Create a supplier from the stock item form's pop-up; returns JSON."""
    data = request.get_json(silent=True) or request.form
    supplier = Supplier(name="")
    error = _apply(supplier, data)
    if error:
        existing = _find_by_name((data.get("name") or "").strip())
        if existing is not None:
            return jsonify({"id": existing.id, "label": existing.name, "existing": True})
        return jsonify({"error": error}), 400
    db.session.add(supplier)
    db.session.commit()
    return jsonify({"id": supplier.id, "label": supplier.name})


@bp.route("/<int:supplier_id>", methods=["GET", "POST"])
def edit(supplier_id: int):
    supplier = get_or_404(Supplier, supplier_id)
    if request.method == "POST":
        error = _apply(supplier, request.form)
        if error:
            db.session.rollback()
            flash(error, "error")
        else:
            db.session.commit()
            flash(f"Saved {supplier.name}.", "success")
            return redirect(url_for("suppliers.edit", supplier_id=supplier.id))
    stock = list(db.session.scalars(
        db.select(StockItem).where(StockItem.supplier_id == supplier.id).order_by(StockItem.name)))
    return render_template("suppliers/form.html", supplier=supplier, is_new=False, stock=stock)
