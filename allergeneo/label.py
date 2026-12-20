"""Picking the parts we need out of label text that was pasted or read from a photo.

People paste more than the ingredients list: the product name, allergy
advice, "may contain" warnings, nutrition, storage and so on. Photos read
by OCR are the same, with extra line breaks. ``read_label`` finds:

* the ingredients list, which is what goes in the ingredients box;
* any "may contain" statement, or "made in a factory that also handles…",
  used to tick the may-contain boxes;
* any separate allergy advice ("Contains: milk"), used only to check that
  the ingredients list mentions every allergen the label declares.

Allergens are found with the same keyword dictionary as everything else:
no extra rules. When in doubt it keeps text rather than drops it, because
a cut-off ingredients list loses allergens and leftover text is easy to
see and delete.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from .ingredients import match_allergens, split_ingredients

# "For allergens, see ingredients in bold." names allergens but declares none.
_IN_BOLD = re.compile(r"[^.\n():]*\b(?:in|shown in|highlighted in|in\s+the)\s+(?:bold|capitals|caps)\b[^.\n()]*\.?", re.I)

# "Ingredients:" at the start of a line or followed by a colon or dash.
# Photos: OCR often misreads the capital I ("\\ngredients", "|ngredients", "lngredients").
_ING = r"(?<![A-Za-z])[\\|!1lI]?ngred[il1]ents?"
_HEADING = re.compile(rf"(?:^|(?<=\n))[ \t]*{_ING}\b[ \t]*(?:list)?[ \t]*[:\-\u2013]?|{_ING}[ \t]*(?:list)?[ \t]*[:\-\u2013]", re.I)

_MAY_CONTAIN = r"\bmay\s+(?:also\s+)?contain\b"
# "Made in a factory that also handles nuts", "produced on a line that uses
# sesame", "made in the same factory as products containing peanuts".
_FACTORY = (r"\b(?:made|produced|manufactured|packed|prepared|baked|processed|packaged)\b[^.]{0,80}?"
            r"\b(?:factory|site|premises|environment|kitchen|bakery|line|equipment|plant|facility)\b[^.]{0,60}?"
            r"\b(?:handles?|handling|uses?|using|processes|processing|contains?|containing|also)\b")
# "Made in a nut free factory" or "doesn't handle nuts" warns of nothing.
_NEGATED = re.compile(r"\b(?:not|no|free|never|without)\b|n't\b", re.I)
_ALLERGY = r"\b(?:allergy|allergen|allergens|allergies)\b(?:\s+(?:advice|information|info))?\s*:?|(?:^|(?<=[.\n]))\s*contains\b\s*:?"

# Sections that always end the ingredients list, even inside brackets: OCR
# often adds or drops a bracket, and none of these appear inside a real list.
_HARD_STOPS = re.compile("|".join([
    r"\ba[l1]{1,2}er[gq](?:y|en)\s+(?:advice|information|info)\b",  # OCR: "Alergy", "Allerqy"
    r"\bnutrition(?:al)?\b",
    r"\btypical\s+values?\b",
    r"\b(?:cooking|preparation|heating|storage|usage)\s+(?:instructions|guidelines)\b",
    r"\bkeep\s+(?:refrigerated|frozen|chilled)\b",
    r"\b(?:best\s+before|use\s+by|display\s+until)\b",
    r"\b(?:net|gross)\s+(?:weight|wt|quantity|contents)\b",
    r"\b(?:lot|batch|approval|msc)\s+(?:number|no)\b",
    r"\bcatching\s+(?:area|method)\b",
    r"\b(?:\w+\s+)?origin\s*:",
]), re.I)

# A line that starts a new labelled field: "MSC number:", "Chicken Origin:".
_FIELD = re.compile(r"[ \t]*[A-Z][A-Za-z]*(?:[ \t]+[A-Za-z]+){0,3}[ \t]*:")

# Where the ingredients list ends. Only counted outside brackets.
_STOPS = re.compile("|".join([
    _HARD_STOPS.pattern,
    _MAY_CONTAIN,
    _ALLERGY,
    r"\b(?:made|produced|manufactured|packed|prepared|baked|processed)(?:\s+and\s+(?:packed|produced|manufactured|distributed))?"
    r"\s+(?:(?:in|on|at)\s+(?:a|an|the|our)\b|by\b|for\b)",
    r"\bfree\s+from\b",
    r"\b(?:not\s+)?suitable\s+for\b",
    r"\bnutrition(?:al)?\b",
    r"\btypical\s+values?\b",
    r"\benergy\b\s*(?:\(|kj|kcal)",
    r"\bstorage\b",
    r"\bstore\s+(?:in|at|below|refrigerated|frozen|chilled)\b",
    r"\bkeep\s+(?:refrigerated|frozen|chilled|in)\b",
    r"\bonce\s+opened\b",
    r"\b(?:best\s+before|use\s+by|display\s+until)\b",
    r"\b(?:cooking|preparation|heating)\s+(?:instructions|guidelines)\b",
    r"\bdirections\b",
    r"\bnet\s+(?:weight|wt|quantity|contents)\b",
    r"\bserving\s+suggestion\b",
    r"\b(?:produce|product)\s+of\b",
    r"\bcountry\s+of\s+origin\b",
    r"\bpackaged\s+in\s+a\s+protective\s+atmosphere\b",
    r"\bdistributed\s+by\b",
    r"\bwarning\b",
    r"\bplease\s+recycle\b|\brecycl",
]), re.I)


@dataclass
class LabelReading:
    ingredients: str
    changed: bool  # the ingredients differ from what was pasted
    removed: str = ""  # everything that isn't the ingredients list
    may_contain_text: str = ""
    may_contain: list[int] = field(default_factory=list)
    declared_text: str = ""
    declared: list[int] = field(default_factory=list)  # allergens the allergy advice names
    missing: list[int] = field(default_factory=list)  # declared but in no ingredient
    unlisted: list[int] = field(default_factory=list)  # in an ingredient but not declared
    joined: list[str] = field(default_factory=list)  # words rejoined across line breaks


def _normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


_BROKEN = re.compile(r"(\w+)-\n\s*([a-z]\w*)")


def _join_broken_words(text: str) -> tuple[str, list[str]]:
    """OCR keeps the printer's hyphenation: "Soy-" at the end of one line
    and "bean" on the next. Join those so keywords match ("Soy-bean" would
    not count as soya), and say which words were joined so they can be
    checked."""
    joined = []

    def join(m):
        joined.append(m.group(1) + m.group(2))
        return m.group(1) + m.group(2)
    return _BROKEN.sub(join, text), joined


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" \n\t,;")


def _depths(text: str) -> list[int]:
    out, depth = [], 0
    for ch in text:
        if ch in "([{":
            depth += 1
        out.append(depth)
        if ch in ")]}":
            depth = max(0, depth - 1)
    return out


def _sentence_end(text: str, start: int, depth: list[int]) -> int:
    """End of the sentence starting at ``start``: a full stop outside
    brackets (not a decimal point), a blank line, a line that starts a new
    labelled field ("MSC number: ..."), a section that always ends the
    list, or the end of the text."""
    for i in range(start, len(text)):
        ch = text[i]
        if ch == "." and depth[i] == 0 and not (i + 1 < len(text) and text[i + 1].isdigit()):
            return i + 1
        if ch == "\n" and (text[i + 1:i + 2] == "\n" or _FIELD.match(text, i + 1)):
            return i
        if _HARD_STOPS.match(text, i) and (i == 0 or not text[i - 1].isalnum()):
            return i
    return len(text)


def _sections(text: str, pattern: str, depth: list[int], in_brackets: bool = False) -> list[tuple[int, int]]:
    """Spans running from each match of ``pattern`` to the end of its
    sentence, or with ``in_brackets`` also inside brackets, to the bracket's end."""
    spans = []
    for m in re.finditer(pattern, text, re.I | re.M):
        if depth[m.start()] == 0:
            spans.append((m.start(), _sentence_end(text, m.end(), depth)))
        elif in_brackets:
            close = text.find(")", m.end())
            spans.append((m.start(), close if close >= 0 else len(text)))
    return spans


