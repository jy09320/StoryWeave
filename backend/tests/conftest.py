"""Shared test fixtures for story-weave backend tests."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

# Ensure backend app is importable
_backend_root = Path(__file__).resolve().parent.parent
if str(_backend_root) not in sys.path:
    sys.path.insert(0, str(_backend_root))


def _test_url() -> str | None:
    raw = os.environ.get("OUKI_TEST_DATABASE_URL", "")
    try:
        url = make_url(raw)
    except (ArgumentError, ValueError):
        return None
    if (
        url.drivername in {"postgresql", "postgresql+asyncpg"}
        and not url.query
        and (url.database or "").endswith("_ouki_test")
    ):
        return raw
    return None


# Configure before importing app. Unit tests without PostgreSQL must never
# fall through to a developer's DATABASE_URL or .env.
_database_url = _test_url()
os.environ["DATABASE_URL"] = _database_url or "postgresql://localhost:1/disabled"


@pytest_asyncio.fixture
async def isolated_engine(monkeypatch):
    """Give async application sessions and synchronous Alembic the same empty schema."""
    if not _database_url:
        pytest.fail("Set OUKI_TEST_DATABASE_URL to a PostgreSQL database ending in _ouki_test")

    from app.core.config import settings
    from app.core.database import engine

    if settings.DATABASE_URL != _database_url or engine.url != make_url(_database_url).set(
        drivername="postgresql+asyncpg"
    ):
        pytest.fail("Application database does not match OUKI_TEST_DATABASE_URL")

    schema = f"ouki_{uuid4().hex}"
    # psycopg2 reads PGOPTIONS on each new Alembic connection.
    monkeypatch.setenv("PGOPTIONS", f"-c search_path={schema}")

    def set_search_path(dialect, conn_rec, cargs, cparams):
        cparams["server_settings"] = {"search_path": schema}
        cparams["timeout"] = 5

    await engine.dispose()
    event.listen(engine.sync_engine, "do_connect", set_search_path)
    try:
        async with engine.begin() as conn:
            if await conn.scalar(text("SELECT current_database()")) != engine.url.database:
                pytest.fail("Unexpected PostgreSQL database")
            await conn.execute(text(f"CREATE SCHEMA {schema}"))
        try:
            yield engine
        finally:
            async with engine.begin() as conn:
                await conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    finally:
        event.remove(engine.sync_engine, "do_connect", set_search_path)
        await engine.dispose()


@pytest_asyncio.fixture
async def db(isolated_engine):
    from app.core.database import async_session
    from app.core.init_db import init_db

    await init_db(isolated_engine)
    async with async_session() as session:
        yield session


@pytest_asyncio.fixture
async def accounts(db):
    from app.models import User

    users = tuple(User(email=f"{name}@example.org", hashed_password="unused") for name in ("a", "b"))
    db.add_all(users)
    await db.commit()
    return users


@pytest.fixture
def haiden():
    return json.loads((_backend_root / "tests/fixtures/haiden.json").read_text(encoding="utf-8"))


@pytest.fixture
def fake_model():
    return AsyncMock(return_value="海风吹过空荡的塔门，妹妹把信收进了口袋。")
