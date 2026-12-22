"""Control Plane database configuration.

Uses a dedicated Base with only Control Plane tables.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    """Control Plane specific Base - only includes CP tables."""
    pass


# Import CP models to register them with this Base
from app import db_models  # noqa: F401
from shared.models import (
    IPPool, IPLease,
    DNSServer, UserDNSPreference,
    WireGuardKey, KeyRotationSchedule,
    DeviceAttestation, DeviceFingerprint,
    Coupon, Referral, Affiliate, UsageMeter,
    AlertRule, SyntheticProbe, Runbook,
    Configuration,
)  # noqa: F401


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