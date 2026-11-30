import json
from datetime import datetime
from enum import StrEnum

from database.base import Base
from sqlalchemy import ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column


class AuditAction(StrEnum):
    """Append-only audit event action types."""

    auth_register = "auth.register"
    auth_login_success = "auth.login_success"
    auth_login_failed = "auth.login_failed"
    analysis_upload = "analysis.upload"
    analysis_run = "analysis.run"
    analysis_network_build = "analysis.network_build"
    analysis_manifest_export = "analysis.manifest_export"
    analysis_delete = "analysis.delete"


class AuditEvent(Base):
    """Append-only security and data-lifecycle audit log entry.

    `resource_id` is intentionally not a cascading foreign key so audit history
    (including `analysis.delete`) is preserved after an analysis run is erased.
    """

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    # Nullable for failed logins against unknown usernames.
    # SET NULL preserves history if a user is removed.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Truncated SHA-256 digest of client IP so raw IP addresses are not stored in plaintext.
    client_ip_hash: Mapped[str | None] = mapped_column(String(16), nullable=True)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    @property
    def details(self) -> dict:
        if not self.details_json:
            return {}
        return json.loads(self.details_json)
