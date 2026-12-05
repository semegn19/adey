"""Shared pytest fixtures for unit tests and real PostgreSQL integration tests."""

from collections.abc import AsyncGenerator
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.adapters.storage import LocalEncryptedStorageAdapter, StorageAdapter, get_storage_adapter
from app.core import models as _models  # noqa: F401
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import create_app


@pytest.fixture
def mock_db_session() -> AsyncMock:
    """Lightweight mock AsyncSession for unit tests that do not hit PostgreSQL."""
    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock(return_value=None)
    return session


@pytest.fixture
async def client(mock_db_session: AsyncMock) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client wired with a mocked DB dependency."""
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield mock_db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
async def pg_db_session(tmp_path: Path) -> AsyncGenerator[tuple[AsyncSession, Path], None]:
    """Create a fresh PostgreSQL schema in bruh_enat_test for each integration test."""
    settings = get_settings()
    engine = create_async_engine(settings.TEST_DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        yield session, tmp_path

    await engine.dispose()


@pytest.fixture
async def pg_client(
    pg_db_session: tuple[AsyncSession, Path],
) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client backed by real PostgreSQL and isolated encrypted tmp storage."""
    session, tmp_path = pg_db_session
    app = create_app()
    storage = LocalEncryptedStorageAdapter(base_dir=tmp_path)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    def override_storage() -> StorageAdapter:
        return storage

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_storage_adapter] = override_storage
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
