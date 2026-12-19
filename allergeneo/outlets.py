"""Outlet screens: details, menu and bulk cooking equipment."""
from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .documents import outlets_to_print
from .extensions import db
from .helpers import all_allergens, form_ids, form_str, get_or_404, phrases_by_allergen
from .models import Equipment, MenuItem, Outlet, StockItem
from .rollup import ingredient_lines, menu_item_profile

bp = Blueprint("outlets", __name__, url_prefix="/outlets")
bp.before_request(login_required(lambda: None))

EQUIPMENT_KINDS = ["fryer", "steamer", "oven", "other"]


def active_outlets() -> list[Outlet]:
    return list(db.session.scalars(db.select(Outlet).where(Outlet.archived.is_(False)).order_by(Outlet.name)))


def grouped_menu(outlet: Outlet) -> list[tuple[str, list[MenuItem]]]:
    groups: dict[str, list[MenuItem]] = {}
    for item in sorted(outlet.menu_items, key=lambda m: ((m.category or "Other").lower(), m.name.lower())):
        if not item.archived:
            groups.setdefault(item.category or "Other", []).append(item)
    return list(groups.items())


@bp.route("/")
def index():
    show = request.args.get("show", "active")
    stmt = db.select(Outlet).order_by(Outlet.name)
    if show == "archived":
        stmt = stmt.where(Outlet.archived.is_(True))
    elif show != "all":
        stmt = stmt.where(Outlet.archived.is_(False))
    return render_template("outlets/index.html", outlets=list(db.session.scalars(stmt)), show=show)


@bp.route("/new", methods=["GET", "POST"])
def new():
    if request.method == "POST":
        name = form_str("name")
        if not name:
            flash("Name is required.", "error")
        else:
            outlet = Outlet(name=name, site=form_str("site"), notes=form_str("notes"), statement=form_str("statement"))
            db.session.add(outlet)
            db.session.commit()
            flash(f"Created {outlet.name}. Now add its menu.", "success")
            return redirect(url_for("outlets.show", outlet_id=outlet.id))
    return render_template("outlets/new.html")


