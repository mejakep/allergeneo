"""Splitting supplier ingredient text and spotting allergen ingredients."""
import re
from collections.abc import Iterable


def split_ingredients(text: str) -> list[str]:
    """Split a supplier ingredient list on top-level commas and semicolons.

    Bracketed sub-ingredients stay with their parent, so
    ``"Bun (wheat flour, water), salt."`` gives
    ``["Bun (wheat flour, water)", "salt"]``.
    """
    text = re.sub(r"^\s*ingredients\s*:\s*", "", text.strip(), flags=re.IGNORECASE)
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch in ",;" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    parts.append("".join(current))
    cleaned = [p.strip().rstrip(".").strip() for p in parts]
    return [p for p in cleaned if p]


def _pattern(phrase: str) -> re.Pattern[str]:
    words = r"\s+".join(re.escape(w) for w in phrase.split())
    return re.compile(rf"(?<![\w-]){words}(?![\w-])", re.IGNORECASE)


def match_allergens(ingredient: str, keywords: Iterable[tuple[str, int]]) -> set[int]:
    """Return allergen ids whose keywords appear in ``ingredient``.

    ``keywords`` is an iterable of ``(phrase, allergen_id)``.
    """
    found: set[int] = set()
    for phrase, allergen_id in keywords:
        if allergen_id in found:
            continue
        if _pattern(phrase).search(ingredient):
            found.add(allergen_id)
    return found


def keyword_spans(ingredient: str, phrases: Iterable[str]) -> list[tuple[int, int]]:
    """Character spans in ``ingredient`` matching any phrase, merged and sorted."""
    spans = []
    for phrase in phrases:
        spans.extend(m.span() for m in _pattern(phrase).finditer(ingredient))
    spans.sort()
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged
