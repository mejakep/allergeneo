"""The everyday jobs: a product changes, a menu changes, a sheet is reprinted."""
import json
import re
import zlib

from allergeneo.models import AuditEntry, Equipment, MenuItem, Outlet, StockItem


def stock_by_name(db, name):
    return db.session.scalar(db.select(StockItem).where(StockItem.name == name))


def burger_at_diner(client, db, bun_ingredients="Wheat flour"):
    """A Bun stock item in a Burger, on the menu at Diner."""
    client.post("/stock/new", data={"name": "Bun", "ingredients_text": bun_ingredients})
    bun = stock_by_name(db, "Bun")
    client.post("/menu/new", data={"name": "Burger", "component": [str(bun.id)]})
    item = db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Burger"))
    outlet = Outlet(name="Diner")
    outlet.menu_items.append(item)
    db.session.add(outlet)
    db.session.commit()
    return bun, item, outlet


def page_count(pdf: bytes) -> int:
    """Pages in a PDF, looking inside compressed object streams too."""
    chunks = [pdf]
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        try:
            chunks.append(zlib.decompress(m.group(1)))
        except zlib.error:
            pass
    return sum(len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", c)) for c in chunks)


def prints(db):
    return db.session.scalars(db.select(AuditEntry).where(AuditEntry.action == "print")).all()


# ---- Phase 1: see what changes, then reprint ----

def test_save_then_shows_allergen_changes(logged_in, db):
    bun, _, _ = burger_at_diner(logged_in, db)
    r = logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Sesame seeds"})
    assert r.status_code == 302  # saved, no confirm step
    db.session.expire_all()
    assert len(stock_by_name(db, "Bun").ingredients) == 2
    page = logged_in.get(r.headers["Location"]).get_data(as_text=True)
    box = page.split('class="flash changes-box"', 1)[1].split("</div>", 1)[0]
    assert "Burger" in box and "at Diner" in box
    assert "now contains <strong>Sesame</strong>" in box
    assert "1 outlet to reprint" in page
    # Shown once, straight after saving.
    assert "changes-box" not in logged_in.get(r.headers["Location"]).get_data(as_text=True)


def test_save_says_when_no_allergens_change(logged_in, db):
    bun, _, _ = burger_at_diner(logged_in, db)
    r = logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Water"},
                       follow_redirects=True)
    assert "No allergens changed." in r.get_data(as_text=True)


