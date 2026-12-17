"""Made-up sample data for development and demos.

It models a seaside leisure park with nine food and drink outlets: a diner,
tea rooms, a chip shop, a café, a kids' burger café, a hot dog stand, a chips
bar, a curry kiosk and an ice cream parlour. The dishes are typical of such a
park; the outlet, supplier and product names and every ingredient list are
invented. Several outlets are set up to show off the roll-up rules: shared
fryers, a soya-containing frying oil, a gluten-free pizza baked in a shared
oven, a vegan sausage on the same griddle as frankfurters and a panini grill
that also toasts pesto.
"""
from __future__ import annotations

from datetime import date, timedelta

from .extensions import db
from .ingredients import match_allergens, split_ingredients
from .models import Allergen, Equipment, Ingredient, MenuItem, MenuItemComponent, Outlet, StockItem, Supplier

# name: (email, phone). Phone numbers are from Ofcom's range for drama.
SUPPLIERS = {
    "Harbour Bakery": ("orders@harbour-bakery.example", "01632 960101"),
    "Coastline Meats": ("sales@coastline-meats.example", "01632 960102"),
    "North Sea Frozen": ("orders@northseafrozen.example", "01632 960103"),
    "Promenade Produce": ("hello@promenade-produce.example", "01632 960104"),
    "Dairy Coast": ("orders@dairycoast.example", "01632 960105"),
    "Sauce Co": ("trade@sauceco.example", "01632 960106"),
    "Seafront Creamery": ("orders@seafront-creamery.example", "01632 960107"),
    "Fry Supplies Ltd": ("sales@frysupplies.example", "01632 960108"),
    "Estuary Foods": ("orders@estuaryfoods.example", "01632 960109"),
    "Spice Route Kitchens": ("kitchen@spiceroute.example", "01632 960110"),
}

FLOUR = "Wheat Flour (Wheat Flour, Calcium Carbonate, Iron, Niacin, Thiamin)"
MAYO = "Mayonnaise (Rapeseed Oil, Water, Pasteurised Egg Yolk, Spirit Vinegar, Sugar, Salt, Mustard Flour)"