@bp.route("/<int:outlet_id>")
def show(outlet_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    menu = grouped_menu(outlet)
    profiles = {m.id: menu_item_profile(m, outlet) for _, items in menu for m in items}
    lines = {m.id: ingredient_lines(m, outlet) for _, items in menu for m in items}
    on_menu = {m.id for m in outlet.menu_items}
    addable = [{"id": m.id, "label": m.name, "hint": m.category or ""}
               for m in db.session.scalars(
                   db.select(MenuItem).where(MenuItem.archived.is_(False)).order_by(MenuItem.name))
               if m.id not in on_menu]
    # Stock used by this outlet's menu, offered first when assigning equipment.
    menu_stock = sorted({s.id: s for m in outlet.menu_items if not m.archived for s in m.stock_items}.values(),
                        key=lambda s: s.name.lower())
    all_stock = list(db.session.scalars(db.select(StockItem).where(StockItem.archived.is_(False)).order_by(StockItem.name)))
    return render_template(
        "outlets/show.html", outlet=outlet, menu=menu, profiles=profiles, lines=lines,
        addable=addable, menu_stock=menu_stock, all_stock=all_stock,
        allergens=all_allergens(), phrases=phrases_by_allergen(), kinds=EQUIPMENT_KINDS,
        other_outlets=[o for o in active_outlets() if o.id != outlet.id],
        to_print=outlets_to_print([outlet]) if current_user.is_admin else [],
    )


@bp.route("/<int:outlet_id>/details", methods=["POST"])
def update_details(outlet_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    outlet.name = form_str("name") or outlet.name
    outlet.site = form_str("site")
    outlet.notes = form_str("notes")
    outlet.statement = form_str("statement")
    db.session.commit()
    flash("Outlet details saved.", "success")
    return redirect(url_for("outlets.show", outlet_id=outlet.id) + "#details")


@bp.route("/<int:outlet_id>/menu/add", methods=["POST"])
def add_menu_item(outlet_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    item_id = request.form.get("menu_item", type=int)
    item = db.session.get(MenuItem, item_id) if item_id else None
    if item is None or item.archived:
        flash("Choose a menu item to add.", "error")
    elif item in outlet.menu_items:
        flash(f"{item.name} is already on the menu.", "info")
    else:
        outlet.menu_items.append(item)
        db.session.commit()
        flash(f"Added {item.name}.", "success")
    return redirect(url_for("outlets.show", outlet_id=outlet.id) + "#menu")


@bp.route("/<int:outlet_id>/menu/<int:item_id>/remove", methods=["POST"])
def remove_menu_item(outlet_id: int, item_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    item = get_or_404(MenuItem, item_id)
    if item in outlet.menu_items:
        outlet.menu_items.remove(item)
        db.session.commit()
        flash(f"Removed {item.name} from {outlet.name}.", "success")
    return redirect(url_for("outlets.show", outlet_id=outlet.id) + "#menu")


@bp.route("/<int:outlet_id>/copy", methods=["POST"])
def copy_from(outlet_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    source = get_or_404(Outlet, request.form.get("source", type=int))
    what = request.form.get("what", "menu")
    if what in ("menu", "both"):
        existing = {m.id for m in outlet.menu_items}
        outlet.menu_items.extend(m for m in source.menu_items if m.id not in existing and not m.archived)
    if what in ("equipment", "both"):
        names = {e.name for e in outlet.equipment}
        for eq in source.equipment:
            if eq.name in names:
                continue
            outlet.equipment.append(Equipment(name=eq.name, kind=eq.kind, medium=eq.medium,
                                              stock_items=list(eq.stock_items)))
    db.session.commit()
    flash(f"Copied {what if what != 'both' else 'menu and equipment'} from {source.name}.", "success")
    return redirect(url_for("outlets.show", outlet_id=outlet.id))


def _apply_equipment(eq: Equipment) -> None:
    eq.name = form_str("name") or eq.name or "Equipment"
    kind = form_str("kind")
    eq.kind = kind if kind in EQUIPMENT_KINDS else None
    medium_id = request.form.get("medium", type=int)
    eq.medium = db.session.get(StockItem, medium_id) if medium_id else None
    ids = set(form_ids("stock"))
    eq.stock_items = list(db.session.scalars(db.select(StockItem).where(StockItem.id.in_(ids)))) if ids else []


@bp.route("/<int:outlet_id>/equipment", methods=["POST"])
def add_equipment(outlet_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    eq = Equipment()
    with db.session.no_autoflush:
        _apply_equipment(eq)
    eq.outlet = outlet
    db.session.add(eq)
    db.session.commit()
    flash(f"Added {eq.name}.", "success")
    return redirect(url_for("outlets.show", outlet_id=outlet.id) + "#equipment")


@bp.route("/<int:outlet_id>/equipment/<int:eq_id>", methods=["POST"])
def update_equipment(outlet_id: int, eq_id: int):
    eq = get_or_404(Equipment, eq_id)
    if eq.outlet_id != outlet_id:
        return redirect(url_for("outlets.show", outlet_id=outlet_id))
    if request.form.get("delete"):
        name = eq.name
        db.session.delete(eq)
        db.session.commit()
        flash(f"Removed {name}.", "success")
    else:
        _apply_equipment(eq)
        db.session.commit()
        flash(f"Saved {eq.name}.", "success")
    return redirect(url_for("outlets.show", outlet_id=outlet_id) + "#equipment")


@bp.route("/<int:outlet_id>/archive", methods=["POST"])
def archive(outlet_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    outlet.archived = True
    db.session.commit()
    flash(f"Archived {outlet.name}.", "success")
    return redirect(url_for("outlets.index"))


@bp.route("/<int:outlet_id>/restore", methods=["POST"])
def restore(outlet_id: int):
    outlet = get_or_404(Outlet, outlet_id)
    outlet.archived = False
    db.session.commit()
    flash(f"Restored {outlet.name}.", "success")
    return redirect(url_for("outlets.show", outlet_id=outlet.id))
