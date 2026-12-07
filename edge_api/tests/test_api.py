"""API-level tests for the FastAPI edge service.

BFF proxy + auth are tested with a FAKE core client (no live DRF needed), so
they're deterministic and fast. Subscription/notification endpoints run
against the real talenthub_edge DB. Full end-to-end against a real DRF is
covered by the CI integration job.
"""

import jwt
import httpx
import pytest

from app.config import settings


@pytest.fixture
def fake_core(monkeypatch):
    """Replace the live httpx client with a fake that records calls and
    returns canned core responses. Also pins the JWT key for test tokens."""
    from app.proxy import core

    class FakeCore:
        def __init__(self):
            self.calls = []
            self._responder = lambda m, p, b: httpx.Response(200, json=[])

        def set_responder(self, fn):
            self._responder = fn

        async def request(self, method, path, headers=None, json=None):
            self.calls.append(
                {"method": method, "path": path, "headers": headers, "json": json}
            )
            return self._responder(method, path, json)

        # httpx-style verbs — the dashboard router calls .get() directly,
        # the proxy router calls .request(); the fake must cover both.
        async def get(self, path, headers=None):
            return await self.request("GET", path, headers=headers)

        async def post(self, path, headers=None, json=None):
            return await self.request("POST", path, headers=headers, json=json)

        async def patch(self, path, headers=None, json=None):
            return await self.request("PATCH", path, headers=headers, json=json)

    fake = FakeCore()
    core._client = fake
    monkeypatch.setattr(settings, "jwt_signing_key", TEST_JWT_KEY)
    yield fake
    core._client = None


@pytest.fixture
async def client(fake_core):
    from app.main import app
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c

TEST_JWT_KEY = "test-key-" + "0" * 56   # 64 chars: silences the RFC 7518 warning
def token(user_id: int) -> str:
    return jwt.encode({"user_id": user_id, "exp": 9999999999}, TEST_JWT_KEY, algorithm="HS256")


def canned(status: int, data) -> httpx.Response:
    return httpx.Response(status, json=data)


# ---- health ----

async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


# ---- BFF proxy ----

async def test_bff_jobs_anonymous_no_auth_forwarded(client, fake_core):
    fake_core.set_responder(lambda m, p, b: canned(200, [{"id": 1, "title": "Backend"}]))
    r = await client.get("/api/v1/jobs")
    assert r.status_code == 200
    assert r.json() == [{"id": 1, "title": "Backend"}]
    assert fake_core.calls[0]["path"] == "/api/jobs/jobs/"
    assert fake_core.calls[0]["headers"] == {}


async def test_bff_jobs_forwards_token(client, fake_core):
    fake_core.set_responder(lambda m, p, b: canned(200, []))
    tok = token(7)
    r = await client.get("/api/v1/jobs", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert fake_core.calls[0]["headers"] == {"Authorization": f"Bearer {tok}"}


async def test_bff_garbage_token_401_without_calling_core(client, fake_core):
    fake_core.set_responder(lambda m, p, b: canned(200, []))
    r = await client.post("/api/v1/jobs",
                          headers={"Authorization": "Bearer garbage"},
                          json={"title": "X", "description": "Y", "skills": []})
    assert r.status_code == 401
    assert fake_core.calls == []  # BFF refused before touching core


async def test_bff_create_requires_auth(client, fake_core):
    fake_core.set_responder(lambda m, p, b: canned(201, {}))
    r = await client.post("/api/v1/jobs", json={"title": "X", "description": "Y", "skills": []})
    assert r.status_code == 401
    assert fake_core.calls == []


async def test_bff_passes_through_core_status(client, fake_core):
    fake_core.set_responder(lambda m, p, b: canned(403, {"detail": "Only company accounts..."}))
    r = await client.post("/api/v1/jobs",
                          headers={"Authorization": f"Bearer {token(7)}"},
                          json={"title": "X", "description": "Y", "skills": []})
    assert r.status_code == 403  # core's 403, not the BFF's


# ---- dashboard aggregation ----

async def test_dashboard_aggregates_both_services(client, fake_core):
    def responder(method, path, body):
        if path.startswith("/api/jobs/"):
            return canned(200, [{"id": 1, "title": "Backend"}])
        if path.startswith("/api/applications/"):
            return canned(200, [{"id": 1, "state": "applied"}])
        raise AssertionError(f"unexpected core call: {method} {path}")

    fake_core.set_responder(responder)
    r = await client.get("/api/v1/dashboard", headers={"Authorization": f"Bearer {token(42)}"})
    assert r.status_code == 200
    data = r.json()
    assert data["jobs"] == [{"id": 1, "title": "Backend"}]
    assert data["applications"] == [{"id": 1, "state": "applied"}]
    assert data["notifications"] == []  # user 42 has no rows


# ---- edge's own data (real talenthub_edge DB) ----

async def test_subscriptions_require_auth(client):
    assert (await client.get("/api/v1/subscriptions")).status_code == 401


async def test_subscription_roundtrip(client):
    from sqlalchemy import delete

    from app.db import SessionLocal
    from app.models import JobSubscription, Notification

    uid = 88_001
    async with SessionLocal() as s:
        await s.execute(delete(JobSubscription).where(JobSubscription.user_id == uid))
        await s.execute(delete(Notification).where(Notification.user_id == uid))
        await s.commit()

    auth = {"Authorization": f"Bearer {token(uid)}"}
    r = await client.post("/api/v1/subscriptions", headers=auth,
                          json={"filters": {"skills": ["python"]}})
    assert r.status_code == 201 and r.json()["filters"] == {"skills": ["python"]}

    r = await client.get("/api/v1/subscriptions", headers=auth)
    assert r.status_code == 200
    assert any(x["filters"] == {"skills": ["python"]} for x in r.json())

    r = await client.get("/api/v1/notifications", headers=auth)
    assert r.status_code == 200 and r.json() == []

async def test_bff_forgot_password_anonymous(client, fake_core):
    fake_core.set_responder(lambda m, p, b: canned(200, {"detail": "If that email exists..."}))
    r = await client.post("/api/v1/auth/forgot-password", json={"email": "x@y.com"})
    assert r.status_code == 200
    assert fake_core.calls[0]["path"] == "/api/accounts/forgot-password/"


async def test_bff_change_password_requires_auth(client, fake_core):
    r = await client.post("/api/v1/auth/change-password", json={})
    assert r.status_code == 401
    assert fake_core.calls == []  # refused before touching core