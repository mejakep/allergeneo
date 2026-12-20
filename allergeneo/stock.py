"""Stock item screens (SPEC.md "Features and screens: Stock items")."""
from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from .extensions import db
from .helpers import all_allergens, form_date, form_ids, form_str, get_or_404, keyword_pairs
from .ingredients import match_allergens, split_ingredients
from .models import Allergen, Equipment, Ingredient, MenuItem, MenuItemComponent, Outlet, StockItem, Supplier
from .rollup import menu_item_profile, stock_contains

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


def allergen_snapshot(stock: StockItem, outlets) -> tuple:
    """What a stock item and every menu item at the given outlets contain
    and may contain, as allergen ids, for comparing before and after a save."""
    own = (frozenset(a.id for a in stock_contains(stock)), frozenset(a.id for a in stock.may_contain))
    rows = {}
    for outlet in outlets:
        for item in outlet.menu_items:
            if not item.archived:
                p = menu_item_profile(item, outlet)
                rows[(outlet, item)] = (frozenset(p.contains), frozenset(p.may_contain))
    return own, rows


def describe_change(before: tuple, after: tuple, allergens: dict[int, Allergen]) -> list[tuple[str, list[str]]]:
    """[("now contains", ["Sesame"]), ...] for one contains/may-contain pair."""
    (bc, bm), (ac, am) = before, after
    out = []
    for label, ids in (("now contains", ac - bc), ("no longer contains", bc - ac),
                       ("now may contain", am - bm - ac), ("no longer may contain", bm - am - ac)):
        if ids:
            out.append((label, [allergens[i].name for i in sorted(ids, key=lambda i: allergens[i].display_order)]))
    return out


def allergen_changes(stock: StockItem, before: tuple, after: tuple) -> list[tuple]:
    """Rows of (name, outlet names, changes), the stock item itself first,
    then each menu item whose allergens change, grouping outlets where the
    change is the same."""
    allergens = {a.id: a for a in all_allergens()}
    out = []
    own = describe_change(before[0], after[0], allergens)
    if own:
        out.append((stock.name or "This stock item", [], own))
    grouped: dict[tuple, list[str]] = {}
    for (outlet, item), was in before[1].items():
        parts = describe_change(was, after[1].get((outlet, item), was), allergens)
        if parts:
            key = (item.name, tuple((label, tuple(names)) for label, names in parts))
            grouped.setdefault(key, []).append(outlet.name)
    for (name, parts), outlets in sorted(grouped.items()):
        out.append((name, sorted(outlets), [(label, list(names)) for label, names in parts]))
    return out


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
    problems = request.args.get("problems") or ""
    stmt = db.select(StockItem).order_by(StockItem.name)
    if show == "archived":
        stmt = stmt.where(StockItem.archived.is_(True))
    elif show != "all":
        stmt = stmt.where(StockItem.archived.is_(False))
    if q:
        like = f"%{q}%"
        stmt = stmt.outerjoin(Supplier).where(
            StockItem.name.ilike(like) | Supplier.name.ilike(like) | StockItem.product_code.ilike(like))
    if stale:
        cutoff = date.today() - timedelta(days=30 * stale)
        stmt = stmt.where((StockItem.last_checked.is_(None)) | (StockItem.last_checked < cutoff))
    items = list(db.session.scalars(stmt))
    if problems == "untagged":
        keywords = keyword_pairs()
        items = [s for s in items if untagged_warnings(s, keywords)]
    elif problems == "empty":
        items = [s for s in items if not s.ingredients]
    if allergen_id:
        items = [s for s in items if any(a.id == allergen_id for a in stock_contains(s))
                 or any(a.id == allergen_id for a in s.may_contain)]
    return render_template("stock/index.html", items=items, q=q, show=show, stale=stale, problems=problems,
                           allergen_id=allergen_id, allergens=all_allergens(), contains=stock_contains)


