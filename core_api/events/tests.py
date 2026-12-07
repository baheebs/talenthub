import json
from unittest import mock

import pytest

import events.publisher as publisher


def test_publish_event_shape(monkeypatch):
    sent = []
    fake = mock.Mock()
    fake.publish.side_effect = lambda ch, msg: sent.append((ch, msg))
    monkeypatch.setattr(publisher, "_get_client", lambda: fake)

    event_id = publisher.publish_event("job.created", {"id": 1, "title": "X"})

    channel, raw = sent[0]
    data = json.loads(raw)
    assert channel == "events"
    assert data["type"] == "job.created"
    assert data["payload"] == {"id": 1, "title": "X"}
    assert data["event_id"] == event_id
    assert "occurred_at" in data