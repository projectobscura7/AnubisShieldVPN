from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base


@pytest_asyncio.fixture
async def db_session(tmp_path: pytest.TempPathFactory) -> AsyncIterator[AsyncSession]:
    db_file = tmp_path / 'test_control_plane.db'
    engine = create_async_engine(f'sqlite+aiosqlite:///{db_file}', future=True)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    await engine.dispose()
