import io
import zipfile

from allergeneo.models import AuditEntry, Outlet, Settings
from allergeneo.sample import seed_sample_data


def outlet(db, name):
    return db.session.scalar(db.select(Outlet).where(Outlet.name == name))


def test_sample_data_and_rollup(db):
    assert "Loaded" in seed_sample_data()
    assert "already exist" in seed_sample_data()
    from allergeneo.rollup import menu_item_profile
    chippy = outlet(db, "The Mariner")
    fillets = next(m for m in chippy.menu_items if m.name == "Chicken mini fillets and chips")
    p = menu_item_profile(fillets, chippy)
    assert "crustaceans" in [a.code for a in p.may_contain_list]  # shares Fryer 2 with scampi
    assert "soya" in [a.code for a in p.contains_list]  # frying oil
    diner = outlet(db, "Jukebox Diner")
    gf_pizza = next(m for m in diner.menu_items if m.name == "Gluten-free margherita pizza")
    assert "gluten" in [a.code for a in menu_item_profile(gf_pizza, diner).may_contain_list]  # shared oven


def test_pdfs_render_and_are_logged(logged_in, db):
    seed_sample_data()
    o = outlet(db, "The Mariner")
    for kind in ("ingredients", "matrix"):
        r = logged_in.get(f"/outlets/{o.id}/{kind}.pdf")
        assert r.status_code == 200 and r.data[:4] == b"%PDF"
    prints = db.session.scalars(db.select(AuditEntry).where(AuditEntry.action == "print")).all()
    assert len(prints) == 2


def test_document_html_content(app, db):
    seed_sample_data()
    from allergeneo.documents import render_html
    o = outlet(db, "The Mariner")
    with app.test_request_context():
        html, ref = render_html(o, "ingredients")
    assert "Scampi and chips" in html
    assert "fried in Frying oil" in html
    assert "<strong>Cod</strong>" in html
    assert Settings.get().company_statement[:30] in html
    assert ref in html


def test_bulk_print_only_changed(logged_in, db):
    seed_sample_data()
    r = logged_in.post("/print", data={"only": "changed"})
    names = zipfile.ZipFile(io.BytesIO(r.data)).namelist()
    assert len(names) == 18
    r = logged_in.post("/print", data={"only": "changed"}, follow_redirects=True)
    assert b"Nothing has changed" in r.data
    # Change the outlet statement for one outlet; only it needs reprinting.
    o = outlet(db, "Top Dogs")
    logged_in.post(f"/outlets/{o.id}/details", data={"name": o.name, "statement": "Ask staff."})
    r = logged_in.post("/print", data={"only": "changed"})
    assert sorted(zipfile.ZipFile(io.BytesIO(r.data)).namelist()) == ["top-dogs-ingredients.pdf", "top-dogs-matrix.pdf"]


def test_settings_and_keywords(logged_in, db):
    r = logged_in.post("/settings", data={"company_name": "Seaside Co", "brand_colour": "#aa0000",
                                          "company_statement": "Hello"}, follow_redirects=True)
    assert b"Settings saved" in r.data
    assert Settings.get().company_name == "Seaside Co"
    logged_in.post("/keywords", data={"phrase": "Quark", "allergen": "7"})
    from allergeneo.models import AllergenKeyword
    assert db.session.scalar(db.select(AllergenKeyword).where(AllergenKeyword.phrase == "quark"))
    assert logged_in.get("/print").status_code == 200


def test_ingredients_doc_puts_each_component_on_its_own_line(app, db):
    seed_sample_data()
    from allergeneo.documents import render_html
    o = outlet(db, "The Mariner")
    with app.test_request_context():
        html, _ = render_html(o, "ingredients")
        matrix, _ = render_html(o, "matrix")
    burger = html.split("Chicken mini fillets and chips", 1)[1].split('class="item"', 1)[0]
    assert burger.count('class="component"') >= 2
    assert "#c62828" in matrix and "#ffc94d" in matrix  # fixed key colours


def test_dashboard_needs_attention_and_recent(logged_in, db):
    seed_sample_data()
    from allergeneo.models import StockItem
    db.session.add(StockItem(name="Mystery sauce"))  # no ingredients
    db.session.commit()
    page = logged_in.get("/").get_data(as_text=True)
    assert "Needs attention" in page
    assert "<strong>9 outlets</strong> changed since last printed" in page  # never printed, in the Reprint task
    assert "1</strong> stock item with no ingredients" in page
    assert "Mystery sauce" in page  # recent changes
    assert "Mystery sauce" in logged_in.get("/stock/?problems=empty").get_data(as_text=True)
