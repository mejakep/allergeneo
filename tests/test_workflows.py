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

def test_confirm_lists_allergen_changes(logged_in, db):
    bun, _, _ = burger_at_diner(logged_in, db)
    html = logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Sesame seeds"}
                          ).get_data(as_text=True)
    impact = html.split('class="flash flash-warning impact"', 1)[1].split("</div>", 1)[0]
    assert "Burger" in impact and "at Diner" in impact
    assert "now contains <strong>Sesame</strong>" in impact


def test_confirm_says_when_no_allergens_change(logged_in, db):
    bun, _, _ = burger_at_diner(logged_in, db)
    html = logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Water"}
                          ).get_data(as_text=True)
    assert "No allergens change" in html


def test_cooking_medium_change_needs_confirmation(logged_in, db):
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

    html = logged_in.post(f"/stock/{oil.id}", data={"name": "Oil", "ingredients_text": "Rapeseed oil, Soya oil"}
                          ).get_data(as_text=True)
    assert "affects cooking equipment at 1 outlet" in html
    assert "Chips" in html and "now contains <strong>Soya</strong>" in html
    db.session.expire_all()
    assert len(stock_by_name(db, "Oil").ingredients) == 1  # not saved until confirmed


def test_reprint_prompt_after_a_change_then_print_clears_it(logged_in, db):
    bun, item, outlet = burger_at_diner(logged_in, db)
    page = logged_in.get(f"/stock/{bun.id}").get_data(as_text=True)
    assert "1 outlet to reprint" in page  # never printed

    r = logged_in.post("/print", data={"outlet": [str(outlet.id)], "format": "pdf"})
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data[:4] == b"%PDF"
    assert sorted(json.loads(e.after)["document"] for e in prints(db)) == ["ingredients", "matrix"]
    assert "to reprint" not in logged_in.get(f"/stock/{bun.id}").get_data(as_text=True)
    assert "to reprint" not in logged_in.get(f"/menu/{item.id}").get_data(as_text=True)

    logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Egg", "confirmed": "1"})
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
