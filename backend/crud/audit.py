import hashlib
import json
from typing import Any

from fastapi import Request
from models.audit import AuditAction, AuditEvent
from sqlalchemy import select
from sqlalchemy.orm import Session


def hash_client_ip(request: Request | None) -> str | None:
    """Return a short SHA-256 hex digest of the client IP (never storing raw IP addresses)."""
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    raw_ip = (
        forwarded.split(",")[0].strip()
        if forwarded and forwarded.split(",")[0].strip()
        else (request.client.host if request.client else "")
    )
    if not raw_ip:
        return None
    return hashlib.sha256(raw_ip.encode("utf-8")).hexdigest()[:16]


def record_audit_event(
    db: Session,
    *,
    action: AuditAction,
    user_id: int | None = None,
    resource_id: int | None = None,
    request: Request | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an immutable audit event to `audit_events`."""
    event = AuditEvent(
        user_id=user_id,
        action=action.value,
        resource_id=resource_id,
        client_ip_hash=hash_client_ip(request),
        details_json=json.dumps(details) if details else None,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def list_audit_events_for_analysis(
    db: Session, *, user_id: int, analysis_id: int
) -> list[AuditEvent]:
    """Return append-only audit events for a user's analysis run, newest first."""
    stmt = (
        select(AuditEvent)
        .where(
            AuditEvent.user_id == user_id,
            AuditEvent.resource_id == analysis_id,
        )
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    )
    return list(db.execute(stmt).scalars().all())
