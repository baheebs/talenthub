"""Schema bootstrap for tests that use the real talenthub_edge database.

create_all is idempotent: a no-op when the tables already exist (your Mac),
the thing that makes tests work on a FRESH database (CI, clean clone).
The app's lifespan does the same call at startup; this does it for tests.
"""

import pytest


def _create_tables() -> None:
    import asyncio

    from app.db import engine
    from app.models import Base

    async def run() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()   # close the pool so later event loops start clean

    asyncio.run(run())


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    _create_tables()