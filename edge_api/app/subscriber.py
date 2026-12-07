"""Redis event subscriber: the edge side of the DRF -> FastAPI event seam.

Per event:
  1. dedupe via event_log  (idempotent — safe against redelivery)
  2. for job.created: match local subscriptions, insert notifications
  3. push to the affected users' live websockets, if any are connected

This module only ever reads/writes talenthub_edge. The core DB is never
touched — all cross-service data arrives inside the event payload.
"""

import asyncio
import json
import logging

import redis
import redis.asyncio as aioredis
from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .matching import job_matches_subscription
from .models import EventLog, JobSubscription, Notification
from .registry import registry
STATE = {"attached": False}

logger = logging.getLogger("talenthub.subscriber")



async def _first_time_only(session, event: dict) -> bool:
    """Insert into event_log; False if this event_id was already seen."""
    event_id = event.get("event_id")
    if not event_id:
        return True  # legacy event without id — process it once, no dedupe
    if await session.get(EventLog, event_id) is not None:
        return False
    session.add(EventLog(event_id=event_id, type=event.get("type", "?")))
    return True


async def handle_event(event: dict) -> None:
    etype = event.get("type")
    payload = event.get("payload") or {}
    if etype == "job.created":
        await _handle_job_created(event, payload)
    elif etype == "application.state_changed":
        await _handle_state_changed(event, payload)


async def _handle_job_created(event: dict, job: dict) -> None:
    async with SessionLocal() as session:
        if not await _first_time_only(session, event):
            logger.info("duplicate event skipped: %s", event.get("event_id"))
            return

        subs = (await session.execute(select(JobSubscription))).scalars().all()
        matched: list[int] = []
        for sub in subs:
            if job_matches_subscription(job, sub.filters or {}):
                matched.append(sub.user_id)
                session.add(Notification(user_id=sub.user_id, type="job.match", payload=job))
        await session.commit()

    # Presence: push to anyone whose socket is open RIGHT NOW. The
    # notification rows above are the durable half of the delivery.
    for uid in set(matched) & registry.users_present():
        for ws in registry.all(uid):
            try:
                await ws.send_json({"type": "job.match", "job": job})
            except Exception:
                registry.remove(uid, ws)


async def _handle_state_changed(event: dict, payload: dict) -> None:
    user_id = payload.get("applicant_id")
    if user_id is None:
        return
    async with SessionLocal() as session:
        if not await _first_time_only(session, event):
            return
        session.add(Notification(user_id=user_id, type="application.state_changed", payload=payload))
        await session.commit()

    if user_id in registry.users_present():
        for ws in registry.all(user_id):
            try:
                await ws.send_json({"type": "application.state_changed", **payload})
            except Exception:
                registry.remove(user_id, ws)


async def run_subscriber() -> None:
    """Subscribe for the process lifetime; auto-reconnect with backoff."""
    backoff = 1
    while True:
        try:
            r = aioredis.from_url(settings.redis_url)
            pubsub = r.pubsub()
            await pubsub.subscribe("events")
            STATE["attached"] = True
            logger.info("subscriber attached to channel 'events'")
            backoff = 1
            async for message in pubsub.listen():
                if message.get("type") != "message":
                    continue
                await handle_event(json.loads(message["data"]))
        except (redis.exceptions.ConnectionError, OSError) as exc:
            STATE["attached"] = False
            logger.warning("subscriber lost (%s); retry in %ss", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)