def read_label(text: str, keywords: Iterable[tuple[str, int]]) -> LabelReading:
    keywords = list(keywords)
    raw, joined = _join_broken_words(_normalise(text or ""))
    if not raw:
        return LabelReading(ingredients="", changed=False)
    clean = _IN_BOLD.sub(" ", raw)
    clean = re.sub(r"\(\s*\)", " ", clean)
    depth = _depths(clean)

    heading = _HEADING.search(clean)
    start = heading.end() if heading else 0
    end = len(clean)
    for m in _STOPS.finditer(clean, start):
        if m.start() > start and (depth[m.start()] == 0 or _HARD_STOPS.match(clean, m.start())):
            end = m.start()
            break
    ingredients = _flat(clean[start:end]).rstrip(".").strip()

    may = [clean[a:b] for a, b in _sections(clean, _MAY_CONTAIN, depth, in_brackets=True)]
    may += [clean[a:b] for a, b in _sections(clean, _FACTORY, depth)
            if not _NEGATED.search(clean[a:b]) and (a >= end or a < start)]
    may_text = _flat(" ".join(may))
    declared_spans = [(a, b) for a, b in _sections(clean, _ALLERGY, depth) if a >= end or a < start]
    declared_text = " ".join(clean[a:b] for a, b in declared_spans)
    # "Allergy advice: may contain nuts" is a may-contain warning, not a declaration.
    declared_text = _flat(re.sub(_MAY_CONTAIN + r"[^.]*\.?", " ", declared_text, flags=re.I))

    found: set[int] = set()
    for part in split_ingredients(ingredients):
        found |= match_allergens(part, keywords)
    may_ids = match_allergens(may_text, keywords) if may_text else set()
    declared = match_allergens(declared_text, keywords) if declared_text else set()

    removed = _flat(" ... ".join(p for p in (_flat(clean[:start]), _flat(clean[end:])) if p))
    return LabelReading(
        ingredients=ingredients,
        changed=_flat(raw).rstrip(".") != ingredients,
        removed=removed,
        may_contain_text=may_text,
        may_contain=sorted(may_ids),
        declared_text=declared_text,
        declared=sorted(declared),
        missing=sorted(declared - found),
        unlisted=sorted(found - declared) if declared else [],
        joined=joined,
    )
