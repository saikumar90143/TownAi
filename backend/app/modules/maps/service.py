from uuid import UUID

import structlog
from fastapi import status
from geoalchemy2.functions import ST_X, ST_Y, ST_Covers, ST_Distance
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.modules.maps.provider import MapProvider, build_map_provider
from app.modules.maps.schemas import (
    PlaceSearchResponse,
    PointValidationResponse,
    ReverseGeocodeResponse,
)
from app.modules.towns.models import Town
from app.shared.repository import wkt_point

logger = structlog.get_logger(__name__)


class MapService:
    """Server-side geocoding proxy and PostGIS town-boundary validator."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        provider: MapProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.provider = provider or build_map_provider(self.settings)

    async def _town_center(self, town_id: UUID) -> tuple[float, float] | None:
        row = (
            await self.session.execute(
                select(
                    ST_Y(func.ST_GeomFromWKB(func.ST_AsBinary(Town.center_point))),
                    ST_X(func.ST_GeomFromWKB(func.ST_AsBinary(Town.center_point))),
                ).where(Town.id == town_id, Town.is_active.is_(True))
            )
        ).first()
        if row is None or row[0] is None or row[1] is None:
            return None
        return float(row[0]), float(row[1])

    async def search_places(
        self, *, query: str, town_id: UUID | None = None, limit: int = 5
    ) -> PlaceSearchResponse:
        bias_lat: float | None = None
        bias_lng: float | None = None
        effective_query = query.strip()
        if town_id is not None:
            town = await self.session.get(Town, town_id)
            if town is not None and town.is_active:
                center = await self._town_center(town_id)
                if center is not None:
                    bias_lat, bias_lng = center
                if town.name_en.lower() not in effective_query.lower():
                    effective_query = f"{effective_query}, {town.name_en}"

        try:
            results = await self.provider.search_places(
                effective_query, bias_lat=bias_lat, bias_lng=bias_lng, limit=limit
            )
            return PlaceSearchResponse(
                provider=self.provider.name, fallback_manual=False, results=results
            )
        except Exception as exc:
            logger.warning(
                "map_provider_search_failed",
                provider=self.provider.name,
                error=str(exc),
            )
            return PlaceSearchResponse(
                provider=self.provider.name, fallback_manual=True, results=[]
            )

    async def reverse_geocode(self, *, lat: float, lng: float) -> ReverseGeocodeResponse:
        try:
            res = await self.provider.reverse_geocode(lat, lng)
            if res is not None:
                return res
        except Exception as exc:
            logger.warning(
                "map_provider_reverse_geocode_failed",
                provider=self.provider.name,
                error=str(exc),
            )
        return ReverseGeocodeResponse(
            provider=self.provider.name,
            fallback_manual=True,
            lat=lat,
            lng=lng,
        )

    async def validate_point_in_town(
        self, *, town_id: UUID, lat: float, lng: float
    ) -> PointValidationResponse:
        town = await self.session.get(Town, town_id)
        if town is None or not town.is_active:
            raise AppError(
                code="NOT_FOUND",
                message="Selected town not found or inactive.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        point_geog = func.ST_GeogFromText(wkt_point(lng, lat))
        row = (
            await self.session.execute(
                select(
                    Town.boundary.is_not(None).label("has_boundary"),
                    ST_Covers(Town.boundary, point_geog).label("in_boundary"),
                    ST_Distance(Town.center_point, point_geog).label("distance_m"),
                ).where(Town.id == town_id)
            )
        ).first()

        distance_km = (
            round(float(row.distance_m) / 1000.0, 2)
            if row is not None and row.distance_m is not None
            else None
        )
        max_radius_km = float(
            (town.settings or {}).get(
                "operating_radius_km", self.settings.map_default_town_radius_km
            )
        )

        if row is not None and row.has_boundary:
            valid = bool(row.in_boundary)
            return PointValidationResponse(
                valid=valid,
                distance_km=distance_km,
                max_radius_km=max_radius_km,
                message=(
                    "Location is within the selected town boundary."
                    if valid
                    else f"Selected map pin is outside {town.name_en}'s operating boundary."
                ),
            )

        valid = distance_km is not None and distance_km <= max_radius_km
        return PointValidationResponse(
            valid=valid,
            distance_km=distance_km,
            max_radius_km=max_radius_km,
            message=(
                "Location is within the selected town operating area."
                if valid
                else (
                    f"Selected map pin is {distance_km} km from {town.name_en} "
                    f"(maximum allowed radius: {max_radius_km} km)."
                )
            ),
        )
