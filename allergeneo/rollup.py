"""Allergen roll-up: the rules in SPEC.md "Derived values" and
"Shared cooking equipment". Nothing here writes to the database."""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Allergen, Equipment, MenuItem, Outlet, StockItem


def stock_contains(stock: StockItem) -> list[Allergen]:
    """Allergens tagged on any of a stock item's ingredients."""
    seen: dict[int, Allergen] = {}
    for ingredient in stock.ingredients:
        for allergen in ingredient.allergens:
            seen.setdefault(allergen.id, allergen)
    return sorted(seen.values(), key=lambda a: a.display_order)


@dataclass
class AllergenProfile:
    """Contains / may-contain for one menu item, with the reason for each."""

    contains: dict[int, list[str]] = field(default_factory=dict)
    may_contain: dict[int, list[str]] = field(default_factory=dict)
    allergens: dict[int, Allergen] = field(default_factory=dict)

    def _add(self, bucket: dict[int, list[str]], allergen: Allergen, reason: str) -> None:
        self.allergens[allergen.id] = allergen
        reasons = bucket.setdefault(allergen.id, [])
        if reason not in reasons:
            reasons.append(reason)

    def add_contains(self, allergen: Allergen, reason: str) -> None:
        self._add(self.contains, allergen, reason)

    def add_may_contain(self, allergen: Allergen, reason: str) -> None:
        self._add(self.may_contain, allergen, reason)

    def finalise(self) -> "AllergenProfile":
        # "Contains" always wins over "may contain".
        for allergen_id in list(self.may_contain):
            if allergen_id in self.contains:
                del self.may_contain[allergen_id]
        return self

    def _sorted(self, ids) -> list[Allergen]:
        return sorted((self.allergens[i] for i in ids), key=lambda a: a.display_order)

    @property
    def contains_list(self) -> list[Allergen]:
        return self._sorted(self.contains)

    @property
    def may_contain_list(self) -> list[Allergen]:
        return self._sorted(self.may_contain)

    def state(self, allergen: Allergen) -> str | None:
        if allergen.id in self.contains:
            return "contains"
        if allergen.id in self.may_contain:
            return "may_contain"
        return None

    def reasons(self, allergen: Allergen) -> list[str]:
        return self.contains.get(allergen.id) or self.may_contain.get(allergen.id) or []


def equipment_for(stock: StockItem, outlet: Outlet | None) -> list[Equipment]:
    if outlet is None:
        return []
    return [eq for eq in outlet.equipment if any(s.id == stock.id for s in eq.stock_items)]


def menu_item_profile(menu_item: MenuItem, outlet: Outlet | None = None) -> AllergenProfile:
    """Allergens for a menu item, optionally at a specific outlet.

    Without an outlet this is the item's base profile. With an outlet,
    the outlet's bulk cooking equipment adds:

    * the cooking medium's allergens as **contains**;
    * allergens contained by other stock items on the same equipment
      as **may contain**.
    """
    profile = AllergenProfile()
    for stock in menu_item.stock_items:
        for allergen in stock_contains(stock):
            profile.add_contains(allergen, stock.name)
        for allergen in stock.may_contain:
            profile.add_may_contain(allergen, stock.name)

        for eq in equipment_for(stock, outlet):
            if eq.medium is not None:
                for allergen in stock_contains(eq.medium):
                    profile.add_contains(allergen, f"{stock.name} cooked in {eq.medium.name} ({eq.name})")
                for allergen in eq.medium.may_contain:
                    profile.add_may_contain(allergen, f"{eq.medium.name} ({eq.name})")
            for other in eq.stock_items:
                if other.id == stock.id:
                    continue
                for allergen in stock_contains(other):
                    profile.add_may_contain(allergen, f"{eq.name} also cooks {other.name}")
    return profile.finalise()


@dataclass
class IngredientLine:
    """One stock item's entry in a menu item's combined ingredient list."""

    stock: StockItem
    cooked_in: list[Equipment]


def ingredient_lines(menu_item: MenuItem, outlet: Outlet | None = None) -> list[IngredientLine]:
    return [IngredientLine(stock=s, cooked_in=equipment_for(s, outlet)) for s in menu_item.stock_items]
