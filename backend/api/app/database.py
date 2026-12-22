"""API database configuration.

Uses shared database module with API-specific settings.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from shared.database import Base as SharedBase
from app.config import settings


# Re-export shared Base
Base = SharedBase


# Create engine and session factory
engine = create_async_engine(
    settings.database_url,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_timeout=settings.database_pool_timeout,
    pool_recycle=settings.database_pool_recycle,
    echo=settings.database_echo,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def _on_pool_checkout(dbapi_conn, conn_record, conn_proxy) -> None:  # noqa: ARG001
    from app.monitoring import update_db_pool_active
    try:
        update_db_pool_active(engine.sync_engine.pool.checkedout())
    except Exception:
        pass


def _on_pool_checkin(dbapi_conn, conn_record) -> None:  # noqa: ARG001
    from app.monitoring import update_db_pool_active
    try:
        update_db_pool_active(engine.sync_engine.pool.checkedout())
    except Exception:
        pass


event.listen(engine.sync_engine, "checkout", _on_pool_checkout)
event.listen(engine.sync_engine, "checkin", _on_pool_checkin)


@asynccontextmanager
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Get a database session."""
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Close database connections."""
    await engine.dispose()