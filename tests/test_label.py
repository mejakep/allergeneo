"""Reading pasted or photographed label text (allergeneo/label.py)."""
import pytest

from allergeneo.label import read_label
from allergeneo.reference import ALLERGENS, KEYWORDS

IDS = {code: i + 1 for i, (code, _, _) in enumerate(ALLERGENS)}
KW = [(k, IDS[code]) for code, words in KEYWORDS.items() for k in words]


def codes(ids):
    back = {v: k for k, v in IDS.items()}
    return {back[i] for i in ids}


COOKIES = """Chocolate Chip Cookies
INGREDIENTS: Wheat Flour (Wheat Flour, Calcium Carbonate, Iron, Niacin, Thiamin), Sugar, Milk Chocolate Chips (15%) (Sugar, Cocoa Butter, Whole Milk Powder, Cocoa Mass, Emulsifier (Soya Lecithin)), Palm Oil, Free Range Egg, Raising Agent (Sodium Bicarbonate), Salt.
For allergens, including cereals containing gluten, see ingredients in bold.
May contain nuts and peanuts.
Allergy advice: Contains Wheat, Milk, Egg, Soya.
Store in a cool, dry place. Nutrition: Typical values per 100g Energy 2050kJ"""


def test_finds_the_ingredients_among_other_label_text():
    r = read_label(COOKIES, KW)
    assert r.ingredients.startswith("Wheat Flour (Wheat Flour, Calcium")
    assert r.ingredients.endswith("Raising Agent (Sodium Bicarbonate), Salt")
    assert r.changed
    assert "Chocolate Chip Cookies" in r.removed and "Store in a cool" in r.removed


def test_may_contain_statement_is_read_with_the_keyword_dictionary():
    r = read_label(COOKIES, KW)
    assert codes(r.may_contain) == {"tree_nuts", "peanuts"}
    assert r.may_contain_text == "May contain nuts and peanuts."


def test_allergy_advice_is_checked_against_the_ingredients():
    r = read_label(COOKIES, KW)
    assert codes(r.declared) == {"gluten", "milk", "eggs", "soya"}
    assert r.missing == [] and r.unlisted == []


def test_see_ingredients_in_bold_is_not_a_declaration():
    r = read_label("Ingredients: Oats, salt. Allergy advice: for allergens, including cereals containing gluten, see ingredients in bold.", KW)
    assert r.ingredients == "Oats, salt"
    assert r.declared == []


def test_declared_allergen_missing_from_ingredients_is_reported():
    text = """INGREDIENTS
Mayonnaise (Rapeseed Oil, Water, Pasteurised Free Range Egg Yolk, Spirit Vinegar), Wheat Flour, Cheddar Cheese (Milk).
ALLERGY ADVICE
Contains: Egg, Wheat, Milk, Sesame"""
    r = read_label(text, KW)
    assert r.ingredients.endswith("Cheddar Cheese (Milk)")
    assert codes(r.missing) == {"sesame"}


def test_allergen_in_ingredients_but_not_declared_is_reported():
    r = read_label("Ingredients: Water, Mustard Seed, Salt. Contains: none.", KW)
    assert codes(r.unlisted) == set()  # nothing declared, so nothing to compare
    r = read_label("Ingredients: Water, Mustard Seed, Milk. Contains: Milk.", KW)
    assert codes(r.unlisted) == {"mustard"}


def test_plain_ingredients_are_left_alone():
    text = "Tomatoes, Spirit Vinegar, Sugar, Salt, Spice and Herb Extracts (contain Celery), Spice"
    r = read_label(text, KW)
    assert r.ingredients == text
    assert not r.changed and r.removed == "" and r.may_contain == [] and r.declared == []


def test_words_hidden_in_brackets_do_not_end_the_list():
    text = "Ingredients: Tuna (Fish), Rice (Produce of Italy), Water. Produce of Thailand."
    assert read_label(text, KW).ingredients == "Tuna (Fish), Rice (Produce of Italy), Water"


def test_may_contain_inside_brackets_is_also_read():
    r = read_label("Dark chocolate (cocoa mass, sugar, may contain milk), hazelnuts", KW)
    assert codes(r.may_contain) == {"milk"}
    assert r.ingredients == "Dark chocolate (cocoa mass, sugar, may contain milk), hazelnuts"


def test_ocr_line_breaks_and_hyphenation():
    text = "INGREDIENTS: Water, Soy-\nbean Paste, Sugar,\nVinegar, Wal-\nnuts\nKeep refrigerated"
    r = read_label(text, KW)
    assert r.ingredients == "Water, Soybean Paste, Sugar, Vinegar, Walnuts"
    assert r.joined == ["Soybean", "Walnuts"]


