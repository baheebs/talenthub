"""Fire-and-forget event publisher.

DRF publishes domain events to Redis after the DB commit. The edge
service (FastAPI) subscribes to the same channel and fans out to
websockets. Payloads are SELF-CONTAINED: the consumer never needs to
re-query the core database.
"""

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import redis
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CHANNEL = "events"

_client: redis.Redis | None = None


def _get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.from_url(REDIS_URL)
    return _client


def publish_event(event_type: str, payload: dict) -> str:
    """Serialize + publish one event. Returns the event_id (for idempotency)."""
    event = {
        "event_id": str(uuid.uuid4()),
        "type": event_type,
        "payload": payload,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
    }
    _get_client().publish(CHANNEL, json.dumps(event))
    return event["event_id"]