def _rejoin_known(parts: list[str], known) -> list[str]:
    """An ingredient reworded in the grid may itself contain a comma
    ("Spice mix, ground"). Splitting the text box would cut it in two and
    lose its tags, so glue consecutive parts back together where they
    spell out an ingredient we already have."""
    longest = max((t.count(",") + 1 for t in known), default=1)
    out, i = [], 0
    while i < len(parts):
        for k in range(min(longest, len(parts) - i), 1, -1):
            joined = ", ".join(parts[i:i + k])
            if joined in known:
                out.append(joined)
                i += k
                break
        else:
            out.append(parts[i])
            i += 1
    return out


def _apply_form(stock: StockItem) -> None:
    allergens = {a.id: a for a in all_allergens()}
    stock.name = form_str("name") or stock.name or "Untitled"
    supplier_id = request.form.get("supplier_id", type=int)
    stock.supplier = db.session.get(Supplier, supplier_id) if supplier_id else None
    stock.product_code = form_str("product_code")
    stock.last_checked = form_date("last_checked")
    stock.notes = form_str("notes")
    stock.may_contain = [allergens[i] for i in form_ids("may_contain") if i in allergens]

    textarea = request.form.get("ingredients_text", "").strip()
    # The tag grid: one row per ingredient, with editable text and tag ticks.
    count = request.form.get("ing_count", type=int) or 0
    grid = []
    for pos in range(count):
        text = (request.form.get(f"ing-text-{pos}") or "").strip()
        if text:
            grid.append((text, [allergens[i] for i in form_ids(f"tag-{pos}") if i in allergens]))

    if grid and textarea == ", ".join(t for t, _ in grid):
        # The grid is in step with the text box: take texts and tags from it.
        rows = grid
    else:
        # The text box was edited: re-split it, keeping tags for ingredients
        # whose text is unchanged and auto-tagging the rest.
        known = {i.text: list(i.allergens) for i in stock.ingredients}
        known.update({t: tags for t, tags in grid})
        keywords = keyword_pairs()
        rows = []
        for text in _rejoin_known(split_ingredients(textarea), known):
            tags = known.get(text)
            if tags is None:
                tags = [allergens[a] for a in sorted(match_allergens(text, keywords))]
            rows.append((text, tags))

    existing = list(stock.ingredients)
    if [i.text for i in existing] == [t for t, _ in rows]:
        for ing, (_, tags) in zip(existing, rows):
            ing.allergens = tags
    else:
        stock.ingredients = [Ingredient(text=t, position=pos, allergens=tags) for pos, (t, tags) in enumerate(rows)]


def _form_page(stock: StockItem, is_new: bool):
    from flask_login import current_user

    from .documents import outlets_to_print

    used = where_used(stock) if not is_new else None
    from flask import session

    to_print = outlets_to_print(used["outlets"]) if used and current_user.is_admin else []
    changes = session.pop("stock_changes", None)
    if not changes or is_new or changes.get("id") != stock.id:
        changes = None
    return render_template(
        "stock/form.html", stock=stock, is_new=is_new, allergens=all_allergens(),
        used=used, changes=changes, contains=stock_contains(stock) if not is_new else [],
        warnings=untagged_warnings(stock, keyword_pairs()) if not is_new else [],
        ingredients_text=", ".join(i.text for i in stock.ingredients),
        form=None, today=date.today(),
        supplier_options=supplier_options(), to_print=to_print,
    )


def supplier_options() -> list[dict]:
    return [{"id": s.id, "label": s.name}
            for s in db.session.scalars(db.select(Supplier).order_by(Supplier.name))]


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


REVIEW_DAYS = 365


def overdue_stock() -> list[StockItem]:
    """Active stock not checked against the supplier spec for a year, oldest first."""
    cutoff = date.today() - timedelta(days=REVIEW_DAYS)
    items = db.session.scalars(db.select(StockItem).where(
        StockItem.archived.is_(False),
        StockItem.last_checked.is_(None) | (StockItem.last_checked < cutoff)))
    return sorted(items, key=lambda s: (s.last_checked or date.min, s.name.lower()))


def _skipped() -> list[int]:
    out = []
    for part in (request.values.get("skip") or "").split(","):
        if part.strip().isdigit():
            out.append(int(part))
    return out


