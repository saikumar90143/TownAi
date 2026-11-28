from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base for all domain modules."""


class DatabaseManager:
    """Manages async SQLAlchemy engine, sessions, and transaction boundaries."""

    def __init__(self) -> None:
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    @property
    def engine(self) -> AsyncEngine:
        if self._engine is None:
            raise RuntimeError("Database is not configured. Set DATABASE_URL.")
        return self._engine

    def init(self, settings: Settings) -> None:
        if not settings.database_url:
            return
        self._engine = create_async_engine(
            settings.database_url,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            pool_pre_ping=True,
        )
        self._session_factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None

    @asynccontextmanager
    async def session_scope(self) -> AsyncIterator[AsyncSession]:
        """Transaction-safe async session: commits on clean exit, rolls back on error."""
        if self._session_factory is None:
            raise RuntimeError("Database is not configured. Set DATABASE_URL.")
        async with self._session_factory() as db_session:
            try:
                yield db_session
                await db_session.commit()
            except Exception:
                await db_session.rollback()
                raise

    async def session(self) -> AsyncIterator[AsyncSession]:
        """FastAPI dependency yielding a transaction-scoped AsyncSession."""
        async with self.session_scope() as db_session:
            yield db_session

    async def check_health(self) -> dict[str, str]:
        if self._engine is None:
            return {"status": "unconfigured"}
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                postgis_row = await conn.execute(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
                )
                postgis_version = postgis_row.scalar_one_or_none()
            return {
                "status": "ok",
                "postgis": str(postgis_version) if postgis_version else "missing",
            }
        except Exception as exc:
            return {"status": "error", "detail": exc.__class__.__name__}


db_manager = DatabaseManager()


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI Depends() hook for request-scoped database sessions."""
    async for session in db_manager.session():
        yield session
