from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.towns.models import Area, Town
from app.shared.repository import BaseRepository


class TownRepository(BaseRepository[Town]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Town)

    async def get_by_slug(self, slug: str) -> Town | None:
        result = await self.session.execute(select(Town).where(Town.slug == slug))
        return result.scalar_one_or_none()

    async def list_active(self) -> list[Town]:
        result = await self.session.execute(
            select(Town).where(Town.is_active.is_(True)).order_by(Town.name_en)
        )
        return list(result.scalars().all())


class AreaRepository(BaseRepository[Area]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Area)

    async def get_by_slug(self, town_id: UUID, slug: str) -> Area | None:
        result = await self.session.execute(
            select(Area).where(Area.town_id == town_id, Area.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_for_town(self, town_id: UUID) -> list[Area]:
        result = await self.session.execute(
            select(Area)
            .where(Area.town_id == town_id, Area.is_active.is_(True), Area.deleted_at.is_(None))
            .order_by(Area.name_en)
        )
        return list(result.scalars().all())
