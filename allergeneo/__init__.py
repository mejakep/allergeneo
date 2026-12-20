"""Allergeneo: allergen and ingredient information for catering outlets."""
from pathlib import Path

from flask import Flask, render_template
from flask_login import current_user
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import Config
from .extensions import csrf, db, login_manager, migrate


@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_connection, connection_record):
    # WAL lets gunicorn workers read while one writes; foreign keys on.
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


def create_app(config_object=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)
    if not app.config.get("TESTING"):
        app.config["DATA_PATH"].mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"

    from . import audit
    audit.register(Session)

    from .models import User

    @login_manager.user_loader
    def load_user(user_id: str):
        user = db.session.get(User, int(user_id))
        return user if user is not None and not user.archived else None

    from . import admin, menu, outlets, stock, suppliers, users
    from .auth import bp as auth_bp
    from .helpers import render_ingredient
    from .views import bp as main_bp

    for blueprint in (auth_bp, main_bp, stock.bp, menu.bp, outlets.bp, admin.bp, suppliers.bp, users.bp):
        app.register_blueprint(blueprint)
    from .permissions import enforce_role
    app.before_request(enforce_role)
    app.jinja_env.globals["render_ingredient"] = render_ingredient
    # A global, not a context variable, so imported macros can see it too.
    app.jinja_env.globals["can_edit"] = lambda: current_user.is_authenticated and current_user.is_admin
    # Reading photos needs the Tesseract files from scripts/fetch_ocr.py.
    ocr_dir = Path(app.static_folder) / "vendor" / "tesseract"
    app.jinja_env.globals["ocr_available"] = lambda: (ocr_dir / "tesseract.min.js").exists()

    from .cli import register_cli
    register_cli(app)

    @app.context_processor
    def inject_globals():
        return {"app_version": app.config["APP_VERSION"]}

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403,
                               message="You have view-only access, so you can't change anything here. "
                                       "Ask an admin if you need to."), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404, message="Page not found"), 404

    return app
