from allergeneo.ingredients import keyword_spans, match_allergens, split_ingredients


def test_split_keeps_brackets_together():
    text = "Ingredients: Bun (Wheat Flour, Water, Yeast), Salt; Sugar."
    assert split_ingredients(text) == ["Bun (Wheat Flour, Water, Yeast)", "Salt", "Sugar"]


def test_split_ignores_empty_parts():
    assert split_ingredients("Water,, Salt, ") == ["Water", "Salt"]


def test_match_uses_word_boundaries():
    keywords = [("wheat", 1), ("milk", 2), ("brazil nut", 3)]
    assert match_allergens("Wheat flour", keywords) == {1}
    assert match_allergens("Buckwheat flour", keywords) == set()
    assert match_allergens("Skimmed MILK powder", keywords) == {2}
    assert match_allergens("Brazil  nuts", keywords) == set()
    assert match_allergens("Brazil nut pieces", keywords) == {3}


def test_keyword_spans_merge():
    assert keyword_spans("egg yolk", ["egg", "egg yolk"]) == [(0, 8)]
