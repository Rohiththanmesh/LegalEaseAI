from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

settings = get_settings()
async_db_url = settings.effective_async_database_url
sync_db_url = settings.effective_sync_database_url


def _configure_sqlite_pragma(dbapi_conn, _connection_record) -> None:
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA busy_timeout=30000;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.close()


if settings.is_sqlite:
    async_engine = create_async_engine(
        async_db_url,
        echo=False,
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    sync_engine = create_engine(
        sync_db_url,
        echo=False,
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    event.listen(sync_engine, "connect", _configure_sqlite_pragma)
    event.listen(async_engine.sync_engine, "connect", _configure_sqlite_pragma)
elif settings.is_vercel:
    # Serverless functions should avoid holding large persistent pools across invocations
    async_engine = create_async_engine(
        async_db_url,
        echo=False,
        poolclass=NullPool,
        pool_pre_ping=True,
    )
    sync_engine = create_engine(
        sync_db_url,
        echo=False,
        poolclass=NullPool,
        pool_pre_ping=True,
    )
else:
    async_engine = create_async_engine(
        async_db_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )
    sync_engine = create_engine(
        sync_db_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

SyncSessionLocal = sessionmaker(
    bind=sync_engine,
    class_=Session,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