@pytest.mark.parametrize("text, expected", [
    ("Made in a factory that also handles nuts.", {"tree_nuts"}),
    ("Produced on a line that uses sesame and mustard.", {"sesame", "mustard"}),
    ("Made in the same factory as products containing peanuts.", {"peanuts"}),
    ("Manufactured in an environment where milk is also used.", {"milk"}),
    ("Made in a nut free factory.", set()),
    ("Made in a factory that does not handle peanuts.", set()),
    ("Produced and packed for Example Fish Ltd, Estate Road, Grimsby.", set()),
])
def test_factory_wording_ticks_may_contain(text, expected):
    r = read_label(f"Ingredients: Rice, Water, Salt. {text}", KW)
    assert r.ingredients == "Rice, Water, Salt"
    assert codes(r.may_contain) == expected
    assert r.declared == []


@pytest.mark.parametrize("tail", [
    "Free from: gluten, milk.", "Suitable for vegetarians.",
    "Best before: see lid.", "Net weight 500g", "Produced for Example Foods Ltd.",
])
def test_common_label_sections_end_the_list_and_never_declare_allergens(tail):
    r = read_label(f"Ingredients: Rice, Water, Salt. {tail}", KW)
    assert r.ingredients == "Rice, Water, Salt"
    assert r.declared == [] and r.may_contain == []


# Text as OCR reads it from a photo of a fictional label: a misread heading,
# stray brackets, misspelt words and labelled fields on their own lines.
CARTON = """FROZEN COD FILLETS SKINLESS AND BONELESS
Net Weight: 3.6kg
\\ngredients: Cod (GADUS MORHUA) FISH (100%)
Allergy Advice: For allergens, see ingredients in BOLD
Approval Number: 1234/5678
Catching Area: Northeast Atlantic FAO27
Produced and Packed for Example Fish Ltd, Example Road, Exampletown."""


def test_photo_of_a_carton():
    r = read_label(CARTON, KW)
    assert r.ingredients == "Cod (GADUS MORHUA) FISH (100%)"
    assert r.declared == [] and r.may_contain == []


def test_stray_ocr_bracket_does_not_swallow_the_rest_of_the_label():
    text = ("Slow cooked beef. Ingredients: Beef (60%), gravy (water, onion, salt), pepper.\n"
            "Allerqy Advice: Allergens in the ingredients list are shown in bold.\n"
            "(Beef Origin: EU. Nutrition Information Typical Values Energy 500kJ\n"
            "Cooking Instructions: Remove all packaging (and heat.")
    r = read_label(text, KW)
    assert r.ingredients == "Beef (60%), gravy (water, onion, salt), pepper"


def test_allergy_advice_ends_at_the_next_labelled_line():
    text = "Ingredients: Water, Milk Powder.\nAllergy advice: contains milk\nDistributor: Example Fish Co"
    r = read_label(text, KW)
    assert codes(r.declared) == {"milk"}


def test_empty_text():
    r = read_label("   ", KW)
    assert r.ingredients == "" and not r.changed


def test_read_label_endpoint(logged_in):
    r = logged_in.post("/stock/read-label", json={"text": COOKIES})
    assert r.status_code == 200
    out = r.get_json()
    assert out["ingredients"].endswith("Salt") and out["changed"]
    assert [a["name"] for a in out["may_contain"]] == ["Tree nuts", "Peanuts"]
    assert out["missing"] == []


def test_stock_form_has_the_label_reader(logged_in):
    html = logged_in.get("/stock/new").get_data(as_text=True)
    assert 'data-label-reader="/stock/read-label"' in html
    assert 'data-may-contain="#may-contain"' in html and 'id="may-contain"' in html


def test_quick_add_takes_may_contain(logged_in, allergen):
    nuts = allergen("tree_nuts")
    r = logged_in.post("/stock/quick", json={"name": "Flapjack", "ingredients_text": "Oats, butter", "may_contain": [str(nuts.id)]})
    assert r.status_code == 200
    from allergeneo.extensions import db
    from allergeneo.models import StockItem
    stock = db.session.get(StockItem, r.get_json()["id"])
    assert [a.name for a in stock.may_contain] == ["Tree nuts"]


def test_viewer_cannot_use_the_label_reader(client, db):
    from allergeneo.models import User
    viewer = User(email="viewer@example.com", name="Viewer", role="viewer")
    viewer.set_password("viewer-password")
    db.session.add(viewer)
    db.session.commit()
    client.post("/login", data={"email": "viewer@example.com", "password": "viewer-password"})
    assert client.post("/stock/read-label", json={"text": "x"}).status_code == 403
