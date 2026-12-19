"""View-only users: they can look at everything allergen-related but every
write, and the admin-only pages, are refused."""
import re

import pytest
from flask import g

from allergeneo.models import AuditEntry, StockItem, User
from allergeneo.permissions import VIEWER_POSTS
from allergeneo.sample import seed_sample_data

PW = "a long enough pw"


@pytest.fixture
def viewer(db):
    user = User(email="viewer@example.com", role="viewer")
    user.set_password(PW)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def as_viewer(app, viewer):
    client = app.test_client()
    g.pop("_login_user", None)
    client.post("/login", data={"email": "viewer@example.com", "password": PW})
    return client


def as_(client):
    # Tests share one app context, so drop Flask-Login's cached user between clients.
    g.pop("_login_user", None)
    return client


def test_viewer_can_look_at_everything_allergen_related(as_viewer, db):
    seed_sample_data()
    stock = db.session.scalar(db.select(StockItem).where(StockItem.name == "Battered cod"))
    for url in ["/", "/stock/", f"/stock/{stock.id}", "/menu/", "/menu/1", "/suppliers/", "/suppliers/1",
                "/outlets/", "/outlets/1", "/account/password"]:
        assert as_(as_viewer).get(url).status_code == 200, url
    pdf = as_(as_viewer).get("/outlets/1/matrix.pdf")
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"


@pytest.mark.parametrize("url", ["/users/", "/users/new", "/users/1", "/settings", "/keywords", "/print",
                                 "/audit", "/stock/new", "/stock/review", "/menu/new", "/outlets/new", "/suppliers/new"])
def test_viewer_cannot_open_admin_pages(as_viewer, url):
    resp = as_(as_viewer).get(url)
    assert resp.status_code == 403
    assert b"view-only access" in resp.data


def test_viewer_writes_are_refused_and_change_nothing(as_viewer, db):
    seed_sample_data()
    stock = db.session.scalar(db.select(StockItem).where(StockItem.name == "Battered cod"))
    before = db.session.scalar(db.select(db.func.count(AuditEntry.id)))
    for url, data in [(f"/stock/{stock.id}", {"name": "Hacked"}), (f"/stock/{stock.id}/archive", {}),
                      ("/stock/new", {"name": "New"}), ("/outlets/1/details", {"name": "Hacked"}),
                      ("/menu/1/duplicate", {}), ("/suppliers/quick", {"name": "New"}),
                      ("/print", {"only": "all"}), ("/users/new", {"email": "x@example.com"})]:
        assert as_(as_viewer).post(url, data=data).status_code == 403, url
    db.session.expire_all()
    assert stock.name == "Battered cod" and not stock.archived
    assert db.session.scalar(db.select(db.func.count(AuditEntry.id))) == before


def test_every_post_route_is_refused_for_viewers(app, as_viewer):
    """Default deny: a new POST route is admin-only unless added to VIEWER_POSTS."""
    checked = 0
    for rule in app.url_map.iter_rules():
        if "POST" not in rule.methods or rule.endpoint in VIEWER_POSTS:
            continue
        url = re.sub(r"<(?:\w+:)?(\w+)>", lambda m: "matrix" if m.group(1) == "kind" else "1", rule.rule)
        assert as_(as_viewer).post(url).status_code == 403, rule.rule
        checked += 1
    assert checked > 20


def test_viewer_can_change_own_password_and_log_out(as_viewer, db, viewer):
    resp = as_(as_viewer).post("/account/password", data={"current": PW, "new": "another long password",
                                                           "confirm": "another long password"})
    assert resp.status_code == 302
    db.session.refresh(viewer)
    assert viewer.check_password("another long password")
    assert as_(as_viewer).post("/logout").status_code == 302


def test_viewer_sees_no_admin_links_in_nav(as_viewer):
    nav = as_(as_viewer).get("/").get_data(as_text=True).split("</nav>")[0]
    assert "/users/" not in nav and "/settings" not in nav and "/audit" not in nav
    assert "/stock/" in nav and "/outlets/" in nav


def test_admin_sets_roles(logged_in, db, admin):
    logged_in.post("/users/new", data={"email": "v@example.com", "password": PW, "confirm": PW, "role": "viewer"})
    v = db.session.scalar(db.select(User).where(User.email == "v@example.com"))
    assert v.role == "viewer"
    logged_in.post(f"/users/{v.id}", data={"email": v.email, "role": "admin"})
    db.session.refresh(v)
    assert v.role == "admin"
    logged_in.post(f"/users/{v.id}", data={"email": v.email, "role": "superuser"})
    db.session.refresh(v)
    assert v.role == "admin"
    page = logged_in.get("/users/").get_data(as_text=True)
    assert "View only" not in page and "Admin" in page


def test_admin_cannot_change_own_role(logged_in, db, admin):
    resp = logged_in.post(f"/users/{admin.id}", data={"email": admin.email, "role": "viewer"},
                          follow_redirects=True)
    assert b"change your own role" in resp.data
    db.session.refresh(admin)
    assert admin.role == "admin"


