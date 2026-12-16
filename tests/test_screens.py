from allergeneo.models import Equipment, MenuItem, Outlet, StockItem


def stock_by_name(db, name):
    return db.session.scalar(db.select(StockItem).where(StockItem.name == name))


def create_stock(client, name, ingredients, **extra):
    data = {"name": name, "ingredients_text": ingredients, **extra}
    return client.post("/stock/new", data=data, follow_redirects=True)


def test_pages_render(logged_in):
    for url in ["/", "/stock/", "/stock/new", "/menu/", "/menu/new", "/outlets/", "/outlets/new", "/audit"]:
        assert logged_in.get(url).status_code == 200, url


def test_stock_create_auto_tags(logged_in, db, allergen):
    r = create_stock(logged_in, "Brioche bun", "Wheat Flour (Wheat Flour, Calcium), Water, Egg, Sugar, Butter (Milk).")
    assert r.status_code == 200
    s = stock_by_name(db, "Brioche bun")
    assert [i.text for i in s.ingredients] == ["Wheat Flour (Wheat Flour, Calcium)", "Water", "Egg", "Sugar", "Butter (Milk)"]
    assert [a.code for a in s.ingredients[0].allergens] == ["gluten"]
    assert s.ingredients[1].allergens == []
    assert [a.code for a in s.ingredients[4].allergens] == ["milk"]
    # Bold rendering in the menu item's combined ingredient list
    logged_in.post("/menu/new", data={"name": "Bun", "component": [str(s.id)]})
    item = db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Bun"))
    page = logged_in.get(f"/menu/{item.id}").get_data(as_text=True)
    assert "<strong>Wheat</strong> Flour (<strong>Wheat</strong> Flour, Calcium)" in page
    assert "<strong>Butter</strong> (<strong>Milk</strong>)" in page


def test_stock_tag_grid_edit(logged_in, db, allergen):
    create_stock(logged_in, "Cocoa thing", "Cocoa butter, Sugar")
    s = stock_by_name(db, "Cocoa thing")
    assert [a.code for a in s.ingredients[0].allergens] == ["milk"]  # false positive from "butter"
    logged_in.post(f"/stock/{s.id}", data={"name": s.name, "ingredients_text": "Cocoa butter, Sugar"})
    db.session.expire_all()
    assert stock_by_name(db, "Cocoa thing").ingredients[0].allergens == []
    r = logged_in.get(f"/stock/{s.id}")
    assert "may contain Milk but isn" in r.get_data(as_text=True)


def test_used_stock_needs_confirmation_and_cannot_be_archived(logged_in, db):
    create_stock(logged_in, "Bun", "Wheat flour")
    bun = stock_by_name(db, "Bun")
    logged_in.post("/menu/new", data={"name": "Burger", "component": [str(bun.id)]})
    item = db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Burger"))
    assert item.stock_items == [bun]

    r = logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Sesame", "supplier": "X"})
    assert b"This change affects 1 menu item" in r.data
    db.session.expire_all()
    assert len(stock_by_name(db, "Bun").ingredients) == 1  # not saved yet

    logged_in.post(f"/stock/{bun.id}", data={"name": "Bun", "ingredients_text": "Wheat flour, Sesame", "confirmed": "1"})
    db.session.expire_all()
    assert len(stock_by_name(db, "Bun").ingredients) == 2

    r = logged_in.post(f"/stock/{bun.id}/archive", follow_redirects=True)
    assert b"still used by" in r.data
    assert not stock_by_name(db, "Bun").archived


def test_menu_requires_stock(logged_in, db):
    r = logged_in.post("/menu/new", data={"name": "Empty"}, follow_redirects=True)
    assert b"Add at least one stock item" in r.data
    assert db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Empty")) is None


def test_outlet_menu_equipment_and_matrix(logged_in, db):
    create_stock(logged_in, "Chicken patty", "Chicken, Wheat crumb")
    create_stock(logged_in, "Scampi", "Langoustine, Wheat flour")
    create_stock(logged_in, "Oil", "Rapeseed oil, Soya oil")
    patty, scampi, oil = (stock_by_name(db, n) for n in ("Chicken patty", "Scampi", "Oil"))
    logged_in.post("/menu/new", data={"name": "Chicken burger", "category": "Burgers", "component": [str(patty.id)]})
    logged_in.post("/menu/new", data={"name": "Scampi basket", "category": "Baskets", "component": [str(scampi.id)]})
    burger = db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Chicken burger"))
    basket = db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Scampi basket"))

    logged_in.post("/outlets/new", data={"name": "Pier Kiosk"})
    outlet = db.session.scalar(db.select(Outlet).where(Outlet.name == "Pier Kiosk"))
    logged_in.post(f"/outlets/{outlet.id}/menu", data={"menu_item": [str(burger.id), str(basket.id)]})
    logged_in.post(f"/outlets/{outlet.id}/equipment", data={
        "name": "Fryer 1", "kind": "fryer", "medium": str(oil.id), "stock": [str(patty.id), str(scampi.id)]})
    eq = db.session.scalar(db.select(Equipment).where(Equipment.name == "Fryer 1"))
    assert {s.name for s in eq.stock_items} == {"Chicken patty", "Scampi"}

    page = logged_in.get(f"/outlets/{outlet.id}").get_data(as_text=True)
    assert "Fryer 1 also cooks Scampi" in page
    assert "fried in Oil (Rapeseed oil, <strong>Soya</strong> oil)" in page

    # Copy to a second outlet
    logged_in.post("/outlets/new", data={"name": "Beach Cafe"})
    cafe = db.session.scalar(db.select(Outlet).where(Outlet.name == "Beach Cafe"))
    logged_in.post(f"/outlets/{cafe.id}/copy", data={"source": str(outlet.id), "what": "both"})
    db.session.expire_all()
    cafe = db.session.get(Outlet, cafe.id)
    assert len(cafe.menu_items) == 2 and cafe.equipment[0].name == "Fryer 1"


def test_audit_page_filters(logged_in, db):
    create_stock(logged_in, "Salt", "Salt")
    s = stock_by_name(db, "Salt")
    r = logged_in.get(f"/audit?entity=StockItem&id={s.id}")
    assert b"create" in r.data and b"Salt" in r.data
