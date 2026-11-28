from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class BaseRepository[ModelT]:
    """Transaction-safe base repository.

    Repositories flush changes into the active AsyncSession without committing,
    leaving ACID transaction boundaries to the caller/session_scope.
    """

    def __init__(self, session: AsyncSession, model: type[ModelT]) -> None:
        self.session = session
        self.model = model

    async def get(self, entity_id: UUID) -> ModelT | None:
        return await self.session.get(self.model, entity_id)

    async def add(self, instance: ModelT) -> ModelT:
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def add_all(self, instances: Sequence[ModelT]) -> Sequence[ModelT]:
        self.session.add_all(instances)
        await self.session.flush()
        return instances

    async def delete(self, instance: ModelT) -> None:
        await self.session.delete(instance)
        await self.session.flush()

    async def list_all(self, *, limit: int = 100, offset: int = 0) -> list[ModelT]:
        stmt = select(self.model).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


def wkt_point(lng: float, lat: float) -> str:
    """Build an SRID 4326 WKT POINT string for PostGIS Geography columns."""
    return f"SRID=4326;POINT({lng} {lat})"


def ensure_town_filter(town_id: UUID, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"town_id": town_id, **(extra or {})}