@bp.route("/review")
def review():
    """Step through overdue stock one at a time: confirm, update or skip."""
    from .helpers import phrases_by_allergen, render_ingredient

    overdue = overdue_stock()
    skipped = _skipped()
    queue = [s for s in overdue if s.id not in skipped]
    stock = queue[0] if queue else None
    used = where_used(stock) if stock else None
    return render_template(
        "stock/review.html", stock=stock, used=used, remaining=len(queue), total=len(overdue),
        skipped=skipped, skip_next=",".join(str(i) for i in skipped + ([stock.id] if stock else [])),
        contains=stock_contains(stock) if stock else [], render_ingredient=render_ingredient,
        phrases=phrases_by_allergen(), months=REVIEW_DAYS // 30)


@bp.route("/<int:stock_id>/confirm", methods=["POST"])
def confirm_checked(stock_id: int):
    """'Still correct': the supplier spec matches, so record today's check."""
    stock = get_or_404(StockItem, stock_id)
    stock.last_checked = date.today()
    db.session.commit()
    flash(f"Recorded {stock.name} as checked today.", "success")
    skip = request.form.get("skip") or ""
    return redirect(url_for("stock.review", skip=skip) if skip else url_for("stock.review"))


@bp.route("/read-label", methods=["POST"])
def read_label_text():
    """Find the ingredients, may-contain warning and allergy advice in
    pasted or photographed label text; returns JSON for static/label.js."""
    from flask import jsonify

    from .label import read_label

    data = request.get_json(silent=True) or request.form
    r = read_label(data.get("text") or "", keyword_pairs())
    names = {a.id: a.name for a in all_allergens()}
    named = lambda ids: [{"id": i, "name": names[i]} for i in ids if i in names]  # noqa: E731
    return jsonify({
        "ingredients": r.ingredients, "changed": r.changed, "removed": r.removed,
        "may_contain": named(r.may_contain), "may_contain_text": r.may_contain_text,
        "declared": named(r.declared), "declared_text": r.declared_text,
        "missing": named(r.missing), "unlisted": named(r.unlisted), "joined": r.joined,
    })


@bp.route("/quick", methods=["POST"])
def quick_add():
    """Create a stock item from the menu item form's pop-up; returns JSON."""
    from flask import jsonify

    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required."}), 400
    clash = db.session.scalar(db.select(StockItem).where(
        db.func.lower(StockItem.name) == name.lower(), StockItem.archived.is_(False)))
    if clash is not None:
        return jsonify({"error": f"There's already a stock item called {clash.name}. Pick it from the list."}), 400
    allergens = {a.id: a for a in all_allergens()}
    keywords = keyword_pairs()
    stock = StockItem(name=name, last_checked=date.today())
    may = data.get("may_contain") or []
    if isinstance(may, (str, int)):
        may = [may]
    stock.may_contain = [allergens[int(i)] for i in may if str(i).isdigit() and int(i) in allergens]
    for pos, text in enumerate(split_ingredients(data.get("ingredients_text") or "")):
        stock.ingredients.append(Ingredient(
            text=text, position=pos, allergens=[allergens[a] for a in sorted(match_allergens(text, keywords))]))
    db.session.add(stock)
    db.session.commit()
    return jsonify({"id": stock.id, "label": stock.name, "url": url_for("stock.edit", stock_id=stock.id),
                    "contains": [a.name for a in stock_contains(stock)]})


@bp.route("/<int:stock_id>", methods=["GET", "POST"])
def edit(stock_id: int):
    stock = get_or_404(StockItem, stock_id)
    if request.method == "POST":
        # Saves go straight through. What changed for allergens is shown on
        # the page after saving, next to the prompt to reprint.
        from flask import session

        used = where_used(stock)
        before = allergen_snapshot(stock, used["outlets"])
        _apply_form(stock)
        db.session.commit()
        changes = allergen_changes(stock, before, allergen_snapshot(stock, used["outlets"]))
        if used["live_menu_items"] or used["outlets"]:
            session["stock_changes"] = {"id": stock.id, "rows": changes[:25], "more": max(0, len(changes) - 25)}
        flash(f"Saved {stock.name}.", "success")
        if request.form.get("from") == "review":
            return redirect(url_for("stock.review", skip=request.form.get("skip") or None))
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
