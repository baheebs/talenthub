"""Async SQLAlchemy setup for talenthub_edge (FastAPI's own database).

This module ONLY ever talks to talenthub_edge. The rule that keeps the
architecture honest: no FastAPI code connects to talenthub_core.
"""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .config import settings

engine = create_async_engine(settings.edge_db_url, pool_size=10, max_overflow=20)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)