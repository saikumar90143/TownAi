from uuid import UUID

from geoalchemy2.functions import ST_Distance, ST_DWithin
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.listings.models import Business, BusinessStatus
from app.shared.repository import BaseRepository, wkt_point


class BusinessRepository(BaseRepository[Business]):
    """Town-scoped repository for Business persistence and PostGIS proximity queries."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Business)

    async def get_by_slug(self, town_id: UUID, slug: str) -> Business | None:
        result = await self.session.execute(
            select(Business).where(
                Business.town_id == town_id,
                Business.slug == slug,
                Business.deleted_at.is_(None),
            )
        )
        return result.scalar_one_or_none()

    async def list_published_for_town(
        self, town_id: UUID, *, limit: int = 20, offset: int = 0
    ) -> list[Business]:
        result = await self.session.execute(
            select(Business)
            .where(
                Business.town_id == town_id,
                Business.status == BusinessStatus.PUBLISHED,
                Business.deleted_at.is_(None),
            )
            .order_by(Business.is_verified.desc(), Business.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def find_within_radius(
        self,
        town_id: UUID,
        *,
        lng: float,
        lat: float,
        radius_meters: float,
        limit: int = 20,
    ) -> list[tuple[Business, float]]:
        """Return published businesses in `town_id` within `radius_meters`, ordered by distance."""
        origin = func.ST_GeogFromText(wkt_point(lng, lat))
        distance_col = ST_Distance(Business.location, origin).label("distance_meters")
        stmt = (
            select(Business, distance_col)
            .where(
                Business.town_id == town_id,
                Business.status == BusinessStatus.PUBLISHED,
                Business.deleted_at.is_(None),
                ST_DWithin(Business.location, origin, radius_meters),
            )
            .order_by(distance_col.asc())
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [(row[0], float(row[1])) for row in rows]
