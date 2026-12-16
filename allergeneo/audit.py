"""Audit log: every change to an audited model is recorded in the same
transaction as the change itself (SPEC.md "Audit log")."""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from flask import has_request_context
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session, attributes

from .models import AuditEntry, Audited, utcnow


def _value(v: Any) -> Any:
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def _ids(items) -> list[int]:
    return sorted(i.id for i in items if i is not None and i.id is not None)


def _label(obj) -> str | None:
    for attr in ("name", "phrase", "text", "company_name", "email"):
        value = getattr(obj, attr, None)
        if isinstance(value, str):
            return value[:255]
    return None


def snapshot(obj) -> dict[str, Any]:
    mapper = inspect(obj).mapper
    skip = getattr(obj, "__audit_exclude__", ())
    data = {c.key: _value(getattr(obj, c.key)) for c in mapper.column_attrs if c.key not in skip}
    for rel in getattr(obj, "__audit_relations__", ()):
        data[rel] = _ids(getattr(obj, rel))
    return data


def changes(obj) -> tuple[dict[str, Any], dict[str, Any]]:
    mapper = inspect(obj).mapper
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    skip = getattr(obj, "__audit_exclude__", ())
    for col in mapper.column_attrs:
        if col.key == "updated_at":
            continue
        if col.key in skip:
            if attributes.get_history(obj, col.key).has_changes():
                after[col.key.removesuffix("_hash")] = "(changed)"
            continue
        hist = attributes.get_history(obj, col.key)
        if hist.has_changes():
            before[col.key] = _value(hist.deleted[0]) if hist.deleted else None
            after[col.key] = _value(hist.added[0]) if hist.added else None
    for rel in getattr(obj, "__audit_relations__", ()):
        hist = attributes.get_history(obj, rel)
        if hist.has_changes():
            before[rel] = _ids(list(hist.unchanged) + list(hist.deleted))
            after[rel] = _ids(list(hist.unchanged) + list(hist.added))
    return before, after


def _current_user() -> tuple[int | None, str | None]:
    if not has_request_context():
        return None, None
    from flask_login import current_user

    if current_user and current_user.is_authenticated:
        return current_user.id, current_user.email
    return None, None


def _row(action: str, obj, before=None, after=None, summary=None) -> dict[str, Any]:
    user_id, email = _current_user()
    obj_id = obj.id if inspect(obj).persistent or inspect(obj).pending else None
    return {
        "timestamp": utcnow(),
        "user_id": user_id,
        "user_email": email,
        "action": action,
        "entity_type": type(obj).__name__,
        "entity_id": obj_id,
        "summary": summary or _label(obj),
        "before": json.dumps(before) if before is not None else None,
        "after": json.dumps(after) if after is not None else None,
    }


def record_event(action: str, entity_type: str, entity_id: int | None = None,
                 summary: str | None = None, detail: dict | None = None) -> None:
    """Record a non-data event such as a login or a PDF generation."""
    from .extensions import db

    user_id, email = _current_user()
    db.session.add(AuditEntry(
        user_id=user_id, user_email=email, action=action, entity_type=entity_type,
        entity_id=entity_id, summary=summary,
        after=json.dumps(detail) if detail is not None else None,
    ))


_pending_key = "_audit_pending"
_acc_key = "_audit_accumulated"


def _before_flush(session: Session, flush_context, instances) -> None:
    # Capture deletes and updates before the flush clears attribute history.
    pending = session.info.setdefault(_pending_key, [])
    for obj in session.deleted:
        if isinstance(obj, Audited):
            pending.append(("delete", obj, snapshot(obj), None))
    for obj in session.dirty:
        if isinstance(obj, Audited) and session.is_modified(obj, include_collections=True):
            before, after = changes(obj)
            if before or after:
                pending.append(("update", obj, before, after))
    for obj in session.new:
        if isinstance(obj, Audited):
            pending.append(("create", obj, None, None))


def _after_flush(session: Session, flush_context) -> None:
    """Fold this flush's changes into one entry per object per transaction.

    Autoflush can split one logical edit across several flushes; merging
    keeps the log to one readable entry per record per save.
    """
    pending = session.info.pop(_pending_key, [])
    acc: dict = session.info.setdefault(_acc_key, {})
    for action, obj, before, after in pending:
        key = (type(obj).__name__, obj.id)
        prev = acc.get(key)
        if prev is None:
            acc[key] = {"action": action, "obj": obj, "before": before, "after": after,
                        "summary": _label(obj)}
        elif action == "delete":
            prev.update(action="delete", before=before, after=None)
        elif prev["action"] == "update" and action == "update":
            prev["before"] = {**before, **prev["before"]}
            prev["after"] = {**prev["after"], **after}


def _before_commit(session: Session) -> None:
    session.flush()  # commit runs this hook before its own flush
    acc = session.info.pop(_acc_key, {})
    rows = []
    for entry in acc.values():
        obj, action, before, after = entry["obj"], entry["action"], entry["before"], entry["after"]
        if action == "create":
            after = snapshot(obj)
        elif action == "update":
            # Drop fields that ended where they started.
            for k in [k for k in after if before.get(k) == after.get(k)]:
                before.pop(k, None)
                after.pop(k, None)
            if not after:
                continue
            if after.get("archived") is True:
                action = "archive"
            elif after.get("archived") is False and before.get("archived") is True:
                action = "restore"
        row = _row(action, obj, before, after, entry["summary"])
        if action == "delete":
            row["entity_id"] = (before or {}).get("id")
        rows.append(row)
    if rows:
        session.connection().execute(AuditEntry.__table__.insert(), rows)


def _after_rollback(session: Session) -> None:
    session.info.pop(_pending_key, None)
    session.info.pop(_acc_key, None)


def _noop_set(target, value, oldvalue, initiator):
    return value


def _enable_active_history() -> None:
    """Make audited columns load their old value when set on an expired
    object, so the log can show "before" values after a commit."""
    from sqlalchemy.orm import Mapper

    @event.listens_for(Mapper, "mapper_configured")
    def _configured(mapper, cls):
        if issubclass(cls, Audited):
            for col in mapper.column_attrs:
                attr = getattr(cls, col.key)
                if not event.contains(attr, "set", _noop_set):
                    event.listen(attr, "set", _noop_set, active_history=True, retval=True)


_enable_active_history()


def register(session_factory) -> None:
    if not event.contains(session_factory, "before_flush", _before_flush):
        event.listen(session_factory, "before_flush", _before_flush)
        event.listen(session_factory, "after_flush", _after_flush)
        event.listen(session_factory, "before_commit", _before_commit)
        event.listen(session_factory, "after_soft_rollback", lambda s, t: _after_rollback(s))