# name, supplier, ingredients, may contain (allergen codes)
STOCK = [
    # Bakery
    ("Brioche bun", "Harbour Bakery", f"{FLOUR}, Water, Sugar, Egg, Rapeseed Oil, Yeast, Butter (Milk), Salt, Sesame Seeds", ["soya"]),
    ("White burger bun", "Harbour Bakery", f"{FLOUR}, Water, Yeast, Sugar, Rapeseed Oil, Salt, Emulsifier (Mono- and Diglycerides of Fatty Acids), Flour Treatment Agent (Ascorbic Acid)", ["sesame", "soya"]),
    ("Vegan burger bun", "Harbour Bakery", f"{FLOUR}, Water, Yeast, Sugar, Rapeseed Oil, Salt, Pea Protein", ["sesame"]),
    ("Brioche hot dog roll", "Harbour Bakery", f"{FLOUR}, Water, Sugar, Egg, Butter (Milk), Yeast, Salt, Rapeseed Oil", ["sesame", "soya"]),
    ("Vegan hot dog roll", "Harbour Bakery", f"{FLOUR}, Water, Yeast, Sugar, Rapeseed Oil, Salt", ["sesame"]),
    ("Bread roll", "Harbour Bakery", f"{FLOUR}, Water, Yeast, Salt, Rapeseed Oil, Soya Flour, Flour Treatment Agent (Ascorbic Acid)", ["sesame"]),
    ("Sliced white bread", "Harbour Bakery", f"{FLOUR}, Water, Yeast, Salt, Soya Flour, Preservative (Calcium Propionate), Rapeseed Oil", ["sesame"]),
    ("Sliced brown bread", "Harbour Bakery", "Wholemeal Wheat Flour, Water, Wheat Flour, Yeast, Salt, Wheat Gluten, Barley Malt Flour, Soya Flour, Spirit Vinegar, Rapeseed Oil", ["sesame"]),
    ("Panini", "Harbour Bakery", "Wheat Flour, Water, Durum Wheat Semolina, Extra Virgin Olive Oil, Yeast, Salt", ["sesame", "soya"]),
    ("Pizza dough", "Harbour Bakery", "Wheat Flour, Water, Extra Virgin Olive Oil, Yeast, Salt, Sugar", []),
    ("Gluten-free pizza base", "Harbour Bakery", "Water, Rice Flour, Tapioca Starch, Potato Starch, Rapeseed Oil, Psyllium Husk, Yeast, Sugar, Salt", ["eggs"]),
    ("Scone", "Harbour Bakery", "Wheat Flour, Butter (Milk), Sugar, Milk, Egg, Raising Agents (Disodium Diphosphate, Sodium Bicarbonate), Salt", []),
    ("Crumpets", "Harbour Bakery", "Wheat Flour, Water, Yeast, Raising Agents (Disodium Diphosphate, Sodium Bicarbonate), Salt, Sugar, Preservative (Potassium Sorbate)", []),
    ("Teacake", "Harbour Bakery", "Wheat Flour, Water, Sultanas, Sugar, Butter (Milk), Yeast, Mixed Peel, Salt, Mixed Spice", ["eggs", "soya"]),
    ("Doughnut", "Harbour Bakery", "Wheat Flour, Water, Palm Oil, Sugar, Dextrose, Whey Powder (Milk), Egg, Yeast, Salt", ["soya", "sesame"]),
    ("Mini doughnut batter", "Harbour Bakery", "Wheat Flour, Sugar, Egg, Skimmed Milk Powder, Rapeseed Oil, Raising Agents (Disodium Diphosphate, Sodium Bicarbonate), Salt", ["soya"]),
    ("Belgian waffle", "Harbour Bakery", "Wheat Flour, Sugar, Egg, Butter (Milk), Pearl Sugar, Yeast, Salt", ["soya"]),
    ("Chocolate pecan brownie", "Harbour Bakery", "Sugar, Dark Chocolate (Cocoa Mass, Sugar, Emulsifier (Soya Lecithin)), Pecans (12%), Free Range Egg, Wheat Flour, Butter (Milk), Cocoa Powder, Salt", ["peanuts"]),
    ("Chocolate chip cookie", "Harbour Bakery", "Wheat Flour, Milk Chocolate Chips (Sugar, Whole Milk Powder, Cocoa Mass, Emulsifier (Soya Lecithin)), Sugar, Butter (Milk), Egg, Raising Agent (Sodium Bicarbonate), Salt", ["peanuts", "tree_nuts"]),
    ("Flapjack", "Harbour Bakery", "Rolled Oats (45%), Butter (Milk), Golden Syrup, Demerara Sugar", ["peanuts", "tree_nuts"]),
    ("Mini Victoria sponge", "Harbour Bakery", "Sugar, Wheat Flour, Free Range Egg, Butter (Milk), Strawberry Jam (Glucose-Fructose Syrup, Strawberries, Sugar, Gelling Agent (Pectin)), Buttercream (Icing Sugar, Butter (Milk)), Raising Agents (Disodium Diphosphate, Sodium Bicarbonate)", ["soya", "tree_nuts"]),
    ("Croutons", "Harbour Bakery", "Wheat Flour, Rapeseed Oil, Yeast, Salt, Garlic Powder, Parsley", ["milk"]),
    # Meat and prepared dishes
    ("Beef burger patty 4oz", "Coastline Meats", "Beef (95%), Water, Salt, Black Pepper", []),
    ("Beef burger patty 2oz", "Coastline Meats", "Beef (95%), Water, Salt, Black Pepper", []),
    ("Breaded chicken fillet", "Coastline Meats", "Chicken Breast (65%), Wheat Flour, Water, Rice Flour, Salt, Mustard Powder, Paprika", ["celery"]),
    ("Chicken goujons", "Coastline Meats", "Chicken Breast (60%), Wheat Flour, Water, Rapeseed Oil, Wheat Starch, Salt, Yeast, Dextrose, Paprika Extract", ["celery", "mustard"]),
    ("Popcorn chicken", "Coastline Meats", "Chicken Breast (55%), Wheat Flour, Water, Maize Starch, Salt, Spices (Black Pepper, Celery Seed, Garlic), Raising Agent (Sodium Bicarbonate)", []),
    ("Cooked chicken pieces", "Coastline Meats", "Chicken Breast (97%), Salt, Dextrose", []),
    ("Pork sausage", "Coastline Meats", "Pork (70%), Water, Rusk (Wheat Flour, Salt, Raising Agent (Ammonium Bicarbonate)), Potato Starch, Salt, Spices, Dextrose, Preservative (Sodium Metabisulphite), Antioxidant (Ascorbic Acid), Natural Pork Casing", []),
    ("Battered sausage", "Coastline Meats", "Pork Sausage (Pork, Water, Rusk (Wheat Flour, Salt), Salt, Spices, Preservative (Sodium Metabisulphite)), Batter (Wheat Flour, Water, Raising Agents (Diphosphates, Sodium Carbonates), Salt)", []),
    ("Saveloy", "Coastline Meats", "Pork (58%), Water, Pork Fat, Potato Starch, Rusk (Wheat Flour, Salt), Salt, Spices, Mustard Powder, Stabiliser (Diphosphates), Preservative (Sodium Nitrite), Colour (Carmine)", []),
    ("Frankfurter", "Coastline Meats", "Pork (85%), Water, Salt, Dextrose, Spices, Mustard Seed, Stabiliser (Diphosphates), Antioxidant (Sodium Ascorbate), Preservative (Sodium Nitrite)", []),
    ("Vegan sausage", "Coastline Meats", "Water, Pea Protein, Rapeseed Oil, Rice Flour, Soya Protein, Potato Starch, Salt, Spices, Methylcellulose, Alginate Casing", ["gluten"]),
    ("Smoked bacon", "Coastline Meats", "Pork (87%), Water, Salt, Preservatives (Sodium Nitrite, Potassium Nitrate), Antioxidant (Sodium Ascorbate)", []),
    ("Cooked ham", "Coastline Meats", "Pork (90%), Water, Salt, Dextrose, Stabiliser (Triphosphates), Antioxidant (Sodium Ascorbate), Preservative (Sodium Nitrite)", []),
    ("Pepperoni", "Coastline Meats", "Pork, Beef, Salt, Spices, Dextrose, Garlic, Paprika Extract, Antioxidant (Sodium Ascorbate), Preservative (Sodium Nitrite)", ["mustard"]),
    ("Beef meatballs", "Coastline Meats", "Beef (75%), Water, Rusk (Wheat Flour, Salt), Onion, Parsley, Salt, Black Pepper", []),
    ("Chilli con carne", "Estuary Foods", "Beef Mince (45%), Chopped Tomatoes, Red Kidney Beans, Onion, Tomato Purée, Peppers, Water, Celery, Spices (Chilli, Cumin, Paprika), Beef Stock (Water, Beef Extract, Salt, Yeast Extract), Garlic, Cornflour, Sugar, Salt", []),
    ("Three bean chilli", "Estuary Foods", "Chopped Tomatoes, Red Kidney Beans, Black Beans, Cannellini Beans, Onion, Peppers, Sweetcorn, Tomato Purée, Celery, Spices, Garlic, Cornflour, Sugar, Salt", []),
    ("Macaroni cheese", "Estuary Foods", "Cooked Macaroni (Water, Durum Wheat Semolina), Mature Cheddar Cheese (Milk), Milk, Butter (Milk), Wheat Flour, Mustard Powder, Salt, White Pepper", []),
    ("Beef lasagne", "Estuary Foods", "Cooked Pasta (Durum Wheat Semolina, Egg, Water), Beef Mince (20%), Tomatoes, Milk, Onion, Mature Cheddar Cheese (Milk), Carrot, Celery, Wheat Flour, Butter (Milk), Red Wine (Sulphites), Tomato Purée, Garlic, Herbs, Salt, Black Pepper", []),
    ("Steak and ale pie", "Estuary Foods", "Wheat Flour, Beef (25%), Water, Palm Oil, Ale (Water, Malted Barley, Hops, Yeast), Onion, Rapeseed Oil, Modified Maize Starch, Salt, Beef Stock (Beef Extract, Yeast Extract, Salt), Butter (Milk), Black Pepper, Egg Glaze (Egg, Milk)", []),
    ("Cheese and onion pie", "Estuary Foods", "Wheat Flour, Potato, Mature Cheddar Cheese (Milk), Onion, Palm Oil, Water, Milk, Butter (Milk), Mustard Powder, Salt, White Pepper, Egg Glaze (Egg)", []),
    ("Egg mayonnaise", "Estuary Foods", f"Free Range Egg (60%), {MAYO}, Salt, White Pepper", []),
    ("Butter chicken curry", "Spice Route Kitchens", "Chicken Thigh (35%), Tomatoes, Cream (Milk), Onion, Butter (Milk), Cashew Nuts, Rapeseed Oil, Ginger, Garlic, Spices, Dried Fenugreek Leaves, Sugar, Salt", []),
    ("Sri Lankan vegetable curry", "Spice Route Kitchens", "Coconut Extract (30%), Sweet Potato, Butternut Squash, Chickpeas, Spinach, Onion, Tomatoes, Rapeseed Oil, Curry Leaves, Garlic, Ginger, Mustard Seeds, Spices, Lime Juice, Salt", []),
    ("Basmati rice", "Spice Route Kitchens", "Basmati Rice", []),
    ("Naan bread", "Spice Route Kitchens", "Wheat Flour, Water, Yoghurt (Milk), Rapeseed Oil, Sugar, Nigella Seeds, Raising Agent (Sodium Bicarbonate), Salt", ["eggs", "sesame"]),
    ("Onion bhajis", "Spice Route Kitchens", "Onion (60%), Gram Flour, Rapeseed Oil, Rice Flour, Coriander, Green Chilli, Spices (Cumin, Turmeric, Fenugreek), Salt", []),
    ("Mint yoghurt dip", "Spice Route Kitchens", "Yoghurt (Milk), Mint, Sugar, Salt", []),
    # Fish and frozen
    ("Battered cod", "North Sea Frozen", "Cod (Fish) (60%), Wheat Flour, Water, Maize Flour, Raising Agents (Diphosphates, Sodium Carbonates), Salt", []),
    ("Battered haddock", "North Sea Frozen", "Haddock (Fish) (62%), Wheat Flour, Water, Maize Flour, Raising Agents (Diphosphates, Sodium Carbonates), Salt", []),
    ("Scampi", "North Sea Frozen", "Langoustine (Crustacean) (55%), Wheat Flour, Water, Salt, Dextrose", []),
    ("Calamari rings", "North Sea Frozen", "Squid (Mollusc) (55%), Water, Wheat Flour, Breadcrumb (Wheat Flour, Yeast, Salt), Maize Starch, Salt, Rapeseed Oil", []),
    ("Fish fingers", "North Sea Frozen", "Pollock (Fish) (58%), Breadcrumb (Wheat Flour, Water, Yeast, Salt, Paprika, Turmeric), Rapeseed Oil, Wheat Flour, Potato Starch, Salt", []),
    ("Tuna mayonnaise", "North Sea Frozen", f"Tuna (Fish) (60%), {MAYO}", []),
    ("Vegetable nuggets", "North Sea Frozen", "Vegetables (Carrot, Peas, Sweetcorn, Potato), Breadcrumb (Wheat Flour, Water, Yeast, Salt), Wheat Flour, Rapeseed Oil, Onion, Salt, Black Pepper", []),
    ("Vegetable burger", "North Sea Frozen", "Vegetables (Potato, Carrot, Peas, Sweetcorn, Green Beans, Onion), Breadcrumb (Wheat Flour, Yeast, Salt), Rapeseed Oil, Wheat Flour, Potato Flakes, Salt, Spices", ["celery"]),
    ("Onion rings", "North Sea Frozen", "Onion (52%), Wheat Flour, Water, Rapeseed Oil, Maize Flour, Salt, Raising Agent (Sodium Bicarbonate), Dextrose", []),
    ("French fries", "North Sea Frozen", "Potatoes, Sunflower Oil, Dextrose", []),
    # Produce
    ("Fresh cut chips", "Promenade Produce", "Potatoes", []),
    ("Baking potato", "Promenade Produce", "Potato", []),
    ("Lettuce", "Promenade Produce", "Iceberg Lettuce", []),
    ("Romaine lettuce", "Promenade Produce", "Romaine Lettuce", []),
    ("Mixed salad garnish", "Promenade Produce", "Iceberg Lettuce, Cucumber, Tomato, Red Onion", []),
    ("Cucumber", "Promenade Produce", "Cucumber", []),
    ("Rocket", "Promenade Produce", "Rocket", []),
    ("Lemon wedge", "Promenade Produce", "Lemon", []),
    ("Fried onions", "Promenade Produce", "Onion, Rapeseed Oil", []),
    ("Garden peas", "Promenade Produce", "Peas", []),
    ("Avocado smash", "Promenade Produce", "Avocado (95%), Lime Juice, Salt, Chilli", []),
    ("Boiled egg", "Promenade Produce", "Free Range Egg", []),
    ("Pineapple pieces", "Estuary Foods", "Pineapple, Pineapple Juice", []),
    ("Jalapeños", "Estuary Foods", "Jalapeño Peppers, Water, Spirit Vinegar, Salt, Firming Agent (Calcium Chloride), Preservative (Sodium Metabisulphite)", []),
    ("Mushy peas", "Estuary Foods", "Marrowfat Peas (40%), Water, Sugar, Salt, Colours (Tartrazine, Brilliant Blue)", []),
    ("Baked beans", "Estuary Foods", "Haricot Beans (51%), Tomatoes, Water, Sugar, Spirit Vinegar, Modified Cornflour, Salt, Spice Extracts, Herb Extract", []),
    ("Crispy fried onions", "Estuary Foods", "Onions (70%), Palm Oil, Wheat Flour, Salt", []),
    ("Tortilla chips", "Estuary Foods", "Maize, Sunflower Oil, Salt", ["milk"]),
    ("Sun-dried tomatoes", "Estuary Foods", "Sun-dried Tomatoes, Sunflower Oil, Salt, Garlic, Oregano, Acidity Regulator (Citric Acid), Preservative (Sulphur Dioxide)", []),
    ("Strawberry jam", "Estuary Foods", "Sugar, Strawberries, Gelling Agent (Pectin), Acidity Regulator (Citric Acid)", []),
    ("Chocolate hazelnut spread", "Estuary Foods", "Sugar, Palm Oil, Hazelnuts (13%), Skimmed Milk Powder, Fat-Reduced Cocoa Powder, Emulsifier (Soya Lecithin), Vanillin", []),
    ("Yeast extract spread", "Estuary Foods", "Yeast Extract (contains Barley, Wheat, Oats, Rye), Salt, Vegetable Juice Concentrate, Niacin, Thiamin, Riboflavin, Folic Acid, Vitamin B12", []),
    ("Hot honey", "Estuary Foods", "Honey (90%), Chilli, Cider Vinegar", []),
    # Dairy
    ("Cheddar slice", "Dairy Coast", "Cheddar Cheese (Milk), Salt, Starter Culture", []),
    ("Grated mature cheddar", "Dairy Coast", "Mature Cheddar Cheese (Milk), Potato Starch", []),
    ("Mozzarella", "Dairy Coast", "Mozzarella Cheese (Milk), Potato Starch", []),
    ("Parmesan shavings", "Dairy Coast", "Parmigiano Reggiano Cheese (Milk), Egg Lysozyme", []),
    ("Butter portion", "Dairy Coast", "Butter (Milk), Salt", []),
    ("Clotted cream", "Dairy Coast", "Clotted Cream (Milk)", []),
    ("Whipped cream", "Dairy Coast", "Cream (Milk) (93%), Sugar, Emulsifier (Mono- and Diglycerides of Fatty Acids), Propellant (Nitrous Oxide)", []),
    ("Cream cheese", "Dairy Coast", "Cream Cheese (Milk), Salt, Stabiliser (Carob Bean Gum)", []),
    ("Semi-skimmed milk", "Dairy Coast", "Semi-skimmed Milk", []),
    # Sauces
    ("Burger sauce", "Sauce Co", "Rapeseed Oil, Water, Egg Yolk, Spirit Vinegar, Sugar, Gherkin, Mustard Seed, Salt, Paprika", []),
    ("Tartare sauce", "Sauce Co", "Rapeseed Oil, Water, Gherkins, Egg Yolk, Capers, Spirit Vinegar, Sugar, Mustard, Salt, Preservative (Potassium Metabisulphite)", []),
    ("Mayonnaise", "Sauce Co", "Rapeseed Oil, Water, Pasteurised Egg Yolk, Spirit Vinegar, Sugar, Salt, Mustard Flour, Lemon Juice Concentrate", []),
    ("Tomato ketchup", "Sauce Co", "Tomatoes, Spirit Vinegar, Sugar, Salt, Spice and Herb Extracts (contains Celery), Spice", []),
    ("American mustard", "Sauce Co", "Water, Spirit Vinegar, Mustard Seed, Salt, Turmeric, Paprika, Spices", []),
    ("BBQ sauce", "Sauce Co", "Sugar, Tomato Purée, Water, Spirit Vinegar, Modified Maize Starch, Salt, Barley Malt Vinegar, Molasses, Smoke Flavouring, Mustard Flour, Garlic Powder", []),
    ("Sweet chilli sauce", "Sauce Co", "Sugar, Water, Red Chilli, Garlic, Spirit Vinegar, Modified Maize Starch, Salt", []),
    ("Pizza tomato sauce", "Sauce Co", "Tomatoes, Tomato Purée, Olive Oil, Salt, Basil, Oregano, Garlic", []),
    ("Caesar dressing", "Sauce Co", "Rapeseed Oil, Water, Parmesan Cheese (Milk), Egg Yolk, White Wine Vinegar, Garlic, Anchovy (Fish), Lemon Juice, Worcestershire Sauce (Barley Malt Vinegar, Spirit Vinegar, Molasses, Sugar, Salt, Tamarind, Onion, Garlic, Spices), Mustard Flour, Salt", []),
    ("Curry sauce", "Sauce Co", "Water, Wheat Flour, Palm Oil, Sugar, Curry Powder (Coriander, Turmeric, Cumin, Fenugreek, Mustard, Chilli, Ginger), Salt, Onion Powder, Dried Apple, Sultanas, Garlic Powder", []),
    ("Gravy", "Sauce Co", "Water, Potato Starch, Maltodextrin, Wheat Flour, Salt, Palm Oil, Beef Extract, Colour (Ammonia Caramel), Yeast Extract, Barley Malt Extract, Onion Powder, Celery Seed", []),
    ("Garlic butter", "Sauce Co", "Butter (Milk) (80%), Garlic, Parsley, Salt", []),
    ("Garlic dip", "Sauce Co", "Rapeseed Oil, Water, Spirit Vinegar, Garlic, Egg Yolk, Sugar, Salt, Lemon Juice, Mustard Flour", []),
    ("Basil pesto", "Sauce Co", "Basil, Sunflower Oil, Grana Padano Cheese (Milk, Egg Lysozyme), Cashew Nuts, Pine Kernels, Garlic, Salt", ["peanuts"]),
    ("Caramelised red onion chutney", "Sauce Co", "Red Onion, Sugar, Red Wine Vinegar, Balsamic Vinegar (Wine Vinegar, Grape Must, Antioxidant (Sulphur Dioxide)), Salt", []),
    # Ice cream and desserts
    ("Vanilla ice cream", "Seafront Creamery", "Whole Milk, Cream (Milk), Sugar, Skimmed Milk Powder, Glucose Syrup, Vanilla Extract, Stabilisers (Locust Bean Gum, Guar Gum)", ["eggs", "tree_nuts", "peanuts"]),
    ("Vegan vanilla ice", "Seafront Creamery", "Water, Sugar, Coconut Oil, Glucose Syrup, Pea Protein, Stabilisers (Locust Bean Gum, Guar Gum), Vanilla Extract", ["tree_nuts", "peanuts"]),
    ("Wafer cone", "Seafront Creamery", "Wheat Flour, Sugar, Vegetable Oil (Palm, Rapeseed), Soya Lecithin, Salt", ["milk"]),
    ("Fan wafer", "Seafront Creamery", "Wheat Flour, Tapioca Starch, Rapeseed Oil, Soya Lecithin, Salt", ["milk"]),
    ("Chocolate flake", "Seafront Creamery", "Sugar, Whole Milk Powder, Cocoa Mass, Vegetable Fats (Palm, Shea), Emulsifier (Soya Lecithin)", ["tree_nuts", "gluten"]),
    ("Hundreds and thousands", "Seafront Creamery", "Sugar, Rice Starch, Colours (Beetroot Red, Spirulina, Curcumin), Glazing Agent (Carnauba Wax)", []),
    ("Chocolate sauce", "Seafront Creamery", "Sugar, Water, Fat Reduced Cocoa Powder, Glucose Syrup, Salt", ["milk", "soya"]),
    ("Strawberry sauce", "Seafront Creamery", "Glucose-Fructose Syrup, Sugar, Strawberry Purée (15%), Water, Modified Maize Starch, Acidity Regulator (Citric Acid), Colour (Black Carrot Concentrate)", []),
    ("Salted caramel sauce", "Seafront Creamery", "Glucose Syrup, Sweetened Condensed Milk (Whole Milk, Sugar), Sugar, Butter (Milk), Water, Salt, Flavouring", []),
    ("Caramelised biscuit sauce", "Seafront Creamery", "Caramelised Biscuits (58%) (Wheat Flour, Sugar, Vegetable Oils (Palm, Rapeseed), Candy Sugar Syrup, Raising Agent (Sodium Bicarbonate), Soya Flour, Salt, Cinnamon), Rapeseed Oil, Sugar, Emulsifier (Soya Lecithin), Acid (Citric Acid)", []),
    ("Strawberry fruit layer", "Seafront Creamery", "Strawberries (60%), Sugar, Water, Modified Maize Starch, Lemon Juice Concentrate", []),
    ("Glacé cherry", "Seafront Creamery", "Cherries, Glucose-Fructose Syrup, Sugar, Acidity Regulator (Citric Acid), Colour (Anthocyanins), Preservative (Sulphur Dioxide)", []),
    ("Mini marshmallows", "Seafront Creamery", "Sugar, Glucose Syrup, Water, Dextrose, Beef Gelatine, Flavouring, Colours (Beetroot Red)", []),
    ("Cinnamon sugar", "Seafront Creamery", "Sugar, Cinnamon", []),
    ("Hot chocolate powder", "Seafront Creamery", "Sugar, Fat-Reduced Cocoa Powder (22%), Dried Glucose Syrup, Whey Powder (Milk), Salt, Flavouring", ["soya"]),
    ("Espresso", "Seafront Creamery", "Arabica Coffee", []),
    # Frying oils
    ("Frying oil", "Fry Supplies Ltd", "Rapeseed Oil, Soya Oil, Antifoaming Agent (E900)", []),
    ("Rapeseed oil", "Fry Supplies Ltd", "Rapeseed Oil, Antifoaming Agent (E900)", []),
    ("Beef dripping", "Fry Supplies Ltd", "Beef Fat (99.9%), Antioxidant (Rosemary Extract)", []),
]

