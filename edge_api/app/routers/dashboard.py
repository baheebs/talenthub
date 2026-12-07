"""The BFF's reason to exist: aggregate data from TWO sources in one call.

GET /api/v1/dashboard combines DRF data (jobs, applications) with the edge's
own data (notifications), fetched in parallel. The client makes ONE request
instead of three, and the services stay decoupled.
"""

import asyncio

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select

from ..auth import optional_user
from ..db import SessionLocal
from ..models import Notification
from ..proxy import core

router = APIRouter(prefix="/api/v1", tags=["aggregation"])


@router.get("/dashboard")
async def dashboard(
    claims: dict | None = Depends(optional_user),
    authorization: str | None = Header(default=None),
):
    client = await core.get_client()
    headers = {"Authorization": authorization} if authorization else {}

    async def fetch_jobs():
        r = await client.get("/api/jobs/jobs/", headers=headers)
        return r.json() if r.status_code == 200 else []

    async def fetch_applications():
        if claims is None:
            return []
        r = await client.get("/api/applications/applications/", headers=headers)
        return r.json() if r.status_code == 200 else []

    # Parallel: the two DRF calls overlap; the local DB read is near-instant.
    jobs, applications = await asyncio.gather(fetch_jobs(), fetch_applications())

    notifications = []
    if claims:
        user_id = int(claims.get("user_id", 0))
        async with SessionLocal() as session:
            rows = (
                await session.execute(
                    select(Notification)
                    .where(Notification.user_id == user_id)
                    .order_by(Notification.created_at.desc())
                    .limit(10)
                )
            ).scalars().all()
            notifications = [
                {"type": n.type, "payload": n.payload, "read": n.read_at is not None}
                for n in rows
            ]

    return {"jobs": jobs, "applications": applications, "notifications": notifications}