"""Menu item screens (SPEC.md "Features and screens: Menu items")."""
from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from .extensions import db
from .helpers import all_allergens, form_str, get_or_404, phrases_by_allergen, render_ingredient
from .models import MenuItem, MenuItemComponent, StockItem
from .rollup import ingredient_lines, menu_item_profile

bp = Blueprint("menu", __name__, url_prefix="/menu")
bp.before_request(login_required(lambda: None))

def categories() -> list[str]:
    return [c for c in db.session.scalars(
        db.select(MenuItem.category).where(MenuItem.category.is_not(None)).distinct().order_by(MenuItem.category)
    )]


def active_stock() -> list[StockItem]:
    return list(db.session.scalars(db.select(StockItem).where(StockItem.archived.is_(False)).order_by(StockItem.name)))


@bp.route("/")
def index():
    q = (request.args.get("q") or "").strip()
    show = request.args.get("show", "active")
    category = request.args.get("category") or None
    allergen_id = request.args.get("allergen", type=int)
    stmt = db.select(MenuItem).order_by(MenuItem.category, MenuItem.name)
    if show == "archived":
        stmt = stmt.where(MenuItem.archived.is_(True))
    elif show != "all":
        stmt = stmt.where(MenuItem.archived.is_(False))
    if q:
        stmt = stmt.where(MenuItem.name.ilike(f"%{q}%"))
    if category:
        stmt = stmt.where(MenuItem.category == category)
    items = list(db.session.scalars(stmt))
    profiles = {m.id: menu_item_profile(m) for m in items}
    if allergen_id:
        items = [m for m in items if allergen_id in profiles[m.id].contains or allergen_id in profiles[m.id].may_contain]
    return render_template("menu/index.html", items=items, profiles=profiles, q=q, show=show,
                           category=category, categories=categories(), allergens=all_allergens(),
                           allergen_id=allergen_id)


def _apply_form(item: MenuItem) -> list[str]:
    errors = []
    item.name = form_str("name") or item.name
    item.category = form_str("category")
    item.description = form_str("description")
    stock_ids = []
    for raw in request.form.getlist("component"):
        try:
            sid = int(raw)
        except ValueError:
            continue
        if sid not in stock_ids:
            stock_ids.append(sid)
    if not stock_ids:
        errors.append("Add at least one stock item.")
    stocks = {s.id: s for s in db.session.scalars(db.select(StockItem).where(StockItem.id.in_(stock_ids)))}
    existing = {c.stock_item_id: c for c in item.components}
    new_components = []
    for pos, sid in enumerate(stock_ids):
        if sid not in stocks:
            continue
        comp = existing.get(sid) or MenuItemComponent(stock_item=stocks[sid])
        comp.position = pos
        new_components.append(comp)
    item.components = new_components
    return errors


def _form_page(item: MenuItem, is_new: bool, outlet=None):
    from flask_login import current_user

    from .documents import outlets_to_print

    outlet_profiles = []
    if not is_new:
        for outlet in sorted(item.outlets, key=lambda o: o.name):
            if outlet.archived:
                continue
            outlet_profiles.append((outlet, menu_item_profile(item, outlet)))
    return render_template(
        "menu/form.html", item=item, is_new=is_new,
        stock_options=[{"id": s.id, "label": s.name, "hint": s.supplier.name if s.supplier else ""}
                       for s in active_stock()],
        categories=categories(), profile=menu_item_profile(item) if item.components else None,
        lines=ingredient_lines(item), render_ingredient=render_ingredient,
        phrases=phrases_by_allergen(), outlet_profiles=outlet_profiles, allergens=all_allergens(),
        to_print=outlets_to_print(item.outlets) if not is_new and current_user.is_admin else [],
        for_outlet=outlet,
    )


@bp.route("/new", methods=["GET", "POST"])
def new():
    from .models import Outlet

    item = MenuItem(name=(request.args.get("name") or "").strip()[:200])
    # Started from an outlet's menu: add the new item there once it's saved.
    outlet_id = request.values.get("outlet", type=int)
    outlet = db.session.get(Outlet, outlet_id) if outlet_id else None
    if outlet is not None and outlet.archived:
        outlet = None
    if request.method == "POST":
        if not form_str("name"):
            flash("Name is required.", "error")
            return _form_page(item, True, outlet)
        errors = _apply_form(item)
        if errors:
            for e in errors:
                flash(e, "error")
            return _form_page(item, True, outlet)
        db.session.add(item)
        if outlet is not None:
            outlet.menu_items.append(item)
        db.session.commit()
        if outlet is not None:
            flash(f"Created {item.name} and added it to {outlet.name}.", "success")
            return redirect(url_for("outlets.show", outlet_id=outlet.id) + "#menu")
        flash(f"Created {item.name}.", "success")
        return redirect(url_for("menu.edit", item_id=item.id))
    return _form_page(item, True, outlet)


@bp.route("/<int:item_id>", methods=["GET", "POST"])
def edit(item_id: int):
    item = get_or_404(MenuItem, item_id)
    if request.method == "POST":
        from .stock import describe_change

        def sets():
            p = menu_item_profile(item)
            return frozenset(p.contains), frozenset(p.may_contain)

        before = sets()
        with db.session.no_autoflush:
            errors = _apply_form(item)
            after = sets()
        if errors:
            db.session.rollback()
            for e in errors:
                flash(e, "error")
            return redirect(url_for("menu.edit", item_id=item.id))
        db.session.commit()
        parts = describe_change(before, after, {a.id: a for a in all_allergens()})
        change = "; ".join(f"{label} {', '.join(names)}" for label, names in parts)
        flash(f"Saved {item.name}." + (f" It {change}." if change else ""), "success")
        return redirect(url_for("menu.edit", item_id=item.id))
    return _form_page(item, False)


@bp.route("/<int:item_id>/duplicate", methods=["POST"])
def duplicate(item_id: int):
    src = get_or_404(MenuItem, item_id)
    copy = MenuItem(name=f"{src.name} (copy)", category=src.category, description=src.description)
    copy.components = [MenuItemComponent(stock_item=c.stock_item, position=c.position) for c in src.components]
    db.session.add(copy)
    db.session.commit()
    flash(f"Duplicated as {copy.name}. It isn't on any outlet's menu yet.", "success")
    return redirect(url_for("menu.edit", item_id=copy.id))


@bp.route("/<int:item_id>/archive", methods=["POST"])
def archive(item_id: int):
    item = get_or_404(MenuItem, item_id)
    item.archived = True
    item.outlets = []
    db.session.commit()
    flash(f"Archived {item.name} and removed it from all outlet menus.", "success")
    return redirect(url_for("menu.index"))


@bp.route("/<int:item_id>/restore", methods=["POST"])
def restore(item_id: int):
    item = get_or_404(MenuItem, item_id)
    item.archived = False
    db.session.commit()
    flash(f"Restored {item.name}. Add it back to outlet menus as needed.", "success")
    return redirect(url_for("menu.edit", item_id=item.id))