# Stock items not checked against the supplier's spec for over a year, so the
# dashboard has something to flag. Everything else was checked recently.
STALE = {"Chocolate chip cookie", "Flapjack", "Hot honey", "Mini marshmallows"}

JACKET = ["Baking potato", "Mixed salad garnish"]

# name, category, description, stock item names
MENU = [
    # Pizzas and pasta
    ("Margherita pizza", "Pizzas", "Hand-stretched base, tomato sauce, mozzarella and oregano.", ["Pizza dough", "Pizza tomato sauce", "Mozzarella"]),
    ("Gluten-free margherita pizza", "Pizzas", "Gluten-free base, tomato sauce and mozzarella. Baked in the same oven as our wheat bases.", ["Gluten-free pizza base", "Pizza tomato sauce", "Mozzarella"]),
    ("Ham and pineapple pizza", "Pizzas", "Mozzarella, ham and sweet pineapple.", ["Pizza dough", "Pizza tomato sauce", "Mozzarella", "Cooked ham", "Pineapple pieces"]),
    ("Pepperoni pizza", "Pizzas", "Mozzarella with a generous layer of pepperoni.", ["Pizza dough", "Pizza tomato sauce", "Mozzarella", "Pepperoni"]),
    ("Meat feast pizza", "Pizzas", "BBQ base, pepperoni, meatballs, bacon and caramelised red onion.", ["Pizza dough", "BBQ sauce", "Mozzarella", "Pepperoni", "Beef meatballs", "Smoked bacon", "Caramelised red onion chutney"]),
    ("Spicy chicken pizza", "Pizzas", "Chicken, pepperoni and jalapeños.", ["Pizza dough", "Pizza tomato sauce", "Mozzarella", "Cooked chicken pieces", "Pepperoni", "Jalapeños"]),
    ("Macaroni cheese", "Pasta", "Macaroni in a mature cheddar sauce.", ["Macaroni cheese"]),
    ("Lasagne", "Pasta", "Layers of pasta, beef ragù and béchamel.", ["Beef lasagne"]),
    # Burgers and hot dogs
    ("Quarter pounder cheeseburger", "Burgers", "4oz beef burger with cheese, ketchup and lettuce in a brioche bun.", ["Brioche bun", "Beef burger patty 4oz", "Cheddar slice", "Lettuce", "Tomato ketchup"]),
    ("Half pounder burger", "Burgers", "Two 4oz beef burgers with cheese and burger sauce in a brioche bun.", ["Brioche bun", "Beef burger patty 4oz", "Cheddar slice", "Burger sauce"]),
    ("Double cheeseburger", "Burgers", "Two 2oz beef burgers with cheese in a white bun.", ["White burger bun", "Beef burger patty 2oz", "Cheddar slice"]),
    ("Chicken fillet burger", "Burgers", "Breaded chicken breast with lettuce and mayonnaise in a brioche bun.", ["Brioche bun", "Breaded chicken fillet", "Lettuce", "Mayonnaise"]),
    ("Vegetable burger", "Burgers", "Vegetable burger with ketchup and lettuce in a vegan bun.", ["Vegan burger bun", "Vegetable burger", "Lettuce", "Tomato ketchup"]),
    ("Classic hot dog", "Hot dogs", "Frankfurter in a brioche roll with onions, ketchup and mustard.", ["Brioche hot dog roll", "Frankfurter", "Fried onions", "Tomato ketchup", "American mustard"]),
    ("Chilli cheese dog", "Hot dogs", "Frankfurter topped with chilli con carne and cheddar.", ["Brioche hot dog roll", "Frankfurter", "Chilli con carne", "Grated mature cheddar"]),
    ("Mac and cheese dog", "Hot dogs", "Frankfurter topped with macaroni cheese and crispy onions.", ["Brioche hot dog roll", "Frankfurter", "Macaroni cheese", "Crispy fried onions"]),
    ("Vegan hot dog", "Hot dogs", "Plant-based sausage with onions and ketchup.", ["Vegan hot dog roll", "Vegan sausage", "Fried onions", "Tomato ketchup"]),
    ("Hot dog and fries", "Hot dogs", "Frankfurter with crispy onions in a brioche roll, with fries.", ["Brioche hot dog roll", "Frankfurter", "Crispy fried onions", "French fries"]),
    # Fish and chips
    ("Cod and chips", "Fish and chips", "Battered cod with chips and tartare sauce.", ["Battered cod", "Fresh cut chips", "Tartare sauce", "Lemon wedge"]),
    ("Haddock and chips", "Fish and chips", "Battered haddock with chips and tartare sauce.", ["Battered haddock", "Fresh cut chips", "Tartare sauce", "Lemon wedge"]),
    ("Scampi and chips", "Fish and chips", "Wholetail scampi with chips and tartare sauce.", ["Scampi", "Fresh cut chips", "Tartare sauce", "Lemon wedge"]),
    ("Calamari rings", "Fish and chips", "Crumbed calamari with sweet chilli dip.", ["Calamari rings", "Sweet chilli sauce", "Lemon wedge"]),
    ("Fish fingers and chips", "Fish and chips", "Three fish fingers with chips.", ["Fish fingers", "Fresh cut chips"]),
    ("Chicken mini fillets and chips", "Fish and chips", "Five crispy chicken mini fillets with chips.", ["Chicken goujons", "Fresh cut chips"]),
    ("Sausage and chips", "Fish and chips", "Pork sausage with chips.", ["Pork sausage", "Fresh cut chips"]),
    ("Battered sausage and chips", "Fish and chips", "Battered pork sausage with chips.", ["Battered sausage", "Fresh cut chips"]),
    ("Saveloy and chips", "Fish and chips", "Saveloy with chips.", ["Saveloy", "Fresh cut chips"]),
    # Pies and tea room
    ("Steak and ale pie with chips", "Pies", "Served with chips, gravy and peas.", ["Steak and ale pie", "Fresh cut chips", "Gravy", "Garden peas"]),
    ("Cheese and onion pie with chips", "Pies", "Served with chips and peas.", ["Cheese and onion pie", "Fresh cut chips", "Garden peas"]),
    ("Crumpet brunch", "Light bites", "Buttered crumpets with avocado, sliced egg, rocket and hot honey.", ["Crumpets", "Butter portion", "Avocado smash", "Boiled egg", "Rocket", "Hot honey"]),
    ("Caesar salad", "Salads", "Romaine, croutons, Caesar dressing and parmesan.", ["Romaine lettuce", "Croutons", "Caesar dressing", "Parmesan shavings"]),
    ("Chicken Caesar salad", "Salads", "Caesar salad topped with breaded chicken breast.", ["Romaine lettuce", "Croutons", "Caesar dressing", "Parmesan shavings", "Breaded chicken fillet"]),
    ("Cream tea", "Afternoon tea", "Scone with clotted cream and strawberry jam.", ["Scone", "Clotted cream", "Strawberry jam"]),
    ("Afternoon tea for one", "Afternoon tea", "Sandwiches, a scone with cream and jam, and a mini Victoria sponge.",
     ["Sliced white bread", "Butter portion", "Egg mayonnaise", "Cooked ham", "Cream cheese", "Cucumber", "Scone", "Clotted cream", "Strawberry jam", "Mini Victoria sponge"]),
    # Sandwiches and toasties
    ("Cheese and ham toastie", "Sandwiches", "Served with salad garnish and tortilla chips.", ["Sliced white bread", "Butter portion", "Grated mature cheddar", "Cooked ham", "Mixed salad garnish", "Tortilla chips"]),
    ("Tuna and cheese toastie", "Sandwiches", "Served with salad garnish and tortilla chips.", ["Sliced white bread", "Butter portion", "Tuna mayonnaise", "Grated mature cheddar", "Mixed salad garnish", "Tortilla chips"]),
    ("Bacon sandwich", "Sandwiches", "Smoked bacon on buttered white bread.", ["Sliced white bread", "Butter portion", "Smoked bacon", "Tomato ketchup"]),
    ("Fish finger sandwich", "Sandwiches", "Fish fingers and tartare sauce on buttered white bread.", ["Sliced white bread", "Butter portion", "Fish fingers", "Tartare sauce"]),
    ("Chicken, bacon and mayo sandwich", "Sandwiches", "On brown bread with lettuce.", ["Sliced brown bread", "Cooked chicken pieces", "Smoked bacon", "Mayonnaise", "Lettuce"]),
    ("Sausage and red onion panini", "Sandwiches", "Served with salad garnish and tortilla chips.", ["Panini", "Pork sausage", "Caramelised red onion chutney", "Mixed salad garnish", "Tortilla chips"]),
    ("Mozzarella, cheddar and pesto panini", "Sandwiches", "With sun-dried tomatoes. Served with salad garnish and tortilla chips.",
     ["Panini", "Mozzarella", "Grated mature cheddar", "Sun-dried tomatoes", "Basil pesto", "Mixed salad garnish", "Tortilla chips"]),
    ("Toast with jam", "Sandwiches", "Two slices of buttered toast with strawberry jam.", ["Sliced white bread", "Butter portion", "Strawberry jam"]),
    ("Toast with chocolate spread", "Sandwiches", "Two slices of buttered toast with chocolate hazelnut spread.", ["Sliced white bread", "Butter portion", "Chocolate hazelnut spread"]),
    ("Toast with yeast extract", "Sandwiches", "Two slices of buttered toast with yeast extract.", ["Sliced white bread", "Butter portion", "Yeast extract spread"]),
    # Jacket potatoes
    ("Jacket potato with cheese", "Jacket potatoes", "With butter, grated cheddar and salad garnish.", ["Baking potato", "Butter portion", "Grated mature cheddar", "Mixed salad garnish"]),
    ("Jacket potato with beans", "Jacket potatoes", "With baked beans and salad garnish.", JACKET + ["Baked beans"]),
    ("Jacket potato with tuna mayo", "Jacket potatoes", "With butter, tuna mayonnaise and salad garnish.", ["Baking potato", "Butter portion", "Tuna mayonnaise", "Mixed salad garnish"]),
    ("Jacket potato with chilli con carne", "Jacket potatoes", "With butter, chilli con carne and salad garnish.", ["Baking potato", "Butter portion", "Chilli con carne", "Mixed salad garnish"]),
    ("Jacket potato with three bean chilli", "Jacket potatoes", "With three bean chilli and salad garnish.", JACKET + ["Three bean chilli"]),
    # Sides and snacks
    ("Chips", "Sides", "Freshly cut chips.", ["Fresh cut chips"]),
    ("Fries", "Sides", "Skin-on French fries.", ["French fries"]),
    ("Cheesy chips", "Sides", "Chips topped with grated cheddar.", ["Fresh cut chips", "Grated mature cheddar"]),
    ("Cheesy fries", "Sides", "Fries topped with grated cheddar.", ["French fries", "Grated mature cheddar"]),
    ("Chips and curry sauce", "Chips with dips", None, ["Fresh cut chips", "Curry sauce"]),
    ("Chips and gravy", "Chips with dips", None, ["Fresh cut chips", "Gravy"]),
    ("Chips and beans", "Chips with dips", None, ["Fresh cut chips", "Baked beans"]),
    ("Loaded chilli cheese chips", "Chips with dips", "Chips with chilli con carne, cheddar and jalapeños.", ["Fresh cut chips", "Chilli con carne", "Grated mature cheddar", "Jalapeños"]),
    ("Loaded bacon and cheese chips", "Chips with dips", "Chips with melted cheddar and bacon.", ["Fresh cut chips", "Grated mature cheddar", "Smoked bacon"]),
    ("Onion rings", "Sides", "Six battered onion rings.", ["Onion rings"]),
    ("Garlic bread", "Sides", "Baked pizza dough with garlic butter.", ["Pizza dough", "Garlic butter"]),
    ("Cheesy garlic bread", "Sides", "Garlic bread topped with mozzarella.", ["Pizza dough", "Garlic butter", "Mozzarella"]),
    ("Dough balls", "Sides", "Warm dough balls with garlic dip.", ["Pizza dough", "Garlic dip"]),
    ("Chicken goujons", "Sides", "Crispy chicken breast goujons with BBQ dip.", ["Chicken goujons", "BBQ sauce"]),
    ("Popcorn chicken", "Sides", "Bite-sized crispy chicken with BBQ dip.", ["Popcorn chicken", "BBQ sauce"]),
    ("Vegetable nuggets", "Sides", "Six vegetable nuggets with ketchup.", ["Vegetable nuggets", "Tomato ketchup"]),
    ("Curry sauce", "Sides", None, ["Curry sauce"]),
    ("Gravy", "Sides", None, ["Gravy"]),
    ("Mushy peas", "Sides", None, ["Mushy peas"]),
    ("Baked beans", "Sides", None, ["Baked beans"]),
    ("Bread roll and butter", "Sides", None, ["Bread roll", "Butter portion"]),
    # Kids
    ("Kids burger and fries", "Kids", "2oz beef burger in a white bun with fries.", ["White burger bun", "Beef burger patty 2oz", "French fries"]),
    ("Kids cheeseburger and fries", "Kids", "2oz cheeseburger in a white bun with fries.", ["White burger bun", "Beef burger patty 2oz", "Cheddar slice", "French fries"]),
    ("Kids chicken goujons and fries", "Kids", "Three chicken goujons with fries.", ["Chicken goujons", "French fries"]),
    ("Kids fish fingers and fries", "Kids", "Three fish fingers with fries.", ["Fish fingers", "French fries"]),
    ("Kids vegetable nuggets and fries", "Kids", "Four vegetable nuggets with fries.", ["Vegetable nuggets", "French fries"]),
    ("Kids sausages and fries", "Kids", "Two pork sausages with fries.", ["Pork sausage", "French fries"]),
    # Curry
    ("Butter chicken with rice", "Curry", "Mild, creamy chicken curry with basmati rice.", ["Butter chicken curry", "Basmati rice"]),
    ("Sri Lankan vegetable curry with rice", "Curry", "Coconut vegetable curry with basmati rice. Vegan.", ["Sri Lankan vegetable curry", "Basmati rice"]),
    ("Naan bread", "Curry", None, ["Naan bread"]),
    ("Onion bhajis", "Curry", "Three onion bhajis with mint yoghurt dip.", ["Onion bhajis", "Mint yoghurt dip"]),
    # Cakes and desserts
    ("Toasted teacake", "Cakes", "With butter.", ["Teacake", "Butter portion"]),
    ("Flapjack", "Cakes", None, ["Flapjack"]),
    ("Chocolate chip cookie", "Cakes", None, ["Chocolate chip cookie"]),
    ("Sugared doughnut", "Cakes", "Freshly fried ring doughnut.", ["Doughnut"]),
    ("Chocolate pecan brownie", "Desserts", "Warm brownie with vanilla ice cream and chocolate sauce.", ["Chocolate pecan brownie", "Vanilla ice cream", "Chocolate sauce"]),
    ("Sundae", "Ice cream", "Vanilla ice cream, cream, sauce, sprinkles and a flake.", ["Vanilla ice cream", "Whipped cream", "Strawberry sauce", "Hundreds and thousands", "Chocolate flake"]),
    ("Knickerbocker glory", "Ice cream", "Strawberry layer, ice cream, cream, sprinkles, a cherry, flake and wafer.",
     ["Strawberry fruit layer", "Vanilla ice cream", "Whipped cream", "Hundreds and thousands", "Glacé cherry", "Chocolate flake", "Fan wafer"]),
    ("Kids special sundae", "Ice cream", "Small sundae with chocolate sauce.", ["Vanilla ice cream", "Whipped cream", "Chocolate sauce", "Hundreds and thousands", "Chocolate flake"]),
    ("King cone", "Ice cream", "Soft-serve in a wafer cone with a flake.", ["Wafer cone", "Vanilla ice cream", "Chocolate flake"]),
    ("Kiddy cone", "Ice cream", "Small soft-serve in a wafer cone.", ["Wafer cone", "Vanilla ice cream"]),
    ("Vegan cone", "Ice cream", "Dairy-free vanilla in a wafer cone.", ["Wafer cone", "Vegan vanilla ice"]),
    ("Loaded waffle", "Ice cream", "Belgian waffle with ice cream, caramelised biscuit sauce, chocolate sauce and cream.",
     ["Belgian waffle", "Vanilla ice cream", "Caramelised biscuit sauce", "Chocolate sauce", "Whipped cream"]),
    ("Salted caramel sundae", "Ice cream", "Vanilla ice cream, salted caramel sauce, cream and a flake.", ["Vanilla ice cream", "Salted caramel sauce", "Whipped cream", "Chocolate flake"]),
    ("Mini doughnuts", "Ice cream", "Ten cinnamon sugar mini doughnuts with chocolate dip.", ["Mini doughnut batter", "Cinnamon sugar", "Chocolate sauce"]),
    # Hot drinks
    ("Hot chocolate supreme", "Hot drinks", "Hot chocolate with cream, marshmallows and a wafer.", ["Hot chocolate powder", "Semi-skimmed milk", "Whipped cream", "Mini marshmallows", "Fan wafer"]),
    ("Latte", "Hot drinks", None, ["Espresso", "Semi-skimmed milk"]),
    ("Iced coffee", "Hot drinks", "Espresso over ice with milk, soft-serve and cream.", ["Espresso", "Semi-skimmed milk", "Vanilla ice cream", "Whipped cream"]),
]

