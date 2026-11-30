"""API tests for the append-only audit trail and analysis run deletion."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

import database.seed as seed_module
from models.audit import AuditEvent
from tests.api.helpers import VALID_EXPR_CSV, register_and_get_headers


def test_auth_events_recorded_in_audit_log(client: TestClient) -> None:
    """Verify auth.register, auth.login_success, and auth.login_failed are appended with hashed IP."""
    ip_headers = {"X-Forwarded-For": "198.51.100.42"}

    reg_res = client.post(
        "/auth/register",
        json={"username": "auditor", "password": "password123"},
        headers=ip_headers,
    )
    assert reg_res.status_code == 201

    ok_login = client.post(
        "/auth/login",
        data={"username": "auditor", "password": "password123"},
        headers=ip_headers,
    )
    assert ok_login.status_code == 200

    bad_login = client.post(
        "/auth/login",
        data={"username": "auditor", "password": "wrongpassword"},
        headers=ip_headers,
    )
    assert bad_login.status_code == 401

    unknown_login = client.post(
        "/auth/login",
        data={"username": "nobody", "password": "wrongpassword"},
        headers=ip_headers,
    )
    assert unknown_login.status_code == 401

    with seed_module.SessionLocal() as db:
        events = list(
            db.execute(select(AuditEvent).order_by(AuditEvent.id.asc())).scalars().all()
        )

    actions = [e.action for e in events]
    assert actions == [
        "auth.register",
        "auth.login_success",
        "auth.login_failed",
        "auth.login_failed",
    ]
    # Client IP must be hashed (16-char hex), never stored in plaintext.
    for ev in events:
        assert ev.client_ip_hash is not None
        assert len(ev.client_ip_hash) == 16
        assert "198.51.100.42" not in ev.client_ip_hash
    assert events[2].details["username_known"] is True
    assert events[3].user_id is None
    assert events[3].details["username_known"] is False


def test_analysis_audit_trail_isolation_and_delete(client: TestClient) -> None:
    """Verify analysis lifecycle events, GET /analyses/{id}/audit, user isolation, and DELETE /analyses/{id}."""
    alice_headers = register_and_get_headers(client, "alice")
    bob_headers = register_and_get_headers(client, "bobby")

    ann_with_extra = (
        "sample,group,patient_name\n"
        "C1,control,Jane Doe\n"
        "C2,control,John Roe\n"
        "C3,control,Pat Kim\n"
        "C4,control,Sam Lee\n"
        "T1,treated,Alex Wu\n"
        "T2,treated,Chris Po\n"
        "T3,treated,Dana Lin\n"
        "T4,treated,Evan Cho\n"
    )

    upload_res = client.post(
        "/analyses/upload",
        headers=alice_headers,
        data={"name": "Audit Study", "auto_run": "true"},
        files={
            "expression_file": ("expression.csv", VALID_EXPR_CSV, "text/csv"),
            "annotations_file": ("annotations.csv", ann_with_extra, "text/csv"),
        },
    )
    assert upload_res.status_code == 201
    run_id = upload_res.json()["id"]

    # Build network & export manifest to generate additional audit events.
    net_res = client.post(
        f"/analyses/{run_id}/network",
        headers=alice_headers,
        data={"use_sample": "true"},
    )
    assert net_res.status_code == 200

    manifest_res = client.get(f"/analyses/{run_id}/manifest", headers=alice_headers)
    assert manifest_res.status_code == 200

    # Cross-user isolation: Bob cannot read Alice's audit trail or delete Alice's run.
    assert (
        client.get(f"/analyses/{run_id}/audit", headers=bob_headers).status_code == 404
    )
    assert client.delete(f"/analyses/{run_id}", headers=bob_headers).status_code == 404

    audit_res = client.get(f"/analyses/{run_id}/audit", headers=alice_headers)
    assert audit_res.status_code == 200
    events = audit_res.json()
    actions = [e["action"] for e in events]
    assert actions == [
        "analysis.manifest_export",
        "analysis.network_build",
        "analysis.run",
        "analysis.upload",
    ]
    upload_event = next(e for e in events if e["action"] == "analysis.upload")
    assert upload_event["details"]["dropped_pii_columns"] == 1
    assert len(upload_event["details"]["expression_sha256"]) == 64

    # Delete run (right-to-erasure) and verify run is gone while append-only audit log remains.
    del_res = client.delete(f"/analyses/{run_id}", headers=alice_headers)
    assert del_res.status_code == 204
    assert client.get(f"/analyses/{run_id}", headers=alice_headers).status_code == 404

    with seed_module.SessionLocal() as db:
        persisted_actions = [
            e.action
            for e in db.execute(
                select(AuditEvent)
                .where(AuditEvent.resource_id == run_id)
                .order_by(AuditEvent.id.asc())
            )
            .scalars()
            .all()
        ]
    assert persisted_actions == [
        "analysis.upload",
        "analysis.run",
        "analysis.network_build",
        "analysis.manifest_export",
        "analysis.delete",
    ]
