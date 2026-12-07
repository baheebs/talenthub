"""The edge service's own data: alert subscriptions + notifications."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..auth import optional_user
from ..db import SessionLocal
from ..models import JobSubscription, Notification

router = APIRouter(prefix="/api/v1", tags=["subscriptions & notifications"])


class SubscriptionIn(BaseModel):
    filters: dict = Field(default_factory=dict)


def _user_id(claims: dict | None) -> int:
    if claims is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    return int(claims.get("user_id", 0))


@router.post("/subscriptions", status_code=status.HTTP_201_CREATED)
async def create_subscription(
    body: SubscriptionIn,
    claims: dict | None = Depends(optional_user),
):
    uid = _user_id(claims)
    async with SessionLocal() as session:
        sub = JobSubscription(user_id=uid, filters=body.filters)
        session.add(sub)
        await session.commit()
        await session.refresh(sub)
        return {"id": sub.id, "user_id": sub.user_id, "filters": sub.filters}


@router.get("/subscriptions")
async def list_subscriptions(claims: dict | None = Depends(optional_user)):
    uid = _user_id(claims)
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(JobSubscription).where(JobSubscription.user_id == uid)
            )
        ).scalars().all()
        return [
            {"id": s.id, "filters": s.filters,
             "created_at": s.created_at.isoformat() if s.created_at else None}
            for s in rows
        ]


@router.get("/notifications")
async def list_notifications(claims: dict | None = Depends(optional_user)):
    uid = _user_id(claims)
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Notification)
                .where(Notification.user_id == uid)
                .order_by(Notification.created_at.desc())
                .limit(50)
            )
        ).scalars().all()
        return [
            {"id": str(n.id), "type": n.type, "payload": n.payload,
             "created_at": n.created_at.isoformat() if n.created_at else None,
             "read": n.read_at is not None}
            for n in rows
        ]