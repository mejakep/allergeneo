import json

from allergeneo.models import AuditEntry, Ingredient, StockItem


def entries(db, entity_type):
    return db.session.scalars(
        db.select(AuditEntry).where(AuditEntry.entity_type == entity_type).order_by(AuditEntry.id)
    ).all()


def test_create_update_archive_are_logged(db, allergen):
    stock = StockItem(name="Bun", supplier="Bakery")
    db.session.add(stock)
    db.session.commit()

    stock.supplier = "New Bakery"
    stock.may_contain = [allergen("sesame")]
    db.session.commit()

    stock.archived = True
    db.session.commit()

    log = entries(db, "StockItem")
    assert [e.action for e in log] == ["create", "update", "archive"]
    assert json.loads(log[0].after)["name"] == "Bun"
    upd_before, upd_after = json.loads(log[1].before), json.loads(log[1].after)
    assert upd_before["supplier"] == "Bakery" and upd_after["supplier"] == "New Bakery"
    assert upd_before["may_contain"] == [] and upd_after["may_contain"] == [allergen("sesame").id]


def test_ingredient_tag_changes_are_logged(db, allergen):
    stock = StockItem(name="Bun", ingredients=[Ingredient(text="Flour", position=0)])
    db.session.add(stock)
    db.session.commit()
    stock.ingredients[0].allergens = [allergen("gluten")]
    db.session.commit()
    log = entries(db, "Ingredient")
    assert log[-1].action == "update"
    assert json.loads(log[-1].after)["allergens"] == [allergen("gluten").id]
