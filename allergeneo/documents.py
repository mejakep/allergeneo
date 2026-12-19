"""Printed documents (SPEC.md "Printed documents"): per-outlet menu
ingredients document and allergen matrix, rendered to PDF with WeasyPrint."""
from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import current_app, render_template

from .extensions import db
from .helpers import all_allergens, phrases_by_allergen
from .models import AuditEntry, Outlet, Settings
from .rollup import ingredient_lines, menu_item_profile

KINDS = {"ingredients": "Menu ingredients", "matrix": "Allergen matrix"}


def local_now() -> datetime:
    tz = os.environ.get("TZ") or "Europe/London"
    try:
        return datetime.now(ZoneInfo(tz))
    except Exception:
        return datetime.now()


def local_time(utc: datetime) -> datetime:
    """Convert a naive UTC timestamp (as stored) to local time."""
    from datetime import timezone

    now = local_now()
    return utc.replace(tzinfo=timezone.utc).astimezone(now.tzinfo) if now.tzinfo else utc


def outlet_document_data(outlet: Outlet) -> dict:
    from .outlets import grouped_menu

    menu = grouped_menu(outlet)
    allergens = all_allergens()
    items = []
    for category, menu_items in menu:
        for m in menu_items:
            items.append((category, m, menu_item_profile(m, outlet), ingredient_lines(m, outlet)))
    return {"outlet": outlet, "menu": menu, "items": items, "allergens": allergens}


def content_fingerprint(outlet: Outlet, data: dict | None = None) -> str:
    """Short reference that changes whenever what the documents show changes."""
    data = data or outlet_document_data(outlet)
    settings = Settings.get()
    payload = {
        "outlet": [outlet.name, outlet.statement],
        "settings": [settings.company_name, settings.company_statement, settings.brand_colour, settings.logo_filename],
        "items": [
            [category, m.name,
             [[l.stock.name, [[i.text, [a.id for a in i.allergens]] for i in l.stock.ingredients],
               [[e.name, e.kind, e.medium.name if e.medium else None,
                 [i.text for i in e.medium.ingredients] if e.medium else []] for e in l.cooked_in]] for l in lines],
             sorted(p.contains), sorted(p.may_contain)]
            for category, m, p, lines in data["items"]
        ],
    }
    digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return digest[:8].upper()


def render_html(outlet: Outlet, kind: str) -> tuple[str, str]:
    data = outlet_document_data(outlet)
    ref = content_fingerprint(outlet, data)
    settings = Settings.get()
    logo = None
    if settings.logo_filename:
        path = current_app.config["DATA_PATH"] / "uploads" / settings.logo_filename
        if path.exists():
            import base64
            import mimetypes

            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            logo = f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"
    html = render_template(
        f"documents/{kind}.html", settings=settings, logo=logo, ref=ref,
        generated=local_now(), phrases=phrases_by_allergen(), title=KINDS[kind],
        landscape=(kind == "matrix"), **data,
    )
    return html, ref


def render_pdf(outlet: Outlet, kind: str) -> tuple[bytes, str]:
    from weasyprint import HTML

    html, ref = render_html(outlet, kind)
    pdf = HTML(string=html, base_url=current_app.static_folder).write_pdf()
    return pdf, ref


def combined_pdf(outlets: list[Outlet], kinds=("matrix", "ingredients"), record: bool = True) -> bytes:
    """One PDF holding each outlet's documents in turn, so a reprint is a
    single file to open and print. Pages keep their own orientation."""
    from weasyprint import HTML

    rendered = []
    for outlet in outlets:
        for kind in kinds:
            html, ref = render_html(outlet, kind)
            rendered.append(HTML(string=html, base_url=current_app.static_folder).render())
            if record:
                record_print(outlet, kind, ref)
    pages = [page for doc in rendered for page in doc.pages]
    pdf = rendered[0].copy(pages).write_pdf()
    if record:
        db.session.commit()
    return pdf


def needs_print(outlet: Outlet) -> bool:
    """True when what the outlet's documents show differs from what an
    admin last printed (or it has never been printed). Outlets with an
    empty menu have nothing to print."""
    if outlet.archived or not any(not m.archived for m in outlet.menu_items):
        return False
    return content_fingerprint(outlet) != last_printed_ref(outlet)


def outlets_to_print(outlets) -> list[Outlet]:
    return sorted((o for o in outlets if needs_print(o)), key=lambda o: o.name.lower())


def filename(outlet: Outlet, kind: str) -> str:
    safe = "".join(c if c.isalnum() else "-" for c in outlet.name).strip("-").lower() or f"outlet-{outlet.id}"
    return f"{safe}-{kind}.pdf"


def record_print(outlet: Outlet, kind: str, ref: str) -> None:
    from .audit import record_event

    record_event("print", "Outlet", outlet.id, summary=f"{outlet.name}: {KINDS[kind]} ref {ref}",
                 detail={"document": kind, "ref": ref})


def last_printed_ref(outlet: Outlet) -> str | None:
    entry = db.session.scalar(
        db.select(AuditEntry)
        .where(AuditEntry.action == "print", AuditEntry.entity_type == "Outlet", AuditEntry.entity_id == outlet.id)
        .order_by(AuditEntry.id.desc()).limit(1)
    )
    if entry and entry.after:
        return json.loads(entry.after).get("ref")
    return None


def bundle(outlets: list[Outlet]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for outlet in outlets:
            for kind in KINDS:
                pdf, ref = render_pdf(outlet, kind)
                zf.writestr(filename(outlet, kind), pdf)
                record_print(outlet, kind, ref)
    db.session.commit()
    return buf.getvalue()
