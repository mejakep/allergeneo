import json

from flask import g

from allergeneo.models import AuditEntry, User

PW = "a long enough pw"


def _add(client, email="sam@example.com", name="Sam", pw=PW, confirm=None, role="admin"):
    return client.post("/users/new", data={"email": email, "name": name, "password": pw, "role": role,
                                           "confirm": pw if confirm is None else confirm})


def _user(db, email):
    return db.session.scalar(db.select(User).where(User.email == email))


def test_create_user_and_log_in(logged_in, client, db, app):
    resp = _add(logged_in, email="Sam@Example.com")
    assert resp.status_code == 302
    sam = _user(db, "sam@example.com")
    assert sam.name == "Sam" and sam.check_password(PW)
    assert b"Sam" in logged_in.get("/users/").data
    other = app.test_client()
    assert other.post("/login", data={"email": "sam@example.com", "password": PW}).status_code == 302
    assert other.get("/users/").status_code == 200


def test_create_rejects_short_mismatched_and_duplicate(logged_in, db):
    _add(logged_in, pw="short")
    _add(logged_in, confirm="something different")
    _add(logged_in, email="admin@example.com")
    assert db.session.scalar(db.select(db.func.count(User.id))) == 1


def test_archived_user_cannot_log_in_and_is_logged_out(logged_in, db, app):
    # Tests share one app context, so drop Flask-Login's cached user between clients.
    def as_(client):
        g.pop("_login_user", None)
        return client

    _add(logged_in)
    sam = _user(db, "sam@example.com")
    other = app.test_client()
    as_(other).post("/login", data={"email": "sam@example.com", "password": PW})
    assert as_(other).get("/users/").status_code == 200
    assert as_(logged_in).post(f"/users/{sam.id}/archive").status_code == 302
    db.session.refresh(sam)
    assert sam.archived
    assert as_(other).get("/users/").status_code == 302  # session no longer valid
    as_(other).post("/login", data={"email": "sam@example.com", "password": PW})
    assert as_(other).get("/users/").status_code == 302
    as_(logged_in).post(f"/users/{sam.id}/restore")
    as_(other).post("/login", data={"email": "sam@example.com", "password": PW})
    assert as_(other).get("/users/").status_code == 200
    actions = [e.action for e in db.session.scalars(
        db.select(AuditEntry).where(AuditEntry.entity_type == "User", AuditEntry.entity_id == sam.id))]
    assert "archive" in actions and "restore" in actions


def test_cannot_archive_yourself(logged_in, db, admin):
    logged_in.post(f"/users/{admin.id}/archive")
    db.session.refresh(admin)
    assert not admin.archived


def test_set_password_and_audit_hides_hash(logged_in, db):
    _add(logged_in)
    sam = _user(db, "sam@example.com")
    logged_in.post(f"/users/{sam.id}/password", data={"password": "another good one", "confirm": "another good one"})
    db.session.refresh(sam)
    assert sam.check_password("another good one")
    entries = list(db.session.scalars(db.select(AuditEntry).where(AuditEntry.entity_type == "User")))
    blob = " ".join((e.before or "") + (e.after or "") for e in entries)
    assert "password_hash" not in blob and "scrypt" not in blob and "pbkdf2" not in blob
    update = [e for e in entries if e.action == "update"][-1]
    assert json.loads(update.after) == {"password": "(changed)"}
    assert update.user_email == "admin@example.com"


def test_edit_details(logged_in, db):
    _add(logged_in)
    sam = _user(db, "sam@example.com")
    logged_in.post(f"/users/{sam.id}", data={"email": "samuel@example.com", "name": "Samuel"})
    db.session.refresh(sam)
    assert (sam.email, sam.name) == ("samuel@example.com", "Samuel")
