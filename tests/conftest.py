import pytest

from allergeneo import create_app
from allergeneo.config import TestConfig
from allergeneo.extensions import db as _db
from allergeneo.models import Allergen, Ingredient, StockItem, User
from allergeneo.reference import seed_reference_data


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        _db.create_all()
        seed_reference_data()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def db(app):
    return _db


@pytest.fixture
def allergen(db):
    def get(code: str) -> Allergen:
        return db.session.scalar(db.select(Allergen).where(Allergen.code == code))
    return get


@pytest.fixture
def make_stock(db, allergen):
    def make(name, ingredients=(), may_contain=()):
        """ingredients: list of (text, [allergen codes])."""
        stock = StockItem(name=name)
        for pos, (text, codes) in enumerate(ingredients):
            stock.ingredients.append(
                Ingredient(text=text, position=pos, allergens=[allergen(c) for c in codes])
            )
        stock.may_contain = [allergen(c) for c in may_contain]
        db.session.add(stock)
        db.session.flush()
        return stock
    return make


@pytest.fixture
def admin(db):
    user = User(email="admin@example.com")
    user.set_password("correct horse battery")
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def logged_in(client, admin):
    client.post("/login", data={"email": "admin@example.com", "password": "correct horse battery"})
    return client