def test_new_users_default_to_view_only(logged_in):
    page = logged_in.get("/users/new").get_data(as_text=True)
    assert re.search(r'value="viewer"\s+checked', page)


def test_role_change_is_audited(logged_in, db):
    logged_in.post("/users/new", data={"email": "v@example.com", "password": PW, "confirm": PW, "role": "viewer"})
    v = db.session.scalar(db.select(User).where(User.email == "v@example.com"))
    logged_in.post(f"/users/{v.id}", data={"email": v.email, "role": "admin"})
    entry = db.session.scalars(db.select(AuditEntry).where(AuditEntry.entity_type == "User",
                                                           AuditEntry.entity_id == v.id)
                               .order_by(AuditEntry.id.desc())).first()
    assert '"role"' in (entry.after or "") and "admin" in entry.after


def test_create_admin_restores_admin_role(app, db, viewer):
    result = app.test_cli_runner().invoke(args=["create-admin", "--email", "viewer@example.com",
                                                "--password", "brand new password"])
    assert "saved" in result.output
    db.session.refresh(viewer)
    assert viewer.role == "admin" and viewer.check_password("brand new password")


def test_viewer_screens_are_read_only(as_viewer, db):
    seed_sample_data()
    stock = db.session.scalar(db.select(StockItem).where(StockItem.name == "Battered cod"))
    page = as_(as_viewer).get(f"/stock/{stock.id}").get_data(as_text=True)
    assert 'class="bare" disabled' in page
    assert ">Save<" not in page and "Archive" not in page and "History" not in page
    assert stock.last_checked.isoformat() in page  # shows the real date, not today
    page = as_(as_viewer).get("/menu/1").get_data(as_text=True)
    assert 'class="bare" disabled' in page and "Duplicate" not in page and ">Save<" not in page
    page = as_(as_viewer).get("/suppliers/1").get_data(as_text=True)
    assert 'class="bare" disabled' in page and ">Save<" not in page
    page = as_(as_viewer).get("/outlets/3").get_data(as_text=True)  # The Mariner
    assert "Add to menu" not in page and "Remove" not in page and "Save details" not in page
    assert "Copy" not in page and "Add equipment" not in page
    assert "Fryer 2" in page and "Also cooks:" in page and "Matrix PDF" in page
    for url in ["/stock/", "/menu/", "/suppliers/", "/outlets/"]:
        assert "New " not in as_(as_viewer).get(url).get_data(as_text=True).split("</h1>")[1].split("</div>")[0], url


def test_admin_screens_stay_editable(logged_in, db):
    seed_sample_data()
    page = logged_in.get("/stock/1").get_data(as_text=True)
    assert 'class="bare">' in page and ">Save<" in page and "Archive" in page
    assert "Add to menu" in logged_in.get("/outlets/1").get_data(as_text=True)


def test_viewer_dashboard_lists_outlet_documents(as_viewer):
    seed_sample_data()
    page = as_(as_viewer).get("/").get_data(as_text=True)
    assert "Outlet documents" in page and "Jukebox Diner" in page and "/outlets/1/matrix.pdf" in page
    assert "Needs attention" not in page and "Recent changes" not in page and "New stock item" not in page


def test_viewer_pdf_does_not_count_as_a_print(as_viewer, app, db, admin):
    seed_sample_data()
    from allergeneo import documents
    from allergeneo.models import Outlet
    outlet = db.session.get(Outlet, 1)
    assert as_(as_viewer).get("/outlets/1/matrix.pdf").status_code == 200
    assert documents.last_printed_ref(outlet) is None
    assert not db.session.scalars(db.select(AuditEntry).where(AuditEntry.action == "print")).all()
    admin_client = app.test_client()
    as_(admin_client).post("/login", data={"email": "admin@example.com", "password": "correct horse battery"})
    assert as_(admin_client).get("/outlets/1/matrix.pdf").status_code == 200
    assert documents.last_printed_ref(outlet) is not None


def test_viewer_dashboard_has_fsa_alerts_widget(as_viewer):
    assert 'class="panel fsa-alerts"' in as_(as_viewer).get("/").get_data(as_text=True)


def test_viewer_can_search_and_print_both_without_logging(as_viewer, app, db, admin):
    from allergeneo.models import AuditEntry, Outlet
    from allergeneo.sample import seed_sample_data
    seed_sample_data()
    c = as_(as_viewer)
    assert "Jukebox Diner" in c.get("/search?q=jukebox").get_data(as_text=True)
    outlet = db.session.scalar(db.select(Outlet).where(Outlet.name == "Top Dogs"))
    r = c.get(f"/outlets/{outlet.id}/both.pdf")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    assert not db.session.scalars(db.select(AuditEntry).where(AuditEntry.action == "print")).all()
    page = c.get(f"/outlets/{outlet.id}").get_data(as_text=True)
    assert "to reprint" not in page and "Change tags" not in page
