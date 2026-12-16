"""Made-up sample data for development and demos. Not real products."""
from __future__ import annotations

from .extensions import db
from .ingredients import match_allergens, split_ingredients
from .models import Allergen, Equipment, Ingredient, MenuItem, MenuItemComponent, Outlet, StockItem, Supplier

# name, supplier, ingredients, may contain (allergen codes)
STOCK = [
    ("Brioche bun", "Harbour Bakery", "Wheat Flour (Wheat Flour, Calcium Carbonate, Iron, Niacin, Thiamin), Water, Sugar, Egg, Rapeseed Oil, Yeast, Butter (Milk), Salt, Sesame Seeds", ["soya"]),
    ("Beef burger patty", "Coastline Meats", "Beef (95%), Water, Salt, Black Pepper", []),
    ("Breaded chicken fillet", "Coastline Meats", "Chicken Breast (65%), Wheat Flour, Water, Rice Flour, Salt, Mustard Powder, Paprika", ["celery"]),
    ("Battered cod", "North Sea Frozen", "Cod (Fish) (60%), Wheat Flour, Water, Maize Flour, Raising Agents (Diphosphates, Sodium Carbonates), Salt", []),
    ("Scampi", "North Sea Frozen", "Langoustine (Crustacean) (55%), Wheat Flour, Water, Salt, Dextrose", []),
    ("Chips", "Promenade Potatoes", "Potatoes, Sunflower Oil", []),
    ("Frying oil", "Fry Supplies Ltd", "Rapeseed Oil, Soya Oil, Antifoaming Agent (E900)", []),
    ("Cheddar slice", "Dairy Coast", "Cheddar Cheese (Milk), Salt, Starter Culture", []),
    ("Burger sauce", "Sauce Co", "Rapeseed Oil, Water, Egg Yolk, Spirit Vinegar, Sugar, Gherkin, Mustard Seed, Salt, Paprika", []),
    ("Tartare sauce", "Sauce Co", "Rapeseed Oil, Water, Gherkins, Egg Yolk, Capers, Spirit Vinegar, Sugar, Mustard, Salt, Preservative (Potassium Metabisulphite)", []),
    ("Lettuce", "Promenade Produce", "Iceberg Lettuce", []),
    ("Vanilla ice cream", "Seafront Creamery", "Whole Milk, Cream (Milk), Sugar, Skimmed Milk Powder, Glucose Syrup, Vanilla Extract, Stabilisers (Locust Bean Gum, Guar Gum)", ["eggs", "tree_nuts", "peanuts"]),
    ("Wafer cone", "Seafront Creamery", "Wheat Flour, Sugar, Vegetable Oil (Palm, Rapeseed), Soya Lecithin, Salt", ["milk"]),
    ("Chocolate sauce", "Seafront Creamery", "Sugar, Water, Fat Reduced Cocoa Powder, Glucose Syrup, Salt", ["milk", "soya"]),
    ("Doughnut", "Harbour Bakery", "Wheat Flour, Water, Palm Oil, Sugar, Dextrose, Whey Powder (Milk), Egg, Yeast, Salt", ["soya", "sesame"]),
]

# name, category, stock item names
MENU = [
    ("Cheeseburger", "Burgers", ["Brioche bun", "Beef burger patty", "Cheddar slice", "Lettuce", "Burger sauce"]),
    ("Chicken burger", "Burgers", ["Brioche bun", "Breaded chicken fillet", "Lettuce", "Burger sauce"]),
    ("Cod and chips", "Fish and chips", ["Battered cod", "Chips", "Tartare sauce"]),
    ("Scampi and chips", "Fish and chips", ["Scampi", "Chips", "Tartare sauce"]),
    ("Chips", "Sides", ["Chips"]),
    ("Vanilla cone", "Ice cream", ["Wafer cone", "Vanilla ice cream"]),
    ("Chocolate sundae", "Ice cream", ["Vanilla ice cream", "Chocolate sauce"]),
    ("Sugared doughnuts", "Treats", ["Doughnut"]),
]

# name, site, menu item names, equipment [(name, kind, medium, stock names)]
OUTLETS = [
    ("Pier Chippy", "North Pier", ["Cod and chips", "Scampi and chips", "Chips", "Chicken burger"],
     [("Fryer 1", "fryer", "Frying oil", ["Battered cod", "Scampi", "Breaded chicken fillet"]),
      ("Fryer 2", "fryer", "Frying oil", ["Chips"])]),
    ("Burger Shack", "Pleasure Beach", ["Cheeseburger", "Chicken burger", "Chips"],
     [("Fryer", "fryer", "Frying oil", ["Chips", "Breaded chicken fillet"])]),
    ("Seafront Kiosk", "Promenade", ["Vanilla cone", "Chocolate sundae", "Sugared doughnuts", "Chips"],
     [("Doughnut fryer", "fryer", "Frying oil", ["Doughnut", "Chips"])]),
    ("Ice Cream Parlour", "Pleasure Beach", ["Vanilla cone", "Chocolate sundae"], []),
]


def seed_sample_data() -> str:
    if db.session.scalar(db.select(db.func.count(StockItem.id))):
        return "Stock items already exist; sample data not loaded."
    allergens = {a.code: a for a in db.session.scalars(db.select(Allergen))}
    by_id = {a.id: a for a in allergens.values()}
    from .helpers import keyword_pairs

    keywords = keyword_pairs()
    stock = {}
    suppliers: dict[str, Supplier] = {}
    for name, supplier, text, may in STOCK:
        if supplier not in suppliers:
            suppliers[supplier] = Supplier(name=supplier)
        s = StockItem(name=name, supplier=suppliers[supplier], may_contain=[allergens[c] for c in may])
        for pos, part in enumerate(split_ingredients(text)):
            s.ingredients.append(Ingredient(text=part, position=pos,
                                            allergens=[by_id[i] for i in sorted(match_allergens(part, keywords))]))
        db.session.add(s)
        stock[name] = s
    menu = {}
    for name, category, parts in MENU:
        m = MenuItem(name=name, category=category)
        m.components = [MenuItemComponent(stock_item=stock[p], position=i) for i, p in enumerate(parts)]
        db.session.add(m)
        menu[name] = m
    for name, site, items, equipment in OUTLETS:
        o = Outlet(name=name, site=site, menu_items=[menu[i] for i in items])
        for eq_name, kind, medium, cooked in equipment:
            o.equipment.append(Equipment(name=eq_name, kind=kind, medium=stock[medium],
                                         stock_items=[stock[c] for c in cooked]))
        db.session.add(o)
    db.session.commit()
    return f"Loaded {len(STOCK)} stock items, {len(MENU)} menu items and {len(OUTLETS)} outlets."