def test_cooking_medium_change_shows_what_it_does(logged_in, db):
    logged_in.post("/stock/new", data={"name": "Fries", "ingredients_text": "Potato"})
    logged_in.post("/stock/new", data={"name": "Oil", "ingredients_text": "Rapeseed oil"})
    fries, oil = stock_by_name(db, "Fries"), stock_by_name(db, "Oil")
    logged_in.post("/menu/new", data={"name": "Chips", "component": [str(fries.id)]})
    item = db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Chips"))
    outlet = Outlet(name="Kiosk")
    outlet.menu_items.append(item)
    outlet.equipment.append(Equipment(name="Fryer", kind="fryer", medium=oil, stock_items=[fries]))
    db.session.add(outlet)
    db.session.commit()

    r = logged_in.post(f"/stock/{oil.id}", data={"name": "Oil", "ingredients_text": "Rapeseed oil, Soya oil"},
                       follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "Chips" in html and "now contains <strong>Soya</strong>" in html
    db.session.expire_all()
    assert len(stock_by_name(db, "Oil").ingredients) == 2


def test_unused_stock_shows_no_change_box(logged_in, db):
    logged_in.post("/stock/new", data={"name": "Spare", "ingredients_text": "Flour"})
    spare = stock_by_name(db, "Spare")
    r = logged_in.post(f"/stock/{spare.id}", data={"name": "Spare", "ingredients_text": "Flour, Egg"},
                       follow_redirects=True)
    assert "changes-box" not in r.get_data(as_text=True)


def test_reprint_prompt_after_a_change_then_print_clears_it(logged_in, db):
    bun, item, outlet = burger_at_diner(logged_in, db)
    page = logged_in.get(f"/stock/{bun.id}").get_data(as_text=True)
    assert "1 outlet to reprint" in page  # never printed

    r = logged_in.post("/print", data={"outlet": [str(outlet.id)], "format": "pdf"})
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data[:4] == b"%PDF"
    assert sorted(json.loads(e.after)["document"] for e in prints(db)) == ["ingredients", "matrix"]
    assert "to reprint" not in logged_in.get(f"/stock/{bun.id}").get_data(as_text=True)
    assert "to reprint" not in logged_in.get(f"/menu/{item.id}").get_data(as_text=True)

    logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Egg"})
    for url in (f"/stock/{bun.id}", f"/menu/{item.id}", f"/outlets/{outlet.id}"):
        assert "1 outlet to reprint" in logged_in.get(url).get_data(as_text=True), url


def test_both_documents_in_one_pdf(logged_in, db):
    _, _, outlet = burger_at_diner(logged_in, db)
    r = logged_in.get(f"/outlets/{outlet.id}/both.pdf")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    assert page_count(r.data) == 2  # matrix and ingredients, one page each
    assert len(prints(db)) == 2


def test_print_page_status(logged_in, db):
    _, _, outlet = burger_at_diner(logged_in, db)
    page = logged_in.get("/print").get_data(as_text=True)
    assert "1 outlet needs reprinting" in page and "Never printed" in page
    logged_in.get(f"/outlets/{outlet.id}/both.pdf")
    page = logged_in.get("/print").get_data(as_text=True)
    assert "Everything is up to date" in page and "Up to date" in page


def test_print_all_as_one_pdf(logged_in, db):
    burger_at_diner(logged_in, db)
    r = logged_in.post("/print", data={"only": "all", "format": "pdf"})
    assert r.mimetype == "application/pdf" and len(prints(db)) == 2


def test_menu_save_says_what_changed(logged_in, db):
    bun, item, _ = burger_at_diner(logged_in, db)
    logged_in.post("/stock/new", data={"name": "Cheese", "ingredients_text": "Milk"})
    cheese = stock_by_name(db, "Cheese")
    r = logged_in.post(f"/menu/{item.id}", data={"name": "Burger", "component": [str(bun.id), str(cheese.id)]},
                       follow_redirects=True)
    assert "Saved Burger. It now contains Milk." in r.get_data(as_text=True)


# ---- Phase 2: finding things ----

def test_search_finds_every_kind(logged_in, db):
    from allergeneo.models import Supplier
    bun, _, _ = burger_at_diner(logged_in, db)
    bun.supplier = Supplier(name="Bakery Bros")
    bun.product_code = "BB-77"
    db.session.commit()
    page = logged_in.get("/search?q=bur").get_data(as_text=True)
    assert "Menu items" in page and "Burger" in page
    page = logged_in.get("/search?q=bb-77").get_data(as_text=True)
    assert f'/stock/{bun.id}"' in page  # by product code
    page = logged_in.get("/search?q=bakery").get_data(as_text=True)
    assert "Suppliers" in page and "Stock items" in page  # the supplier, and stock by supplier
    assert "Nothing matches" in logged_in.get("/search?q=zzz").get_data(as_text=True)


def test_search_suggestions_json(logged_in, db):
    burger_at_diner(logged_in, db)
    data = logged_in.get("/search?format=json&q=din").get_json()
    assert data == [{"kind": "Outlets", "rows": [{"label": "Diner", "hint": "", "url": data[0]["rows"][0]["url"]}]}]
    assert logged_in.get("/search?format=json&q=d").get_json() == []  # too short


def test_search_skips_archived(logged_in, db):
    bun, _, _ = burger_at_diner(logged_in, db)
    logged_in.post("/stock/new", data={"name": "Old bun", "ingredients_text": "Flour"})
    stock_by_name(db, "Old bun").archived = True
    db.session.commit()
    page = logged_in.get("/search?q=bun").get_data(as_text=True).split("<h1>Search</h1>", 1)[1]
    assert f'/stock/{bun.id}"' in page and "Old bun" not in page


def test_dashboard_is_task_led(logged_in, db):
    burger_at_diner(logged_in, db)
    page = logged_in.get("/").get_data(as_text=True)
    for text in ("<h2>Stock items</h2>", "<h2>Outlet menus</h2>", "<h2>Print</h2>",
                 "Print 1 changed outlet<", 'id="stock-options"', 'id="outlet-options"'):
        assert text in page, text
    assert "?" not in page.split("<main", 1)[1].split('class="grid2 dash"', 1)[0].replace("?q=", "")


def test_nav_groups_admin_pages(logged_in):
    nav = logged_in.get("/").get_data(as_text=True).split("</nav>")[0]
    menu = nav.split('class="nav-more"', 1)[1]
    for url in ("/audit", "/users/", "/settings", "/keywords"):
        assert url in menu
    assert 'class="site-search"' in nav


# ---- Phase 3: the outlet page ----

def test_outlet_page_sections_and_equipment_summary(logged_in, db):
    bun, item, outlet = burger_at_diner(logged_in, db)
    outlet.equipment.append(Equipment(name="Grill 1", kind="other", stock_items=[bun]))
    db.session.commit()
    page = logged_in.get(f"/outlets/{outlet.id}").get_data(as_text=True)
    for sec in ("matrix", "menu", "equipment", "details"):
        assert f'<section id="{sec}" class="tab-panel">' in page
    assert "Menu (1)" in page and "Equipment (1)" in page
    assert '<details class="equipment-item">' in page and "cooks Bun" in page
    assert "both.pdf" in page


def test_create_menu_item_from_an_outlet(logged_in, db):
    bun, _, outlet = burger_at_diner(logged_in, db)
    page = logged_in.get(f"/menu/new?outlet={outlet.id}&name=Hot+dog").get_data(as_text=True)
    assert 'value="Hot dog"' in page and "added to <strong>Diner</strong>" in page
    r = logged_in.post("/menu/new", data={"name": "Hot dog", "outlet": str(outlet.id), "component": [str(bun.id)]})
    assert r.headers["Location"].endswith(f"/outlets/{outlet.id}#menu")
    db.session.expire_all()
    assert sorted(m.name for m in db.session.get(Outlet, outlet.id).menu_items) == ["Burger", "Hot dog"]


def test_quick_add_stock_from_a_menu_item(logged_in, db):
    r = logged_in.post("/stock/quick", json={"name": "Pesto", "ingredients_text": "Basil, Cashew nuts, Cheese (Milk)"})
    out = r.get_json()
    assert r.status_code == 200 and out["label"] == "Pesto"
    assert out["contains"] == ["Milk", "Tree nuts"]
    pesto = stock_by_name(db, "Pesto")
    assert [i.text for i in pesto.ingredients] == ["Basil", "Cashew nuts", "Cheese (Milk)"]
    assert pesto.last_checked is not None
    r = logged_in.post("/stock/quick", json={"name": "pesto"})
    assert r.status_code == 400 and "already a stock item" in r.get_json()["error"]
    assert db.session.scalar(db.select(AuditEntry).where(AuditEntry.entity_type == "StockItem",
                                                         AuditEntry.action == "create"))


# ---- Phase 4: phones ----

def test_lists_carry_labels_for_phone_cards(logged_in, db):
    from allergeneo.models import Supplier
    burger_at_diner(logged_in, db)
    db.session.add(Supplier(name="Bakery Bros"))
    db.session.commit()
    for url in ("/stock/", "/menu/", "/outlets/", "/suppliers/"):
        page = logged_in.get(url).get_data(as_text=True)
        assert 'class="list stack"' in page and "data-label=" in page, url


def test_extra_filters_fold_and_open_when_used(logged_in):
    page = logged_in.get("/stock/").get_data(as_text=True)
    assert 'class="filters" method="get"' in page and "filter-toggle" in page and ">Filters</button>" in page
    page = logged_in.get("/stock/?stale=12&problems=empty").get_data(as_text=True)
    assert 'class="filters open"' in page and "Filters (2)" in page


def test_tag_grid_ticks_are_labelled(logged_in, db):
    bun, _, _ = burger_at_diner(logged_in, db)
    page = logged_in.get(f"/stock/{bun.id}").get_data(as_text=True)
    assert '<span class="tag-name">Gluten</span>' in page and "Change tags" in page
    assert 'class="form-actions"' in page


def test_outlet_archive_lives_in_details(logged_in, db):
    _, _, outlet = burger_at_diner(logged_in, db)
    page = logged_in.get(f"/outlets/{outlet.id}").get_data(as_text=True)
    head, rest = page.split('<nav class="tabs"', 1)
    assert "Archive" not in head and "Archive" in rest.split('<section id="details"', 1)[1]


# ---- Phase 5: spec review ----

def test_review_steps_through_overdue_stock(logged_in, db):
    from datetime import date, timedelta
    old, older = date.today() - timedelta(days=400), date.today() - timedelta(days=800)
    db.session.add_all([StockItem(name="Fresh", last_checked=date.today()),
                        StockItem(name="Old", last_checked=old),
                        StockItem(name="Older", last_checked=older),
                        StockItem(name="Never")])
    db.session.commit()
    page = logged_in.get("/stock/review").get_data(as_text=True)
    assert "3 to review" in page and "<h2>Never</h2>" in page  # never checked comes first

    never = stock_by_name(db, "Never")
    r = logged_in.post(f"/stock/{never.id}/confirm", data={"skip": ""})
    assert r.headers["Location"].endswith("/stock/review")
    assert stock_by_name(db, "Never").last_checked == date.today()
    page = logged_in.get("/stock/review").get_data(as_text=True)
    assert "2 to review" in page and "<h2>Older</h2>" in page

    older_id = stock_by_name(db, "Older").id
    page = logged_in.get(f"/stock/review?skip={older_id}").get_data(as_text=True)
    assert "<h2>Old</h2>" in page and "1 skipped for now" in page
    assert stock_by_name(db, "Older").last_checked == older  # skipping changes nothing
    entry = db.session.scalars(db.select(AuditEntry).where(AuditEntry.entity_id == never.id,
                                                           AuditEntry.action == "update")).all()
    assert entry and "last_checked" in entry[-1].after


def test_review_done_and_update_returns_to_review(logged_in, db):
    from datetime import date, timedelta
    assert "All checked" in logged_in.get("/stock/review").get_data(as_text=True)
    db.session.add(StockItem(name="Old", last_checked=date.today() - timedelta(days=400)))
    db.session.commit()
    old = stock_by_name(db, "Old")
    page = logged_in.get(f"/stock/review?skip={old.id}").get_data(as_text=True)
    assert "That's all for now" in page
    page = logged_in.get(f"/stock/{old.id}?from=review&skip=").get_data(as_text=True)
    assert 'name="from" value="review"' in page
    r = logged_in.post(f"/stock/{old.id}", data={"name": "Old", "ingredients_text": "Flour",
                                                 "last_checked": date.today().isoformat(), "from": "review"})
    assert "/stock/review" in r.headers["Location"]


def test_dashboard_links_overdue_to_review(logged_in, db):
    from datetime import date, timedelta
    db.session.add(StockItem(name="Old", last_checked=date.today() - timedelta(days=400)))
    db.session.commit()
    assert 'href="/stock/review"' in logged_in.get("/").get_data(as_text=True)
