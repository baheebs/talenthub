"""Realtime websocket: the presence layer over the durable notifications table.

  connect  GET /ws/realtime?token=<access>
  on open  socket is registered for the token's user_id; the background
           subscriber (Screen 3) now pushes matching events straight here.
  catch-up the server replays this user's recent notifications so a fresh
           client is not blind to what it missed.
  on close socket is deregistered.

Auth: browser websockets cannot set headers on upgrade, so the token comes
in the query string and is validated against the shared key manually.
"""

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from ..config import settings
from ..db import SessionLocal
from ..models import Notification
from ..registry import registry

router = APIRouter(tags=["realtime"])


def _claims(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_signing_key,
                          algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None


@router.websocket("/ws/realtime")
async def realtime(ws: WebSocket, token: str = Query(default="")):
    claims = _claims(token)
    user_id = int(claims.get("user_id", 0)) if claims else 0

    await ws.accept()
    if not user_id:
        await ws.close(code=4401)  # rejected after accept (safest across Starlette)
        return

    registry.add(user_id, ws)
    try:
        # Catch-up: replay the last 20 notifications so a fresh client is
        # up to date even if it just opened the socket.
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(Notification)
                    .where(Notification.user_id == user_id)
                    .order_by(Notification.created_at.desc())
                    .limit(20)
                )
            ).scalars().all()
            for n in reversed(rows):
                await ws.send_json({
                    "type": "notification",
                    "id": str(n.id),
                    "payload": n.payload,
                    "read": n.read_at is not None,
                })
        await ws.send_json({"type": "hello", "user_id": user_id})

        while True:
            # We don't need to read anything; the loop keeps the socket open
            # while the subscriber pushes to it. A clean disconnect raises
            # WebSocketDisconnect and we fall through to cleanup.
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        registry.remove(user_id, ws)