import re

from allergeneo.models import AuditEntry


def test_dashboard_requires_login(client):
    r = client.get("/")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_login_and_logout(client, admin, db):
    r = client.post("/login", data={"email": "ADMIN@example.com", "password": "correct horse battery"})
    assert r.status_code == 302
    assert client.get("/").status_code == 200
    client.post("/logout")
    assert client.get("/").status_code == 302
    actions = [e.action for e in db.session.scalars(db.select(AuditEntry))]
    assert "login" in actions and "logout" in actions


def test_bad_password_is_logged(client, admin, db):
    r = client.post("/login", data={"email": "admin@example.com", "password": "nope"})
    assert b"incorrect" in r.data
    assert db.session.scalar(db.select(AuditEntry).where(AuditEntry.action == "login_failed"))


def test_open_redirect_blocked(client, admin):
    r = client.post("/login?next=//evil.example", data={"email": "admin@example.com", "password": "correct horse battery"})
    assert r.headers["Location"] == "/"


def test_healthz(client):
    assert client.get("/healthz").json == {"status": "ok"}


def test_login_page_shows_logo_and_favicon(client):
    html = client.get("/login").text
    assert 'alt="Allergeneo"' in html
    files = re.findall(r'/static/(brand/[\w.-]+)', html)
    assert {"brand/favicon.ico", "brand/favicon.svg", "brand/apple-touch-icon.png", "brand/logo-wordmark.svg"} <= set(files)
    for name in files:
        assert client.get(f"/static/{name}").status_code == 200