KIDS = ["Kids burger and fries", "Kids cheeseburger and fries", "Kids chicken goujons and fries",
        "Kids fish fingers and fries", "Kids vegetable nuggets and fries", "Kids sausages and fries"]
JACKETS = ["Jacket potato with cheese", "Jacket potato with beans", "Jacket potato with tuna mayo",
           "Jacket potato with chilli con carne", "Jacket potato with three bean chilli"]
CHIPPY = ["Cod and chips", "Haddock and chips", "Scampi and chips", "Calamari rings", "Fish fingers and chips",
          "Chicken mini fillets and chips", "Sausage and chips", "Battered sausage and chips", "Saveloy and chips"]
SUNDAES = ["Sundae", "Knickerbocker glory", "Kids special sundae", "King cone", "Kiddy cone"]

# name, site, notes, statement, menu item names, equipment [(name, kind, medium, stock names)]
OUTLETS = [
    ("Jukebox Diner", "Main Park", "Table service diner with milkshake bar.", None,
     ["Margherita pizza", "Gluten-free margherita pizza", "Ham and pineapple pizza", "Pepperoni pizza", "Meat feast pizza",
      "Spicy chicken pizza", "Macaroni cheese", "Lasagne", "Quarter pounder cheeseburger", "Chicken fillet burger",
      "Vegetable burger", "Hot dog and fries", "Caesar salad", "Chicken Caesar salad", "Fries", "Cheesy fries",
      "Onion rings", "Garlic bread", "Cheesy garlic bread", "Dough balls", "Chicken goujons",
      "Kids chicken goujons and fries", "Kids sausages and fries", "Sundae", "Knickerbocker glory", "Kids special sundae"],
     [("Fryer 1", "fryer", "Rapeseed oil", ["French fries"]),
      ("Fryer 2", "fryer", "Rapeseed oil", ["Chicken goujons", "Breaded chicken fillet", "Onion rings", "Vegetable burger"]),
      ("Pizza oven", "oven", None, ["Pizza dough", "Gluten-free pizza base"])]),
    ("Promenade Tea Rooms", "Seafront", "Sea-view restaurant with afternoon teas; takes event bookings.", None,
     ["Cod and chips", "Haddock and chips", "Scampi and chips", "Calamari rings", "Battered sausage and chips",
      "Steak and ale pie with chips", "Cheese and onion pie with chips", "Crumpet brunch", "Jacket potato with cheese",
      "Jacket potato with tuna mayo", "Jacket potato with three bean chilli", "Chips", "Cheesy chips", "Mushy peas",
      "Curry sauce", "Gravy", "Kids fish fingers and fries", "Cream tea", "Afternoon tea for one",
      "Chocolate pecan brownie", "Sundae", "Knickerbocker glory", "Latte", "Hot chocolate supreme"],
     [("Range fryer 1", "fryer", "Beef dripping", ["Battered cod", "Battered haddock", "Battered sausage"]),
      ("Range fryer 2", "fryer", "Rapeseed oil", ["Scampi", "Calamari rings", "Fish fingers", "French fries"]),
      ("Chip pan", "fryer", "Beef dripping", ["Fresh cut chips"])]),
    ("The Mariner", "Seafront", "Traditional fish and chips, eat in or takeaway.", None,
     CHIPPY + ["Chips", "Cheesy chips", "Curry sauce", "Gravy", "Mushy peas", "Baked beans", "Bread roll and butter",
               "Jacket potato with cheese", "Jacket potato with chilli con carne", "Jacket potato with three bean chilli"],
     [("Fryer 1", "fryer", "Frying oil", ["Battered cod", "Battered haddock", "Battered sausage", "Saveloy"]),
      ("Fryer 2", "fryer", "Frying oil", ["Scampi", "Calamari rings", "Chicken goujons", "Fish fingers"]),
      ("Fryer 3", "fryer", "Frying oil", ["Fresh cut chips"])]),
    ("Shell Cove Café", "Aquarium", "Tea room and ice cream parlour.", None,
     ["Cheese and ham toastie", "Tuna and cheese toastie", "Bacon sandwich", "Fish finger sandwich",
      "Chicken, bacon and mayo sandwich", "Sausage and red onion panini", "Mozzarella, cheddar and pesto panini",
      "Toast with jam", "Toast with chocolate spread", "Toast with yeast extract", "Jacket potato with beans",
      "Jacket potato with tuna mayo", "Cod and chips", "Toasted teacake", "Flapjack", "Chocolate chip cookie",
      "Sugared doughnut", "Kids fish fingers and fries", "Kids vegetable nuggets and fries",
      "Hot chocolate supreme", "Latte"] + SUNDAES,
     [("Doughnut fryer", "fryer", "Rapeseed oil", ["Doughnut"]),
      ("Fryer", "fryer", "Frying oil", ["Battered cod", "Fish fingers", "Vegetable nuggets", "French fries", "Fresh cut chips"]),
      ("Panini grill", "other", None, ["Panini", "Sliced white bread", "Basil pesto", "Tuna mayonnaise"])]),
    ("Dino Bites Café", "Main Park", "Family burger café; order at the till.", "All our items may contain traces of nuts.",
     ["Quarter pounder cheeseburger", "Half pounder burger", "Double cheeseburger", "Chicken fillet burger",
      "Vegetable burger", "Classic hot dog", "Chicken goujons", "Popcorn chicken", "Vegetable nuggets", "Fries",
      "Jacket potato with cheese", "Jacket potato with beans", "Jacket potato with chilli con carne",
      "Jacket potato with three bean chilli", "Hot chocolate supreme"] + KIDS,
     [("Fryer 1", "fryer", "Rapeseed oil", ["French fries"]),
      ("Fryer 2", "fryer", "Rapeseed oil", ["Chicken goujons", "Popcorn chicken", "Fish fingers", "Vegetable nuggets", "Vegetable burger"])]),
    ("Top Dogs", "Pier", "Hot dog stand.", None,
     ["Classic hot dog", "Chilli cheese dog", "Mac and cheese dog", "Vegan hot dog", "Fries", "Cheesy fries"],
     [("Griddle", "other", None, ["Frankfurter", "Vegan sausage"]),
      ("Fryer", "fryer", "Rapeseed oil", ["French fries"])]),
    ("Chips 'n' Dips", "Pier", "Takeaway chips with toppings.", None,
     ["Chips", "Cheesy chips", "Chips and curry sauce", "Chips and gravy", "Chips and beans",
      "Loaded chilli cheese chips", "Loaded bacon and cheese chips"],
     [("Fryer", "fryer", "Frying oil", ["Fresh cut chips"])]),
    ("The Spice Pot", "Main Park", "Curry kiosk.", None,
     ["Butter chicken with rice", "Sri Lankan vegetable curry with rice", "Naan bread", "Onion bhajis"],
     [("Fryer", "fryer", "Rapeseed oil", ["Onion bhajis"])]),
    ("Scoops Ice Cream Parlour", "Seafront", "Sundaes, waffles and hot drinks.", None,
     SUNDAES + ["Vegan cone", "Salted caramel sundae", "Loaded waffle", "Mini doughnuts", "Hot chocolate supreme",
                "Latte", "Iced coffee"],
     [("Mini doughnut fryer", "fryer", "Rapeseed oil", ["Mini doughnut batter"])]),
]


