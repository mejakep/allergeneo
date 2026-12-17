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
    logged_in.post(f"/stock/{s.id}", data={"name": s.name, "ingredients_text": "Cocoa butter, Sugar",
                                           "ing_count": "2", "ing-text-0": "Cocoa butter", "ing-text-1": "Sugar"})
    db.session.expire_all()
    assert stock_by_name(db, "Cocoa thing").ingredients[0].allergens == []
    r = logged_in.get(f"/stock/{s.id}")
    assert "may contain Milk but isn" in r.get_data(as_text=True)


def test_used_stock_needs_confirmation_and_cannot_be_archived(logged_in, db):
    create_stock(logged_in, "Bun", "Wheat flour")
    bun = stock_by_name(db, "Bun")
    logged_in.post("/menu/new", data={"name": "Burger", "component": [str(bun.id), ""]})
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
    logged_in.post(f"/outlets/{outlet.id}/menu/add", data={"menu_item": str(burger.id)})
    logged_in.post(f"/outlets/{outlet.id}/menu/add", data={"menu_item": str(basket.id)})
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


def test_supplier_quick_add_and_select(logged_in, db):
    r = logged_in.post("/suppliers/quick", json={"name": "Harbour Bakery", "phone": "01234"})
    sid = r.json["id"]
    assert r.json["label"] == "Harbour Bakery"
    # Same name again returns the existing supplier rather than failing.
    assert logged_in.post("/suppliers/quick", json={"name": "harbour bakery"}).json["id"] == sid
    assert logged_in.post("/suppliers/quick", json={"name": " "}).status_code == 400
    create_stock(logged_in, "Bun", "Wheat flour", supplier_id=str(sid))
    s = stock_by_name(db, "Bun")
    assert s.supplier.name == "Harbour Bakery" and s.supplier.phone == "01234"
    assert b"Harbour Bakery" in logged_in.get("/stock/?q=harbour").data
    assert logged_in.get(f"/suppliers/{sid}").status_code == 200
    assert logged_in.get("/suppliers/").status_code == 200


def test_last_checked_defaults_to_today(logged_in, db):
    from datetime import date
    page = logged_in.get("/stock/new").get_data(as_text=True)
    assert f'value="{date.today().isoformat()}"' in page


def test_edit_ingredient_wording_in_grid(logged_in, db, allergen):
    create_stock(logged_in, "Bun", "WHEAT FLOUR (WHEAT, CALCIUM), water")
    s = stock_by_name(db, "Bun")
    gluten = str(allergen("gluten").id)
    logged_in.post(f"/stock/{s.id}", data={
        "name": "Bun", "ing_count": "2",
        "ing-text-0": "Wheat flour (wheat, calcium)", "tag-0": [gluten],
        "ing-text-1": "Water",
        "ingredients_text": "Wheat flour (wheat, calcium), Water",
    })
    db.session.expire_all()
    s = stock_by_name(db, "Bun")
    assert [i.text for i in s.ingredients] == ["Wheat flour (wheat, calcium)", "Water"]
    assert [a.code for a in s.ingredients[0].allergens] == ["gluten"]


def test_textbox_edit_wins_over_grid(logged_in, db, allergen):
    create_stock(logged_in, "Bun", "Wheat flour, Water")
    s = stock_by_name(db, "Bun")
    logged_in.post(f"/stock/{s.id}", data={
        "name": "Bun", "ing_count": "2", "ing-text-0": "Wheat flour", "tag-0": [str(allergen("gluten").id)],
        "ing-text-1": "Water", "ingredients_text": "Wheat flour, Water, Milk powder",
    })
    db.session.expire_all()
    s = stock_by_name(db, "Bun")
    assert [i.text for i in s.ingredients] == ["Wheat flour", "Water", "Milk powder"]
    assert [a.code for a in s.ingredients[2].allergens] == ["milk"]
    assert [a.code for a in s.ingredients[0].allergens] == ["gluten"]


def test_outlet_add_and_remove_menu_item(logged_in, db):
    create_stock(logged_in, "Chips", "Potato")
    chips = stock_by_name(db, "Chips")
    logged_in.post("/menu/new", data={"name": "Chips", "component": [str(chips.id)]})
    item = db.session.scalar(db.select(MenuItem).where(MenuItem.name == "Chips"))
    logged_in.post("/outlets/new", data={"name": "Kiosk"})
    o = db.session.scalar(db.select(Outlet).where(Outlet.name == "Kiosk"))
    page = logged_in.get(f"/outlets/{o.id}").get_data(as_text=True)
    assert '"label": "Chips"' in page  # offered in the add search
    logged_in.post(f"/outlets/{o.id}/menu/add", data={"menu_item": str(item.id)})
    db.session.expire_all()
    assert [m.name for m in db.session.get(Outlet, o.id).menu_items] == ["Chips"]
    page = logged_in.get(f"/outlets/{o.id}").get_data(as_text=True)
    assert '"label": "Chips"' not in page  # no longer offered
    logged_in.post(f"/outlets/{o.id}/menu/{item.id}/remove")
    db.session.expire_all()
    assert db.session.get(Outlet, o.id).menu_items == []


def test_comma_in_grid_wording_survives_textbox_edit(logged_in, db, allergen):
    create_stock(logged_in, "Sauce", "Water, Spice mix")
    s = stock_by_name(db, "Sauce")
    celery = str(allergen("celery").id)
    # Reword in the grid with a comma and tag it.
    logged_in.post(f"/stock/{s.id}", data={
        "name": "Sauce", "ing_count": "2", "ing-text-0": "Water",
        "ing-text-1": "Spice mix, ground", "tag-1": [celery],
        "ingredients_text": "Water, Spice mix, ground",
    })
    # Later, add an ingredient in the text box.
    logged_in.post(f"/stock/{s.id}", data={
        "name": "Sauce", "ing_count": "2", "ing-text-0": "Water",
        "ing-text-1": "Spice mix, ground", "tag-1": [celery],
        "ingredients_text": "Water, Spice mix, ground, Salt",
    })
    db.session.expire_all()
    s = stock_by_name(db, "Sauce")
    assert [i.text for i in s.ingredients] == ["Water", "Spice mix, ground", "Salt"]
    assert [a.code for a in s.ingredients[1].allergens] == ["celery"]


def test_confirm_page_shows_the_new_values(logged_in, db):
    create_stock(logged_in, "Bun", "Wheat flour")
    bun = stock_by_name(db, "Bun")
    logged_in.post("/menu/new", data={"name": "Burger", "component": [str(bun.id), ""]})
    r = logged_in.post(f"/stock/{bun.id}", data={
        "name": "Bun", "ingredients_text": "Wheat flour, Sesame seeds", "notes": "New recipe"})
    html = r.get_data(as_text=True)
    assert "This change affects 1 menu item" in html
    main_form = html.split('class="form main"', 1)[1]
    assert "Wheat flour, Sesame seeds</textarea>" in main_form
    assert "New recipe" in main_form
    assert 'name="confirmed" value="1"' in main_form  # the lower Save confirms too
    db.session.expire_all()
    bun = stock_by_name(db, "Bun")
    assert [i.text for i in bun.ingredients] == ["Wheat flour"]  # nothing saved yet
    assert bun.notes is None


def test_dashboard_has_fsa_alerts_widget(logged_in):
    page = logged_in.get("/").get_data(as_text=True)
    assert 'class="panel fsa-alerts"' in page and "fsa-alerts.js" in page
    assert logged_in.get("/static/fsa-alerts.js").status_code == 200
