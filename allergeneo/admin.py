"""Settings, keyword dictionary and printing screens."""
from __future__ import annotations

import re
from datetime import datetime

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from . import documents
from .extensions import db
from .helpers import all_allergens, form_str, get_or_404
from .models import AllergenKeyword, Outlet, Settings

bp = Blueprint("admin", __name__)
bp.before_request(login_required(lambda: None))

LOGO_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "svg": "image/svg+xml", "webp": "image/webp"}


def uploads_dir():
    path = current_app.config["DATA_PATH"] / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path


@bp.route("/settings", methods=["GET", "POST"])
def settings():
    s = Settings.get()
    if request.method == "POST":
        s.company_name = form_str("company_name") or s.company_name
        colour = form_str("brand_colour") or s.brand_colour
        if re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
            s.brand_colour = colour
        s.company_statement = request.form.get("company_statement", "").strip()
        upload = request.files.get("logo")
        if upload and upload.filename:
            ext = upload.filename.rsplit(".", 1)[-1].lower()
            if ext not in LOGO_TYPES:
                flash("Logo must be PNG, JPG, SVG or WebP.", "error")
                return redirect(url_for("admin.settings"))
            name = f"logo-{datetime.now().strftime('%Y%m%d%H%M%S')}.{ext}"
            upload.save(uploads_dir() / name)
            s.logo_filename = name
        if request.form.get("remove_logo"):
            s.logo_filename = None
        db.session.commit()
        flash("Settings saved. They apply to every outlet's next printout.", "success")
        return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", s=s)


@bp.route("/settings/logo")
def logo():
    s = Settings.get()
    if not s.logo_filename:
        abort(404)
    path = uploads_dir() / s.logo_filename
    if not path.exists():
        abort(404)
    return send_file(path, mimetype=LOGO_TYPES.get(path.suffix.lstrip("."), "application/octet-stream"))


@bp.route("/keywords", methods=["GET", "POST"])
def keywords():
    if request.method == "POST":
        if request.form.get("delete"):
            kw = get_or_404(AllergenKeyword, request.form.get("delete", type=int))
            db.session.delete(kw)
            db.session.commit()
            flash(f"Removed \u201c{kw.phrase}\u201d.", "success")
        else:
            phrase = (form_str("phrase") or "").lower()
            allergen_id = request.form.get("allergen", type=int)
            if phrase and allergen_id:
                exists = db.session.scalar(db.select(AllergenKeyword).where(
                    AllergenKeyword.phrase == phrase, AllergenKeyword.allergen_id == allergen_id))
                if not exists:
                    db.session.add(AllergenKeyword(phrase=phrase, allergen_id=allergen_id))
                    db.session.commit()
                    flash(f"Added \u201c{phrase}\u201d. It applies to ingredient lists pasted from now on.", "success")
        return redirect(url_for("admin.keywords"))
    allergens = all_allergens()
    by_allergen = {a.id: [] for a in allergens}
    for kw in db.session.scalars(db.select(AllergenKeyword).order_by(AllergenKeyword.phrase)):
        by_allergen.setdefault(kw.allergen_id, []).append(kw)
    return render_template("admin/keywords.html", allergens=allergens, by_allergen=by_allergen)


@bp.route("/outlets/<int:outlet_id>/<kind>.pdf")
def outlet_pdf(outlet_id: int, kind: str):
    if kind not in documents.KINDS:
        abort(404)
    outlet = get_or_404(Outlet, outlet_id)
    pdf, ref = documents.render_pdf(outlet, kind)
    if current_user.is_admin:
        # A viewer looking at a PDF hasn't printed it for the outlet, so it
        # mustn't clear "changed since last printed".
        documents.record_print(outlet, kind, ref)
        db.session.commit()
    import io

    return send_file(io.BytesIO(pdf), mimetype="application/pdf",
                     download_name=documents.filename(outlet, kind),
                     as_attachment=request.args.get("download") == "1")


@bp.route("/print", methods=["GET", "POST"])
def print_all():
    outlets = list(db.session.scalars(db.select(Outlet).where(Outlet.archived.is_(False)).order_by(Outlet.name)))
    status = []
    for o in outlets:
        current = documents.content_fingerprint(o)
        last = documents.last_printed_ref(o)
        status.append((o, current, last))
    if request.method == "POST":
        only_changed = request.form.get("only") == "changed"
        chosen = [o for o, cur, last in status if not only_changed or cur != last]
        if not chosen:
            flash("Nothing has changed since the last print.", "info")
            return redirect(url_for("admin.print_all"))
        import io

        data = documents.bundle(chosen)
        stamp = documents.local_now().strftime("%Y-%m-%d")
        return send_file(io.BytesIO(data), mimetype="application/zip", as_attachment=True,
                         download_name=f"allergeneo-documents-{stamp}.zip")
    return render_template("admin/print.html", status=status)
