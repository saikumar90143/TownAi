from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.core.exceptions import AppError
from app.core.security import rate_limiter
from app.modules.maps.schemas import (
    PlaceSearchResponse,
    PointValidationResponse,
    ReverseGeocodeResponse,
)
from app.modules.maps.service import MapService
from app.shared.schemas import ApiResponse, ResponseMeta

maps_router = APIRouter(prefix="/maps", tags=["Maps & Geocoding"])


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


async def _enforce_map_rate_limit(key: str, settings: Settings) -> None:
    allowed, _retry = await rate_limiter.check(
        key,
        limit=settings.search_rate_limit_max,
        window_seconds=settings.search_rate_limit_window_seconds,
    )
    if not allowed:
        raise AppError(
            code="RATE_LIMITED",
            message="Too many map requests. Please wait a moment and try again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


@maps_router.get("/search", response_model=ApiResponse[PlaceSearchResponse])
async def search_places(
    request: Request,
    q: str = Query(min_length=2, max_length=160),
    town_id: UUID | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=10),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[PlaceSearchResponse]:
    client_ip = request.client.host if request.client else "unknown"
    await _enforce_map_rate_limit(f"maps:search:{client_ip}", settings)
    data = await MapService(session, settings=settings).search_places(
        query=q, town_id=town_id, limit=limit
    )
    return ApiResponse(data=data, meta=_meta(request))


@maps_router.get("/reverse-geocode", response_model=ApiResponse[ReverseGeocodeResponse])
async def reverse_geocode(
    request: Request,
    lat: float = Query(ge=-90.0, le=90.0),
    lng: float = Query(ge=-180.0, le=180.0),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[ReverseGeocodeResponse]:
    client_ip = request.client.host if request.client else "unknown"
    await _enforce_map_rate_limit(f"maps:rev:{client_ip}", settings)
    data = await MapService(session, settings=settings).reverse_geocode(lat=lat, lng=lng)
    return ApiResponse(data=data, meta=_meta(request))


@maps_router.get(
    "/towns/{town_id}/validate-point", response_model=ApiResponse[PointValidationResponse]
)
async def validate_town_point(
    town_id: UUID,
    request: Request,
    lat: float = Query(ge=-90.0, le=90.0),
    lng: float = Query(ge=-180.0, le=180.0),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[PointValidationResponse]:
    data = await MapService(session, settings=settings).validate_point_in_town(
        town_id=town_id, lat=lat, lng=lng
    )
    return ApiResponse(data=data, meta=_meta(request))
