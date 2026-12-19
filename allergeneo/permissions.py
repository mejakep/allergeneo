"""Who may do what. Admins can do everything. Viewers can look at stock,
menu items, suppliers and outlets and open outlet PDFs, but every write is
refused here, in one place, so a new route is admin-only unless it is a
plain GET on a page that is not listed below."""
from __future__ import annotations

from flask import abort, request
from flask_login import current_user

# POSTs a viewer may make: their own session and password.
VIEWER_POSTS = {"auth.login", "auth.logout", "auth.change_password"}

# Pages a viewer may not even open.
ADMIN_BLUEPRINTS = {"users"}
ADMIN_PAGES = {"admin.settings", "admin.keywords", "admin.print_all", "main.audit",
               "stock.new", "stock.review", "menu.new", "outlets.new", "suppliers.new"}


def viewer_may(endpoint: str | None, method: str) -> bool:
    endpoint = endpoint or ""
    if endpoint in VIEWER_POSTS:
        return True
    if method not in ("GET", "HEAD", "OPTIONS"):
        return False
    return endpoint not in ADMIN_PAGES and endpoint.split(".")[0] not in ADMIN_BLUEPRINTS


def enforce_role():
    """before_request hook: refuse anything a viewer may not do."""
    if not current_user.is_authenticated or current_user.is_admin:
        return None
    if not viewer_may(request.endpoint, request.method):
        abort(403)
    return None
