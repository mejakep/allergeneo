"""Reference data: the 14 UK regulated allergens and starter keywords."""

# (code, full name, short name for matrix headers)
ALLERGENS = [
    ("celery", "Celery", "Celery"),
    ("gluten", "Cereals containing gluten", "Gluten"),
    ("crustaceans", "Crustaceans", "Crustaceans"),
    ("eggs", "Eggs", "Eggs"),
    ("fish", "Fish", "Fish"),
    ("lupin", "Lupin", "Lupin"),
    ("milk", "Milk", "Milk"),
    ("molluscs", "Molluscs", "Molluscs"),
    ("mustard", "Mustard", "Mustard"),
    ("tree_nuts", "Tree nuts", "Nuts"),
    ("peanuts", "Peanuts", "Peanuts"),
    ("sesame", "Sesame", "Sesame"),
    ("soya", "Soya", "Soya"),
    ("sulphites", "Sulphur dioxide and sulphites", "Sulphites"),
]

# Starter keyword dictionary. The admin can edit it in the app.
KEYWORDS = {
    "celery": ["celery", "celeriac"],
    "gluten": [
        "wheat", "rye", "barley", "oats", "oat", "spelt", "kamut", "khorasan",
        "semolina", "durum", "gluten", "couscous", "bulgur", "malt", "malted",
    ],
    "crustaceans": [
        "crab", "lobster", "prawn", "prawns", "shrimp", "shrimps", "crayfish",
        "langoustine", "langoustines", "scampi", "crustacean", "crustaceans",
    ],
    "eggs": ["egg", "eggs", "albumen", "egg yolk", "egg white"],
    "fish": [
        "fish", "anchovy", "anchovies", "cod", "haddock", "salmon", "tuna",
        "pollock", "pollack", "plaice", "hake", "mackerel", "sardine", "sardines",
    ],
    "lupin": ["lupin", "lupine"],
    "milk": [
        "milk", "cream", "butter", "cheese", "whey", "yoghurt", "yogurt",
        "lactose", "casein", "caseinate", "buttermilk", "ghee", "skimmed milk powder",
    ],
    "molluscs": [
        "mussel", "mussels", "oyster", "oysters", "squid", "calamari", "clam",
        "clams", "scallop", "scallops", "octopus", "snail", "whelk", "whelks", "cockles",
    ],
    "mustard": ["mustard"],
    "tree_nuts": [
        "almond", "almonds", "hazelnut", "hazelnuts", "walnut", "walnuts",
        "cashew", "cashews", "pecan", "pecans", "brazil nut", "brazil nuts",
        "pistachio", "pistachios", "macadamia", "macadamias", "nuts",
    ],
    "peanuts": ["peanut", "peanuts", "groundnut", "groundnuts", "arachis"],
    "sesame": ["sesame", "tahini"],
    "soya": ["soya", "soy", "soybean", "soybeans", "soja", "edamame", "tofu"],
    "sulphites": [
        "sulphite", "sulphites", "sulfite", "sulfites", "sulphur dioxide",
        "metabisulphite", "e220", "e221", "e222", "e223", "e224", "e226", "e227", "e228",
    ],
}

SAMPLE_COMPANY_STATEMENT = (
    "Our dishes are prepared in kitchens that handle all 14 major allergens. "
    "While we take care to keep ingredients separate, we cannot guarantee that "
    "any item is completely free from allergens. If you have a food allergy or "
    "intolerance, please speak to a member of staff before ordering."
)


def seed_reference_data() -> None:
    """Insert allergens, keywords and default settings if missing. Idempotent."""
    from .extensions import db
    from .models import Allergen, AllergenKeyword, Settings

    existing = {a.code: a for a in db.session.scalars(db.select(Allergen))}
    for order, (code, name, short) in enumerate(ALLERGENS):
        if code not in existing:
            allergen = Allergen(code=code, name=name, short_name=short, display_order=order)
            db.session.add(allergen)
            existing[code] = allergen
    db.session.flush()

    if db.session.scalar(db.select(db.func.count(AllergenKeyword.id))) == 0:
        for code, phrases in KEYWORDS.items():
            for phrase in phrases:
                db.session.add(AllergenKeyword(phrase=phrase, allergen=existing[code]))

    settings = Settings.get()
    if not settings.company_statement:
        settings.company_statement = SAMPLE_COMPANY_STATEMENT
    db.session.commit()
