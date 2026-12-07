import asyncio

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import engine
from .models import Base
from .proxy import core
from .routers.dashboard import router as dashboard_router
from .routers.jobs import router as jobs_router
from .routers.realtime import router as realtime_router
from .routers.subscriptions import router as subs_router
from .subscriber import run_subscriber
from .routers.accounts import router as accounts_router
from .subscriber import STATE


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await core.get_client()
    subscriber_task = asyncio.create_task(run_subscriber())
    try:
        yield
    finally:
        subscriber_task.cancel()
        await core.close()
        await engine.dispose()


app = FastAPI(title="TalentHub Edge API", lifespan=lifespan)
app.include_router(jobs_router)
app.include_router(subs_router)
app.include_router(realtime_router)
app.include_router(dashboard_router)
app.include_router(accounts_router)




@app.get("/health")
def health() -> dict:
    return {"ok": True, "subscriber_attached": STATE["attached"]}