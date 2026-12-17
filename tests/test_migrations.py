"""Upgrading a populated database must not lose rows.

SQLite batch migrations rebuild tables by dropping and recreating them;
with foreign keys enforced, dropping stock_items cascades deletes into
ingredients, allergen tags and so on. migrations/env.py turns enforcement
off for migrations; this test guards that.
"""
import sqlite3

import pytest
from flask_migrate import downgrade, upgrade

from allergeneo import create_app
from allergeneo.config import Config

INITIAL = "32ef248f065b"
TS = "2026-12-01 00:00:00"

CHILD_TABLES = ("ingredients", "ingredient_allergens", "stock_may_contain", "equipment",
                "equipment_stock_items", "menu_item_components", "outlet_menu_items",
                "audit_entries", "allergen_keywords")


def _populate(path):
    c = sqlite3.connect(path)
    c.executescript(f"""
    INSERT INTO allergens (id, code, name, short_name, display_order) VALUES
        (1, 'gluten', 'Cereals containing gluten', 'Gluten', 1), (2, 'milk', 'Milk', 'Milk', 2);
    INSERT INTO allergen_keywords (phrase, allergen_id) VALUES ('wheat', 1), ('milk', 2);
    INSERT INTO users (id, email, password_hash, created_at) VALUES (1, 'a@example.com', 'x', '{TS}');
    INSERT INTO audit_entries (timestamp, user_id, action, entity_type) VALUES ('{TS}', 1, 'login', 'User');
    INSERT INTO stock_items (id, name, supplier, archived, created_at, updated_at) VALUES
        (1, 'Bun', 'Bakers Ltd', 0, '{TS}', '{TS}'), (2, 'Rapeseed oil', ' Oils Co ', 0, '{TS}', '{TS}'),
        (3, 'Cheese', 'Bakers Ltd', 0, '{TS}', '{TS}'), (4, 'Salt', NULL, 0, '{TS}', '{TS}');
    INSERT INTO ingredients (id, stock_item_id, position, text) VALUES
        (1, 1, 0, 'Wheat flour'), (2, 1, 1, 'Water'), (3, 3, 0, 'Milk');
    INSERT INTO ingredient_allergens VALUES (1, 1), (3, 2);
    INSERT INTO stock_may_contain VALUES (1, 2);
    INSERT INTO outlets (id, name, archived, created_at, updated_at) VALUES (1, 'Pier Cafe', 0, '{TS}', '{TS}');
    INSERT INTO equipment (id, outlet_id, name, medium_id) VALUES (1, 1, 'Fryer 1', 2);
    INSERT INTO equipment_stock_items VALUES (1, 1), (1, 3);
    INSERT INTO menu_items (id, name, archived, created_at, updated_at) VALUES (1, 'Cheese bun', 0, '{TS}', '{TS}');
    INSERT INTO menu_item_components (menu_item_id, stock_item_id, position) VALUES (1, 1, 0), (1, 3, 1);
    INSERT INTO outlet_menu_items VALUES (1, 1);
    """)
    c.commit()
    c.close()


def _counts(path):
    c = sqlite3.connect(path)
    counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in CHILD_TABLES + ("stock_items",)}
    c.close()
    return counts


@pytest.fixture
def migrating_app(tmp_path):
    path = tmp_path / "allergeneo.db"

    class MigrationConfig(Config):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{path}"
        DATA_PATH = tmp_path

    app = create_app(MigrationConfig)
    with app.app_context():
        yield app, path


def test_upgrade_keeps_every_row(migrating_app):
    app, path = migrating_app
    upgrade(revision=INITIAL)
    _populate(path)
    before = _counts(path)
    upgrade()
    assert _counts(path) == before
    c = sqlite3.connect(path)
    links = dict(c.execute(
        "SELECT s.name, p.name FROM stock_items s LEFT JOIN suppliers p ON p.id = s.supplier_id"))
    assert links == {"Bun": "Bakers Ltd", "Rapeseed oil": "Oils Co", "Cheese": "Bakers Ltd", "Salt": None}
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert c.execute("SELECT email, role FROM users").fetchall() == [("a@example.com", "admin")]
    # And back down again without losing anything.
    downgrade(revision=INITIAL)
    assert _counts(path) == before


def test_upgrade_recovers_from_failed_first_attempt(migrating_app):
    """The first release of the suppliers migration could fail half-way,
    leaving an empty suppliers table and Alembic's temp table behind."""
    app, path = migrating_app
    upgrade(revision=INITIAL)
    _populate(path)
    before = _counts(path)
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE suppliers (id INTEGER NOT NULL PRIMARY KEY, name VARCHAR(255) NOT NULL UNIQUE,
        address TEXT, email VARCHAR(255), phone VARCHAR(64), website VARCHAR(255), created_at DATETIME NOT NULL);
    CREATE TABLE _alembic_tmp_stock_items (id INTEGER);
    """)
    c.close()
    upgrade()
    assert _counts(path) == before
    c = sqlite3.connect(path)
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "_alembic_tmp_stock_items" not in tables
    assert c.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == 2


def test_foreign_keys_back_on_for_the_app(migrating_app):
    app, path = migrating_app
    upgrade()
    from allergeneo.extensions import db
    with db.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
