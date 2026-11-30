"""API tests for sliding-window rate limiting on auth and analysis endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from tests.api.helpers import register_and_get_headers


def test_auth_rate_limit_enforced_per_ip(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify /auth/login enforces per-IP limits with Retry-After and X-RateLimit-Remaining headers."""
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MINUTE", "2")
    ip_a = {"X-Forwarded-For": "203.0.113.10"}
    ip_b = {"X-Forwarded-For": "203.0.113.20"}

    r1 = client.post(
        "/auth/login", data={"username": "demo", "password": "demo1234"}, headers=ip_a
    )
    assert r1.status_code == 200
    assert r1.headers["X-RateLimit-Limit"] == "2"
    assert r1.headers["X-RateLimit-Remaining"] == "1"

    r2 = client.post(
        "/auth/login", data={"username": "demo", "password": "demo1234"}, headers=ip_a
    )
    assert r2.status_code == 200
    assert r2.headers["X-RateLimit-Remaining"] == "0"

    r3 = client.post(
        "/auth/login", data={"username": "demo", "password": "demo1234"}, headers=ip_a
    )
    assert r3.status_code == 429
    assert int(r3.headers["Retry-After"]) >= 1
    assert r3.headers["X-RateLimit-Remaining"] == "0"

    # A different client IP should still have its own fresh quota.
    r_other = client.post(
        "/auth/login", data={"username": "demo", "password": "demo1234"}, headers=ip_b
    )
    assert r_other.status_code == 200
    assert r_other.headers["X-RateLimit-Remaining"] == "1"


def test_analysis_rate_limit_enforced_per_user(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify /analyses/* mutation endpoints enforce per-user limits without affecting other users."""
    monkeypatch.setenv("RATE_LIMIT_ANALYSIS_PER_MINUTE", "2")
    alice_headers = register_and_get_headers(client, "alice")
    bob_headers = register_and_get_headers(client, "bobby")

    s1 = client.post("/analyses/sample", headers=alice_headers, json={"auto_run": False})
    assert s1.status_code == 201
    assert s1.headers["X-RateLimit-Limit"] == "2"
    assert s1.headers["X-RateLimit-Remaining"] == "1"
    run_id = s1.json()["id"]

    r2 = client.post(f"/analyses/{run_id}/run", headers=alice_headers)
    assert r2.status_code == 200
    assert r2.headers["X-RateLimit-Remaining"] == "0"

    r3 = client.post(f"/analyses/{run_id}/run", headers=alice_headers)
    assert r3.status_code == 429
    assert int(r3.headers["Retry-After"]) >= 1
    assert r3.headers["X-RateLimit-Remaining"] == "0"

    # Bob has an independent per-user quota and is not blocked by Alice.
    bob_res = client.post(
        "/analyses/sample", headers=bob_headers, json={"auto_run": False}
    )
    assert bob_res.status_code == 201
    assert bob_res.headers["X-RateLimit-Remaining"] == "1"
