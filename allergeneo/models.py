"""Database models.

Stock items are the single source of truth for ingredients and allergens.
Menu items, outlet menus and documents never store allergen data; it is
computed on demand in :mod:`allergeneo.rollup`.
"""
from datetime import date, datetime, timezone

from flask_login import UserMixin
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Audited:
    """Mixin: changes to these models are written to the audit log.

    ``__audit_relations__`` lists collection relationships whose membership
    changes should be recorded (as lists of ids).
    """

    __audit_relations__: tuple[str, ...] = ()
    __audit_exclude__: tuple[str, ...] = ()


ingredient_allergens = db.Table(
    "ingredient_allergens",
    db.Column("ingredient_id", ForeignKey("ingredients.id", ondelete="CASCADE"), primary_key=True),
    db.Column("allergen_id", ForeignKey("allergens.id"), primary_key=True),
)

stock_may_contain = db.Table(
    "stock_may_contain",
    db.Column("stock_item_id", ForeignKey("stock_items.id", ondelete="CASCADE"), primary_key=True),
    db.Column("allergen_id", ForeignKey("allergens.id"), primary_key=True),
)

outlet_menu_items = db.Table(
    "outlet_menu_items",
    db.Column("outlet_id", ForeignKey("outlets.id", ondelete="CASCADE"), primary_key=True),
    db.Column("menu_item_id", ForeignKey("menu_items.id", ondelete="CASCADE"), primary_key=True),
)

equipment_stock_items = db.Table(
    "equipment_stock_items",
    db.Column("equipment_id", ForeignKey("equipment.id", ondelete="CASCADE"), primary_key=True),
    db.Column("stock_item_id", ForeignKey("stock_items.id", ondelete="CASCADE"), primary_key=True),
)


ROLES = {"admin": "Admin", "viewer": "View only"}


class User(UserMixin, Audited, db.Model):
    """A login: an admin who can change everything, or a viewer who can only
    look. Users are archived, never deleted."""

    __tablename__ = "users"
    __audit_exclude__ = ("password_hash",)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str | None] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))
    archived: Mapped[bool] = mapped_column(default=False, server_default="0")
    role: Mapped[str] = mapped_column(String(16), default="admin", server_default="admin")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def role_label(self) -> str:
        return ROLES.get(self.role, self.role)

    @property
    def is_active(self) -> bool:  # Flask-Login refuses inactive users
        return not self.archived

    @property
    def display_name(self) -> str:
        return self.name or self.email

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Allergen(db.Model):
    """One of the 14 UK regulated allergens. Seeded and fixed."""

    __tablename__ = "allergens"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    short_name: Mapped[str] = mapped_column(String(32))
    display_order: Mapped[int] = mapped_column(default=0)

    def __repr__(self) -> str:
        return f"<Allergen {self.code}>"


class AllergenKeyword(Audited, db.Model):
    """A word or phrase that suggests an ingredient contains an allergen."""

    __tablename__ = "allergen_keywords"

    id: Mapped[int] = mapped_column(primary_key=True)
    phrase: Mapped[str] = mapped_column(String(128))
    allergen_id: Mapped[int] = mapped_column(ForeignKey("allergens.id"))
    allergen: Mapped[Allergen] = relationship()


class Supplier(Audited, db.Model):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    address: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(64))
    website: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    def __repr__(self) -> str:
        return f"<Supplier {self.name!r}>"


class StockItem(Audited, db.Model):
    __tablename__ = "stock_items"
    __audit_relations__ = ("may_contain",)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    product_code: Mapped[str | None] = mapped_column(String(128))
    last_checked: Mapped[date | None]
    notes: Mapped[str | None] = mapped_column(Text)
    archived: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    supplier: Mapped[Supplier | None] = relationship()
    ingredients: Mapped[list["Ingredient"]] = relationship(
        back_populates="stock_item",
        order_by="Ingredient.position",
        cascade="all, delete-orphan",
    )
    may_contain: Mapped[list[Allergen]] = relationship(
        secondary=stock_may_contain, order_by=Allergen.display_order
    )

    def __repr__(self) -> str:
        return f"<StockItem {self.name!r}>"


