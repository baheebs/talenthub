"""Integration test at the event seam.

Drives handle_event() against the REAL talenthub_edge database and asserts:
  1. a job.created event matching a local subscription creates a Notification
  2. re-delivering the same event_id is deduped via event_log (idempotency)
  3. a second, distinct event creates a second notification

Redis delivery itself is deliberately NOT exercised here (it would be flaky);
we proved that by hand with `redis-cli subscribe events`. This test proves
the consumer logic that turns an event into a durable row.

Run from the edge_api root (so `app` is importable):
    cd ~/Documents/talenthub/edge_api
    .venv/bin/python -m pytest tests/test_subscriber_flow.py -q
Requires talenthub_edge reachable (Postgres on 5433).
"""

import pytest
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.models import EventLog, JobSubscription, Notification
from app.subscriber import handle_event

# Isolated so it never collides with the manual demo data (cand1 = user 3).
TEST_USER = 999_999
EVENT_A = "evt-test-a"
EVENT_B = "evt-test-b"


def _job_event(event_id: str, title: str) -> dict:
    return {
        "event_id": event_id,
        "type": "job.created",
        "payload": {
            "id": 1, "title": title, "skills": ["python"], "remote": "remote",
            "salary_max": 130000, "company_name": "Acme Corp",
        },
        "occurred_at": "2026-07-20T00:00:00+00:00",
    }


async def _count_notifications(user_id: int) -> int:
    async with SessionLocal() as session:
        n = await session.execute(
            select(Notification).where(Notification.user_id == user_id)
        )
        return len(n.scalars().all())


@pytest.fixture
async def clean_test_user():
    """Isolate this test from real demo rows and from prior runs."""
    async with SessionLocal() as session:
        await session.execute(delete(Notification).where(Notification.user_id == TEST_USER))
        await session.execute(delete(JobSubscription).where(JobSubscription.user_id == TEST_USER))
        for eid in (EVENT_A, EVENT_B):
            await session.execute(delete(EventLog).where(EventLog.event_id == eid))
        # seed the one subscription this test depends on
        session.add(JobSubscription(user_id=TEST_USER, filters={"skills": ["python"]}))
        await session.commit()
    yield
    # leave it tidy
    async with SessionLocal() as session:
        await session.execute(delete(Notification).where(Notification.user_id == TEST_USER))
        await session.execute(delete(JobSubscription).where(JobSubscription.user_id == TEST_USER))
        await session.commit()


@pytest.mark.asyncio
async def test_matching_event_creates_notification(clean_test_user):
    await handle_event(_job_event(EVENT_A, "Int Engineer A"))
    assert await _count_notifications(TEST_USER) == 1


@pytest.mark.asyncio
async def test_redelivered_event_is_deduped(clean_test_user):
    await handle_event(_job_event(EVENT_A, "Int Engineer A"))
    await handle_event(_job_event(EVENT_A, "Int Engineer A"))  # same event_id
    assert await _count_notifications(TEST_USER) == 1  # still one


@pytest.mark.asyncio
async def test_second_distinct_event_adds_second_notification(clean_test_user):
    await handle_event(_job_event(EVENT_A, "Int Engineer A"))
    await handle_event(_job_event(EVENT_B, "Int Engineer B"))
    assert await _count_notifications(TEST_USER) == 2


@pytest.mark.asyncio
async def test_nonmatching_event_creates_nothing(clean_test_user):
    event = _job_event(EVENT_B, "No Match")
    event["payload"]["skills"] = ["rust"]  # subscription wants python
    await handle_event(event)
    assert await _count_notifications(TEST_USER) == 0