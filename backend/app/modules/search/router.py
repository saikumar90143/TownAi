import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_get_json, cache_set_json, make_cache_key
from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.core.exceptions import AppError
from app.core.security import rate_limiter
from app.modules.search.ai_provider import IntentAIProvider, build_intent_provider
from app.modules.search.ai_schemas import AISearchRequest, AISearchResponseData
from app.modules.search.ai_service import AISearchService
from app.modules.search.schemas import (
    CategoryTreeNode,
    SearchQueryParams,
    SearchResponseData,
    SearchSuggestionItem,
)
from app.modules.search.service import DiscoveryService
from app.shared.schemas import ApiResponse, ResponseMeta

search_router = APIRouter(prefix="/towns/{town_slug}", tags=["Discovery & Search"])


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


def _parse_attributes(raw_attr: str | None) -> dict[str, Any]:
    if not raw_attr or not raw_attr.strip():
        return {}
    try:
        parsed = json.loads(raw_attr)
    except json.JSONDecodeError as exc:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Invalid JSON in 'attributes' query parameter.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc
    if not isinstance(parsed, dict):
        raise AppError(
            code="VALIDATION_ERROR",
            message="'attributes' must be a JSON object.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return parsed


@search_router.get("/categories/tree", response_model=ApiResponse[list[CategoryTreeNode]])
async def get_town_category_tree(
    town_slug: str,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CategoryTreeNode]]:
    response.headers["Cache-Control"] = (
        "public, max-age=60, s-maxage=120, stale-while-revalidate=300"
    )
    cache_key = make_cache_key("search:cat_tree", town_slug)
    cached = await cache_get_json(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return ApiResponse(
            data=[CategoryTreeNode.model_validate(item) for item in cached], meta=_meta(request)
        )

    tree = await DiscoveryService(session).get_category_tree(town_slug)
    await cache_set_json(cache_key, [n.model_dump(mode="json") for n in tree], ttl_seconds=120)
    response.headers["X-Cache"] = "MISS"
    return ApiResponse(data=tree, meta=_meta(request))


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


@search_router.get("/search", response_model=ApiResponse[SearchResponseData])
async def search_town_businesses(
    town_slug: str,
    request: Request,
    response: Response,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    area: str | None = Query(default=None),
    landmark: str | None = Query(default=None),
    lat: float | None = Query(default=None),
    lng: float | None = Query(default=None),
    radius_m: float | None = Query(default=None),
    min_price_paise: int | None = Query(default=None),
    max_price_paise: int | None = Query(default=None),
    verified_only: bool = Query(default=False),
    open_now: bool = Query(default=False),
    attributes: str | None = Query(default=None),
    sort: Literal["relevance", "distance", "newest", "freshness"] = Query(default="relevance"),
    page: int = Query(default=1),
    page_size: int = Query(default=20),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SearchResponseData]:
    allowed, _retry_after = await rate_limiter.check(
        f"search:{_client_ip(request)}",
        limit=settings.search_rate_limit_max,
        window_seconds=settings.search_rate_limit_window_seconds,
    )
    if not allowed:
        raise AppError(
            code="RATE_LIMITED",
            message="Too many search requests. Please wait a moment and try again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    attr_dict = _parse_attributes(attributes)
    try:
        params = SearchQueryParams(
            q=q,
            category=category,
            area=area,
            landmark=landmark,
            lat=lat,
            lng=lng,
            radius_m=radius_m,
            min_price_paise=min_price_paise,
            max_price_paise=max_price_paise,
            verified_only=verified_only,
            open_now=open_now,
            attributes=attr_dict,
            sort=sort,
            page=page,
            page_size=page_size,
        )
    except ValidationError as exc:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Invalid search parameters.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=[
                {"field": ".".join(str(p) for p in err["loc"]), "issue": err["msg"]}
                for err in exc.errors()
            ],
        ) from exc

    response.headers["Cache-Control"] = (
        "public, max-age=15, s-maxage=30, stale-while-revalidate=120"
    )
    cache_key = make_cache_key(
        "search:query", {"town": town_slug, **params.model_dump(mode="json")}
    )
    cached = await cache_get_json(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return ApiResponse(data=SearchResponseData.model_validate(cached), meta=_meta(request))

    data = await DiscoveryService(session).search(town_slug, params)
    await cache_set_json(cache_key, data.model_dump(mode="json"), ttl_seconds=30)
    response.headers["X-Cache"] = "MISS"
    return ApiResponse(data=data, meta=_meta(request))


def get_intent_provider(settings: Settings = Depends(get_settings)) -> IntentAIProvider:
    return build_intent_provider(settings)


@search_router.post("/search/ai", response_model=ApiResponse[AISearchResponseData])
async def ai_search_town_businesses(
    town_slug: str,
    body: AISearchRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
    provider: IntentAIProvider = Depends(get_intent_provider),
) -> ApiResponse[AISearchResponseData]:
    allowed, _retry_after = await rate_limiter.check(
        f"ai_search:{_client_ip(request)}",
        limit=settings.ai_search_rate_limit_max,
        window_seconds=settings.ai_search_rate_limit_window_seconds,
    )
    if not allowed:
        raise AppError(
            code="RATE_LIMITED",
            message="Too many AI search requests. Please wait a moment and try again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    data = await AISearchService(session, provider).search(town_slug, body)
    return ApiResponse(data=data, meta=_meta(request))


@search_router.get("/search/suggestions", response_model=ApiResponse[list[SearchSuggestionItem]])
async def search_suggestions(
    town_slug: str,
    request: Request,
    q: str = Query(min_length=2, max_length=80),
    limit: int = Query(default=8, ge=1, le=15),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SearchSuggestionItem]]:
    items = await DiscoveryService(session).get_suggestions(town_slug, q, limit=limit)
    return ApiResponse(data=items, meta=_meta(request))


@search_router.get("/businesses/{business_slug}", response_model=ApiResponse[dict[str, Any]])
async def get_public_business_profile(
    town_slug: str,
    business_slug: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    data = await DiscoveryService(session).get_public_business_profile(town_slug, business_slug)
    return ApiResponse(data=data, meta=_meta(request))