class Ingredient(Audited, db.Model):
    """One ingredient of a stock item, as listed by the supplier.

    Ingredients tagged with allergens print in bold and make up the stock
    item's "contains".
    """

    __tablename__ = "ingredients"
    __audit_relations__ = ("allergens",)

    id: Mapped[int] = mapped_column(primary_key=True)
    stock_item_id: Mapped[int] = mapped_column(ForeignKey("stock_items.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(default=0)
    text: Mapped[str] = mapped_column(Text)

    stock_item: Mapped[StockItem] = relationship(back_populates="ingredients")
    allergens: Mapped[list[Allergen]] = relationship(
        secondary=ingredient_allergens, order_by=Allergen.display_order
    )


class MenuItem(Audited, db.Model):
    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text)
    archived: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    components: Mapped[list["MenuItemComponent"]] = relationship(
        back_populates="menu_item",
        order_by="MenuItemComponent.position",
        cascade="all, delete-orphan",
    )
    outlets: Mapped[list["Outlet"]] = relationship(
        secondary=outlet_menu_items, back_populates="menu_items"
    )

    @property
    def stock_items(self) -> list[StockItem]:
        return [c.stock_item for c in self.components]


class MenuItemComponent(Audited, db.Model):
    """A stock item used in a menu item, in display order."""

    __tablename__ = "menu_item_components"

    id: Mapped[int] = mapped_column(primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id", ondelete="CASCADE"))
    stock_item_id: Mapped[int] = mapped_column(ForeignKey("stock_items.id"))
    position: Mapped[int] = mapped_column(default=0)

    menu_item: Mapped[MenuItem] = relationship(back_populates="components")
    stock_item: Mapped[StockItem] = relationship()


class Outlet(Audited, db.Model):
    __tablename__ = "outlets"
    __audit_relations__ = ("menu_items",)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    site: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    statement: Mapped[str | None] = mapped_column(Text)
    archived: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    menu_items: Mapped[list[MenuItem]] = relationship(
        secondary=outlet_menu_items, back_populates="outlets"
    )
    equipment: Mapped[list["Equipment"]] = relationship(
        back_populates="outlet", cascade="all, delete-orphan", order_by="Equipment.name"
    )


class Equipment(Audited, db.Model):
    """Bulk cooking equipment at one outlet (fryer, steamer, oven)."""

    __tablename__ = "equipment"
    __audit_relations__ = ("stock_items",)

    id: Mapped[int] = mapped_column(primary_key=True)
    outlet_id: Mapped[int] = mapped_column(ForeignKey("outlets.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str | None] = mapped_column(String(64))
    medium_id: Mapped[int | None] = mapped_column(ForeignKey("stock_items.id"))

    outlet: Mapped[Outlet] = relationship(back_populates="equipment")
    medium: Mapped[StockItem | None] = relationship(foreign_keys=[medium_id])
    stock_items: Mapped[list[StockItem]] = relationship(
        secondary=equipment_stock_items, order_by=StockItem.name
    )


class Settings(Audited, db.Model):
    """Company-wide settings. A single row."""

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_name: Mapped[str] = mapped_column(String(255), default="Your Company")
    logo_filename: Mapped[str | None] = mapped_column(String(255))
    brand_colour: Mapped[str] = mapped_column(String(16), default="#1f4e79")
    company_statement: Mapped[str] = mapped_column(Text, default="")

    @classmethod
    def get(cls) -> "Settings":
        settings = db.session.get(cls, 1)
        if settings is None:
            settings = cls(id=1)
            db.session.add(settings)
            db.session.flush()
        return settings


class AuditEntry(db.Model):
    __tablename__ = "audit_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    user_email: Mapped[str | None] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(32))
    entity_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_id: Mapped[int | None] = mapped_column(index=True)
    summary: Mapped[str | None] = mapped_column(String(255))
    before: Mapped[str | None] = mapped_column(Text)  # JSON
    after: Mapped[str | None] = mapped_column(Text)  # JSON
