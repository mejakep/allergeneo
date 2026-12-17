import time
from pathlib import Path

import click
from flask import Flask, current_app

from .extensions import db


def _db_file() -> Path | None:
    uri = current_app.config["SQLALCHEMY_DATABASE_URI"]
    if uri.startswith("sqlite:///"):
        return Path(uri.removeprefix("sqlite:///"))
    return None


def register_cli(app: Flask) -> None:
    @app.cli.command("seed-reference")
    def seed_reference():
        """Insert the 14 allergens, starter keywords and default settings."""
        from .reference import seed_reference_data

        seed_reference_data()
        click.echo("Reference data ready.")

    @app.cli.command("seed-sample")
    def seed_sample():
        """Load made-up sample stock, menu items and outlets (empty database only)."""
        from .sample import seed_sample_data

        click.echo(seed_sample_data())

    @app.cli.command("ensure-admin")
    def ensure_admin():
        """Create the first admin from ADMIN_EMAIL / ADMIN_PASSWORD if no users exist."""
        from .models import User

        if db.session.scalar(db.select(db.func.count(User.id))):
            click.echo("Admin already exists.")
            return
        email = current_app.config.get("ADMIN_EMAIL")
        password = current_app.config.get("ADMIN_PASSWORD")
        if not email or not password:
            click.echo("No users yet: set ADMIN_EMAIL and ADMIN_PASSWORD in .env.", err=True)
            return
        user = User(email=email.strip().lower(), role="admin")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Created admin {user.email}.")

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(email, password):
        """Create an admin, or reset a user's password (restoring them if archived
        and making them an admin). This is the way back in if nobody can log in."""
        from .models import User

        email = email.strip().lower()
        user = db.session.scalar(db.select(User).where(User.email == email)) or User(email=email)
        user.set_password(password)
        user.archived = False
        user.role = "admin"
        db.session.add(user)
        db.session.commit()
        click.echo(f"User {email} saved.")

    @app.cli.command("backup")
    @click.option("--label", default="manual")
    def backup(label):
        """Back up the SQLite database to DATA_PATH/backups."""
        from .backup import backup_database

        path = _db_file()
        if path is None:
            click.echo("Not a SQLite database; skipping.")
            return
        target = backup_database(path, current_app.config["DATA_PATH"] / "backups",
                                 current_app.config["BACKUP_KEEP_DAYS"], label)
        click.echo(f"Backup written to {target}" if target else "No database yet; nothing to back up.")

    @app.cli.command("backup-loop")
    @click.option("--hour", default=3, help="Local hour to run the nightly backup.")
    def backup_loop(hour):
        """Run forever, taking a backup once a night."""
        from datetime import datetime, timedelta

        from .backup import backup_database

        while True:
            now = datetime.now()
            run_at = now.replace(hour=hour, minute=0, second=0, microsecond=0)
            if run_at <= now:
                run_at += timedelta(days=1)
            time.sleep((run_at - now).total_seconds())
            path = _db_file()
            if path:
                backup_database(path, current_app.config["DATA_PATH"] / "backups",
                                current_app.config["BACKUP_KEEP_DAYS"], "nightly")
