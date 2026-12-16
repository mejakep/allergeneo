"""Shared helpers for views and templates."""
from __future__ import annotations

from datetime import date

from flask import abort, request
from markupsafe import Markup, escape

from .extensions import db
from .ingredients import keyword_spans
from .models import Allergen, AllergenKeyword, Ingredient


def all_allergens() -> list[Allergen]:
    return list(db.session.scalars(db.select(Allergen).order_by(Allergen.display_order)))


def keyword_pairs() -> list[tuple[str, int]]:
    return [(k.phrase, k.allergen_id) for k in db.session.scalars(db.select(AllergenKeyword))]


def get_or_404(model, ident):
    obj = db.session.get(model, ident)
    if obj is None:
        abort(404)
    return obj


def form_str(name: str) -> str | None:
    value = (request.form.get(name) or "").strip()
    return value or None


def form_date(name: str) -> date | None:
    value = form_str(name)
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def form_ids(name: str) -> list[int]:
    out = []
    for v in request.form.getlist(name):
        try:
            out.append(int(v))
        except ValueError:
            continue
    return out


def render_ingredient(ingredient: Ingredient, phrases_by_allergen: dict[int, list[str]]) -> Markup:
    """Ingredient text with its allergen words in bold.

    If an ingredient is tagged but none of its allergen keywords appear in
    the text, the whole ingredient is bold so the allergen is never hidden.
    """
    text = ingredient.text
    if not ingredient.allergens:
        return escape(text)
    phrases = [p for a in ingredient.allergens for p in phrases_by_allergen.get(a.id, [])]
    spans = keyword_spans(text, phrases)
    if not spans:
        return Markup("<strong>") + escape(text) + Markup("</strong>")
    out = Markup("")
    pos = 0
    for start, end in spans:
        out += escape(text[pos:start]) + Markup("<strong>") + escape(text[start:end]) + Markup("</strong>")
        pos = end
    return out + escape(text[pos:])


def phrases_by_allergen() -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for phrase, allergen_id in keyword_pairs():
        out.setdefault(allergen_id, []).append(phrase)
    return out