def seed_sample_data() -> str:
    if db.session.scalar(db.select(db.func.count(StockItem.id))):
        return "Stock items already exist; sample data not loaded."
    allergens = {a.code: a for a in db.session.scalars(db.select(Allergen))}
    by_id = {a.id: a for a in allergens.values()}
    from .helpers import keyword_pairs

    keywords = keyword_pairs()
    today = date.today()
    suppliers = {name: Supplier(name=name, email=email, phone=phone) for name, (email, phone) in SUPPLIERS.items()}
    codes: dict[str, int] = {}
    stock = {}
    for n, (name, supplier, text, may) in enumerate(STOCK):
        prefix = "".join(w[0] for w in supplier.split()).upper()
        codes[prefix] = codes.get(prefix, 1000) + 1
        checked = today - timedelta(days=400 + 13 * n % 90 if name in STALE else 3 + 17 * n % 150)
        s = StockItem(name=name, supplier=suppliers[supplier], product_code=f"{prefix}-{codes[prefix]}",
                      last_checked=checked, may_contain=[allergens[c] for c in may])
        for pos, part in enumerate(split_ingredients(text)):
            s.ingredients.append(Ingredient(text=part, position=pos,
                                            allergens=[by_id[i] for i in sorted(match_allergens(part, keywords))]))
        db.session.add(s)
        stock[name] = s
    menu = {}
    for name, category, description, parts in MENU:
        m = MenuItem(name=name, category=category, description=description)
        m.components = [MenuItemComponent(stock_item=stock[p], position=i) for i, p in enumerate(parts)]
        db.session.add(m)
        menu[name] = m
    for name, site, notes, statement, items, equipment in OUTLETS:
        o = Outlet(name=name, site=site, notes=notes, statement=statement, menu_items=[menu[i] for i in items])
        for eq_name, kind, medium, cooked in equipment:
            o.equipment.append(Equipment(name=eq_name, kind=kind, medium=stock[medium] if medium else None,
                                         stock_items=[stock[c] for c in cooked]))
        db.session.add(o)
    db.session.commit()
    return (f"Loaded {len(SUPPLIERS)} suppliers, {len(STOCK)} stock items, {len(MENU)} menu items "
            f"and {len(OUTLETS)} outlets.")
