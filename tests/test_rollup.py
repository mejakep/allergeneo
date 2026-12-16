from allergeneo.models import Equipment, MenuItem, MenuItemComponent, Outlet
from allergeneo.rollup import menu_item_profile, stock_contains


def codes(allergens):
    return [a.code for a in allergens]


def menu(db, name, stocks):
    item = MenuItem(name=name)
    for pos, s in enumerate(stocks):
        item.components.append(MenuItemComponent(stock_item=s, position=pos))
    db.session.add(item)
    db.session.flush()
    return item


def test_stock_contains_comes_from_tagged_ingredients(make_stock):
    bun = make_stock("Bun", [("Wheat flour", ["gluten"]), ("Water", []), ("Sesame seeds", ["sesame"])])
    assert codes(stock_contains(bun)) == ["gluten", "sesame"]


def test_contains_beats_may_contain(db, make_stock):
    bun = make_stock("Bun", [("Wheat flour", ["gluten"])], may_contain=["sesame", "milk"])
    cheese = make_stock("Cheese", [("Milk", ["milk"])])
    item = menu(db, "Cheeseburger", [bun, cheese])
    p = menu_item_profile(item)
    assert codes(p.contains_list) == ["gluten", "milk"]
    assert codes(p.may_contain_list) == ["sesame"]


def test_fryer_medium_and_shared_use(db, make_stock):
    patty = make_stock("Chicken patty", [("Chicken", []), ("Wheat crumb", ["gluten"])])
    bun = make_stock("Bun", [("Wheat flour", ["gluten"])])
    scampi = make_stock("Scampi", [("Langoustine", ["crustaceans"]), ("Wheat flour", ["gluten"])])
    oil = make_stock("Frying oil", [("Rapeseed oil", []), ("Soya oil", ["soya"])])
    burger = menu(db, "Chicken burger", [bun, patty])

    outlet = Outlet(name="Pier Kiosk")
    fryer = Equipment(name="Fryer 1", kind="fryer", medium=oil, stock_items=[patty, scampi])
    outlet.equipment.append(fryer)
    db.session.add(outlet)
    db.session.flush()

    base = menu_item_profile(burger)
    assert codes(base.contains_list) == ["gluten"]
    assert base.may_contain_list == []

    at_outlet = menu_item_profile(burger, outlet)
    assert codes(at_outlet.contains_list) == ["gluten", "soya"]
    assert codes(at_outlet.may_contain_list) == ["crustaceans"]
    crust = next(a for a in at_outlet.may_contain_list if a.code == "crustaceans")
    assert at_outlet.reasons(crust) == ["Fryer 1 also cooks Scampi"]


def test_equipment_only_affects_stock_cooked_in_it(db, make_stock):
    chips = make_stock("Chips", [("Potato", [])])
    salad = make_stock("Salad", [("Lettuce", [])])
    fish = make_stock("Battered cod", [("Cod", ["fish"]), ("Wheat flour", ["gluten"])])
    side = menu(db, "Side salad", [salad])
    portion = menu(db, "Chips", [chips])
    outlet = Outlet(name="Beach Cafe")
    outlet.equipment.append(Equipment(name="Fryer", stock_items=[chips, fish]))
    db.session.add(outlet)
    db.session.flush()

    assert menu_item_profile(side, outlet).may_contain_list == []
    assert codes(menu_item_profile(portion, outlet).may_contain_list) == ["gluten", "fish"]


def test_single_item_equipment_adds_nothing(db, make_stock):
    gf = make_stock("GF nuggets", [("Chicken", []), ("Rice flour", [])])
    item = menu(db, "GF nuggets", [gf])
    outlet = Outlet(name="Arcade")
    outlet.equipment.append(Equipment(name="GF fryer", stock_items=[gf]))
    db.session.add(outlet)
    db.session.flush()
    p = menu_item_profile(item, outlet)
    assert p.contains_list == [] and p.may_contain_list == []
