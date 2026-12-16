"""Stock item screens (SPEC.md "Features and screens: Stock items")."""
from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from .extensions import db
from .helpers import all_allergens, form_date, form_ids, form_str, get_or_404, keyword_pairs
from .ingredients import match_allergens, split_ingredients
from .models import Allergen, Equipment, Ingredient, MenuItem, MenuItemComponent, Outlet, StockItem
from .rollup import stock_contains

bp = Blueprint("stock", __name__, url_prefix="/stock")
bp.before_request(login_required(lambda: None))


def where_used(stock: StockItem) -> dict:
    menu_items = list(db.session.scalars(
        db.select(MenuItem).join(MenuItemComponent)
        .where(MenuItemComponent.stock_item_id == stock.id).distinct().order_by(MenuItem.name)
    ))
    equipment = list(db.session.scalars(
        db.select(Equipment).where(
            (Equipment.medium_id == stock.id) | Equipment.stock_items.any(StockItem.id == stock.id)
        )
    ))
    outlets: dict[int, Outlet] = {}
    for item in menu_items:
        if item.archived:
            continue
        for o in item.outlets:
            if not o.archived:
                outlets[o.id] = o
    for eq in equipment:
        if not eq.outlet.archived:
            outlets[eq.outlet.id] = eq.outlet
    return {
        "menu_items": menu_items,
        "live_menu_items": [m for m in menu_items if not m.archived],
        "equipment": equipment,
        "outlets": sorted(outlets.values(), key=lambda o: o.name),
    }


def untagged_warnings(stock: StockItem, keywords) -> list[str]:
    """Ingredients that mention an allergen keyword but lack that tag."""
    names = {a.id: a.name for a in all_allergens()}
    warnings = []
    for ing in stock.ingredients:
        tagged = {a.id for a in ing.allergens}
        missing = match_allergens(ing.text, keywords) - tagged
        if missing:
            warnings.append(f"\u201c{ing.text}\u201d may contain {', '.join(sorted(names[m] for m in missing))} but isn't tagged.")
    return warnings


@bp.route("/")
def index():
    q = (request.args.get("q") or "").strip()
    show = request.args.get("show", "active")
    allergen_id = request.args.get("allergen", type=int)
    stale = request.args.get("stale", type=int)
    stmt = db.select(StockItem).order_by(StockItem.name)
    if show == "archived":
        stmt = stmt.where(StockItem.archived.is_(True))
    elif show != "all":
        stmt = stmt.where(StockItem.archived.is_(False))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(StockItem.name.ilike(like) | StockItem.supplier.ilike(like) | StockItem.product_code.ilike(like))
    if stale:
        cutoff = date.today() - timedelta(days=30 * stale)
        stmt = stmt.where((StockItem.last_checked.is_(None)) | (StockItem.last_checked < cutoff))
    items = list(db.session.scalars(stmt))
    if allergen_id:
        items = [s for s in items if any(a.id == allergen_id for a in stock_contains(s))
                 or any(a.id == allergen_id for a in s.may_contain)]
    return render_template("stock/index.html", items=items, q=q, show=show, stale=stale,
                           allergen_id=allergen_id, allergens=all_allergens(), contains=stock_contains)


def _apply_form(stock: StockItem) -> None:
    allergens = {a.id: a for a in all_allergens()}
    stock.name = form_str("name") or stock.name or "Untitled"
    stock.supplier = form_str("supplier")
    stock.product_code = form_str("product_code")
    stock.last_checked = form_date("last_checked")
    stock.notes = form_str("notes")
    stock.may_contain = [allergens[i] for i in form_ids("may_contain") if i in allergens]

    new_texts = split_ingredients(request.form.get("ingredients_text", ""))
    old_texts = [i.text for i in stock.ingredients]
    if new_texts != old_texts:
        # Keep tags for ingredients whose text is unchanged; auto-tag the rest.
        old_tags = {i.text: list(i.allergens) for i in stock.ingredients}
        keywords = keyword_pairs()
        stock.ingredients = []
        for pos, text in enumerate(new_texts):
            tags = old_tags.get(text)
            if tags is None:
                tags = [allergens[a] for a in sorted(match_allergens(text, keywords))]
            stock.ingredients.append(Ingredient(text=text, position=pos, allergens=tags))
    else:
        for pos, ing in enumerate(stock.ingredients):
            ing.allergens = [allergens[i] for i in form_ids(f"tag-{pos}") if i in allergens]


def _form_page(stock: StockItem, is_new: bool, impact=None):
    used = where_used(stock) if not is_new else None
    return render_template(
        "stock/form.html", stock=stock, is_new=is_new, allergens=all_allergens(),
        used=used, impact=impact, contains=stock_contains(stock) if not is_new else [],
        warnings=untagged_warnings(stock, keyword_pairs()) if not is_new else [],
        ingredients_text=", ".join(i.text for i in stock.ingredients),
        form=request.form if impact else None,
    )


@bp.route("/new", methods=["GET", "POST"])
def new():
    stock = StockItem(name="")
    if request.method == "POST":
        if not form_str("name"):
            flash("Name is required.", "error")
            return _form_page(stock, True)
        _apply_form(stock)
        db.session.add(stock)
        db.session.commit()
        flash(f"Created {stock.name}. Check the allergen tags below.", "success")
        return redirect(url_for("stock.edit", stock_id=stock.id))
    return _form_page(stock, True)


@bp.route("/<int:stock_id>", methods=["GET", "POST"])
def edit(stock_id: int):
    stock = get_or_404(StockItem, stock_id)
    if request.method == "POST":
        used = where_used(stock)
        if used["live_menu_items"] and not request.form.get("confirmed"):
            impact = {"menu_items": len(used["live_menu_items"]), "outlets": len(used["outlets"])}
            return _form_page(stock, False, impact=impact)
        _apply_form(stock)
        db.session.commit()
        flash(f"Saved {stock.name}.", "success")
        return redirect(url_for("stock.edit", stock_id=stock.id))
    return _form_page(stock, False)


@bp.route("/<int:stock_id>/archive", methods=["POST"])
def archive(stock_id: int):
    stock = get_or_404(StockItem, stock_id)
    used = where_used(stock)
    if used["live_menu_items"]:
        names = ", ".join(m.name for m in used["live_menu_items"])
        flash(f"{stock.name} is still used by: {names}. Remove it from those menu items first.", "error")
        return redirect(url_for("stock.edit", stock_id=stock.id))
    for eq in used["equipment"]:
        if eq.medium_id == stock.id:
            eq.medium = None
        eq.stock_items = [s for s in eq.stock_items if s.id != stock.id]
    stock.archived = True
    db.session.commit()
    flash(f"Archived {stock.name}.", "success")
    return redirect(url_for("stock.index"))


@bp.route("/<int:stock_id>/restore", methods=["POST"])
def restore(stock_id: int):
    stock = get_or_404(StockItem, stock_id)
    stock.archived = False
    db.session.commit()
    flash(f"Restored {stock.name}.", "success")
    return redirect(url_for("stock.edit", stock_id=stock.id))
