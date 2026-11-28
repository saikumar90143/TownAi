import re
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_delete_prefix, cache_get_json, cache_set_json, make_cache_key
from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.core.exceptions import AppError
from app.core.security import rate_limiter
from app.modules.catalog.repository import CategoryRepository
from app.modules.identity.dependencies import (
    AuthContext,
    BusinessAccessContext,
    get_auth_context,
    require_business_access,
    require_roles,
    verify_csrf,
)
from app.modules.identity.models import UserRoleType
from app.modules.listings.discoverability import DiscoverabilityService
from app.modules.listings.models import CatalogItemType, MediaType, MembershipRole
from app.modules.listings.schemas import (
    BusinessCreateRequest,
    BusinessDiscoverabilityUpdateRequest,
    BusinessDraftCreateRequest,
    BusinessHourResponse,
    BusinessHoursReplaceRequest,
    BusinessIdentityUpdateRequest,
    BusinessLocationUpdateRequest,
    BusinessPresenceUpdateRequest,
    BusinessResponse,
    BusinessUpdateRequest,
    CatalogItemCreateRequest,
    CatalogItemResponse,
    CategoryAttributeResponse,
    EngagementSummaryResponse,
    MediaPresignRequest,
    MediaPresignResponse,
    MediaResponse,
    MediaUpdateRequest,
    ModerationDecisionRequest,
    OfferCreateRequest,
    OfferResponse,
    OnboardingStateResponse,
    StaffInvitationResponse,
    StaffInviteRequest,
    SubscriptionSummaryResponse,
    TagResponse,
    TeamOverviewResponse,
)
from app.modules.listings.service import BusinessService
from app.modules.listings.storage import build_media_storage
from app.modules.listings.uploads import make_safe_storage_key, validate_and_store_business_image
from app.modules.towns.repository import AreaRepository, TownRepository
from app.shared.schemas import ApiResponse, ResponseMeta

businesses_router = APIRouter(prefix="/businesses", tags=["Businesses"])
reference_router = APIRouter(tags=["Reference Data"])


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


class TownRef(BaseModel):
    id: UUID
    slug: str
    name_en: str
    name_te: str | None = None


class AreaRef(BaseModel):
    id: UUID
    town_id: UUID
    slug: str
    name_en: str
    name_te: str | None = None
    pincode: str | None = None


class CategoryRef(BaseModel):
    id: UUID
    parent_id: UUID | None = None
    slug: str
    name_en: str
    name_te: str | None = None
    icon_name: str | None = None


PUBLIC_REF_CACHE_CONTROL = "public, max-age=60, s-maxage=300, stale-while-revalidate=600"


@reference_router.get("/towns", response_model=ApiResponse[list[TownRef]])
async def list_towns(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[TownRef]]:
    response.headers["Cache-Control"] = PUBLIC_REF_CACHE_CONTROL
    cache_key = make_cache_key("ref:towns")
    cached = await cache_get_json(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return ApiResponse(
            data=[TownRef.model_validate(item) for item in cached], meta=_meta(request)
        )

    towns = await TownRepository(session).list_active()
    items = [TownRef(id=t.id, slug=t.slug, name_en=t.name_en, name_te=t.name_te) for t in towns]
    await cache_set_json(cache_key, [i.model_dump(mode="json") for i in items], ttl_seconds=300)
    response.headers["X-Cache"] = "MISS"
    return ApiResponse(data=items, meta=_meta(request))


@reference_router.get("/towns/{town_id}/areas", response_model=ApiResponse[list[AreaRef]])
async def list_town_areas(
    town_id: UUID,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AreaRef]]:
    response.headers["Cache-Control"] = PUBLIC_REF_CACHE_CONTROL
    cache_key = make_cache_key("ref:areas", str(town_id))
    cached = await cache_get_json(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return ApiResponse(
            data=[AreaRef.model_validate(item) for item in cached], meta=_meta(request)
        )

    areas = await AreaRepository(session).list_for_town(town_id)
    items = [
        AreaRef(
            id=a.id,
            town_id=a.town_id,
            slug=a.slug,
            name_en=a.name_en,
            name_te=a.name_te,
            pincode=a.pincode,
        )
        for a in areas
    ]
    await cache_set_json(cache_key, [i.model_dump(mode="json") for i in items], ttl_seconds=300)
    response.headers["X-Cache"] = "MISS"
    return ApiResponse(data=items, meta=_meta(request))


class AreaCreateByMerchantRequest(BaseModel):
    name_en: str = Field(min_length=2, max_length=120)
    name_te: str | None = Field(default=None, max_length=120)
    pincode: str | None = Field(default=None, max_length=12)


@reference_router.post(
    "/towns/{town_id}/areas",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[AreaRef],
)
async def create_town_area(
    town_id: UUID,
    body: AreaCreateByMerchantRequest,
    request: Request,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AreaRef]:
    """Allow an authenticated merchant to add a locality/area in an active town if missing."""
    from app.modules.towns.models import Area, Town

    allowed, _retry = await rate_limiter.check(
        f"area:create:{auth.user.id}", limit=10, window_seconds=86400
    )
    if not allowed:
        raise AppError(
            code="RATE_LIMITED",
            message="Area creation limit reached for today.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    town = (
        await session.execute(select(Town).where(Town.id == town_id, Town.is_active.is_(True)))
    ).scalar_one_or_none()
    if town is None:
        raise AppError(
            code="NOT_FOUND",
            message="Town not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    cleaned = re.sub(r"\s+", " ", body.name_en.strip())
    slug = re.sub(r"[^a-z0-9]+", "-", cleaned.lower()).strip("-")[:80] or "area"

    existing = (
        await session.execute(select(Area).where(Area.town_id == town_id, Area.slug == slug))
    ).scalar_one_or_none()
    if existing is not None:
        area = existing
    else:
        area = Area(
            town_id=town_id,
            slug=slug,
            name_en=cleaned,
            name_te=body.name_te.strip()[:120] if body.name_te and body.name_te.strip() else None,
            pincode=body.pincode.strip()[:12] if body.pincode and body.pincode.strip() else None,
            is_active=True,
        )
        session.add(area)
        await session.flush()
        await cache_delete_prefix(make_cache_key("ref:areas", str(town_id)))

    return ApiResponse(
        data=AreaRef(
            id=area.id,
            town_id=area.town_id,
            slug=area.slug,
            name_en=area.name_en,
            name_te=area.name_te,
            pincode=area.pincode,
        ),
        meta=_meta(request),
    )


@reference_router.get("/categories", response_model=ApiResponse[list[CategoryRef]])
async def list_categories(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CategoryRef]]:
    response.headers["Cache-Control"] = PUBLIC_REF_CACHE_CONTROL
    cache_key = make_cache_key("ref:categories")
    cached = await cache_get_json(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return ApiResponse(
            data=[CategoryRef.model_validate(item) for item in cached], meta=_meta(request)
        )

    categories = await CategoryRepository(session).list_active()
    seen_names: set[str] = set()
    items: list[CategoryRef] = []
    for c in categories:
        norm = c.name_en.strip().lower()
        if norm in seen_names:
            continue
        seen_names.add(norm)
        items.append(
            CategoryRef(
                id=c.id,
                parent_id=c.parent_id,
                slug=c.slug,
                name_en=c.name_en,
                name_te=c.name_te,
                icon_name=c.icon_name,
            )
        )
    await cache_set_json(cache_key, [i.model_dump(mode="json") for i in items], ttl_seconds=300)
    response.headers["X-Cache"] = "MISS"
    return ApiResponse(data=items, meta=_meta(request))


class CategorySuggestRequest(BaseModel):
    name_en: str
    name_te: str | None = None
    parent_id: UUID | None = None


class CategorySuggestResponse(BaseModel):
    id: UUID
    slug: str
    name_en: str
    name_te: str | None = None
    is_active: bool
    already_exists: bool
    message: str


@reference_router.post(
    "/categories/suggest",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[CategorySuggestResponse],
)
async def suggest_category(
    body: CategorySuggestRequest,
    request: Request,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CategorySuggestResponse]:
    allowed, _retry = await rate_limiter.check(
        f"cat:suggest:{auth.user.id}", limit=5, window_seconds=86400
    )
    if not allowed:
        raise AppError(
            code="RATE_LIMITED",
            message="Category suggestion limit reached for today. Please try again tomorrow.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    cat, already_exists = await DiscoverabilityService(session).suggest_category(
        actor_user_id=auth.user.id,
        name_en=body.name_en,
        name_te=body.name_te,
        parent_id=body.parent_id,
    )
    if already_exists and cat.is_active:
        msg = f"Category '{cat.name_en}' already exists and is ready to select."
    elif already_exists:
        msg = f"Category '{cat.name_en}' was already requested and is pending admin approval."
    else:
        msg = (
            f"Category '{cat.name_en}' submitted for admin approval. "
            "Meanwhile, select 'Other Local Businesses' or the closest category to continue."
        )
    return ApiResponse(
        data=CategorySuggestResponse(
            id=cat.id,
            slug=cat.slug,
            name_en=cat.name_en,
            name_te=cat.name_te,
            is_active=cat.is_active,
            already_exists=already_exists,
            message=msg,
        ),
        meta=_meta(request),
    )


@reference_router.get(
    "/categories/{category_id}/tags", response_model=ApiResponse[list[TagResponse]]
)
async def list_category_tags(
    category_id: UUID,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[TagResponse]]:
    response.headers["Cache-Control"] = PUBLIC_REF_CACHE_CONTROL
    tags = await DiscoverabilityService(session).list_approved_tags_for_category(category_id)
    return ApiResponse(
        data=[
            TagResponse(
                id=t.id,
                slug=t.slug,
                name_en=t.name_en,
                name_te=t.name_te,
                transliterations=list(t.transliterations or []),
                category_id=t.category_id,
                status=t.status,
                is_active=t.is_active,
            )
            for t in tags
        ],
        meta=_meta(request),
    )


@reference_router.get(
    "/categories/{category_id}/attributes",
    response_model=ApiResponse[list[CategoryAttributeResponse]],
)
async def list_category_attributes(
    category_id: UUID,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CategoryAttributeResponse]]:
    response.headers["Cache-Control"] = PUBLIC_REF_CACHE_CONTROL
    attrs = await DiscoverabilityService(session).list_attributes_for_categories([category_id])
    return ApiResponse(
        data=[
            CategoryAttributeResponse(
                id=a.id,
                category_id=a.category_id,
                key=a.key,
                label_en=a.label_en,
                label_te=a.label_te,
                value_type=a.value_type,
                options=a.options,
                is_filterable=a.is_filterable,
                is_required=a.is_required,
                validation_rules=dict(a.validation_rules or {}),
                is_active=a.is_active,
                sort_order=a.sort_order,
            )
            for a in attrs
        ],
        meta=_meta(request),
    )


# --- Business Registration & Profile ---


@businesses_router.post(
    "/draft",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[OnboardingStateResponse],
)
async def create_business_draft(
    body: BusinessDraftCreateRequest,
    request: Request,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[OnboardingStateResponse]:
    state = await BusinessService(session).create_draft(owner=auth.user, payload=body)
    return ApiResponse(data=state, meta=_meta(request))


@businesses_router.get(
    "/{business_id}/onboarding", response_model=ApiResponse[OnboardingStateResponse]
)
async def get_business_onboarding(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[OnboardingStateResponse]:
    state = await BusinessService(session).get_onboarding_state(access.business_id)
    return ApiResponse(data=state, meta=_meta(request))


@businesses_router.patch(
    "/{business_id}/identity", response_model=ApiResponse[OnboardingStateResponse]
)
async def update_business_identity(
    body: BusinessIdentityUpdateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[OnboardingStateResponse]:
    state = await BusinessService(session).update_identity(
        business_id=access.business_id,
        actor_user_id=access.auth.user.id,
        payload=body,
    )
    return ApiResponse(data=state, meta=_meta(request))


@businesses_router.patch(
    "/{business_id}/location", response_model=ApiResponse[OnboardingStateResponse]
)
async def update_business_location(
    body: BusinessLocationUpdateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[OnboardingStateResponse]:
    state = await BusinessService(session).update_location(
        business_id=access.business_id,
        actor_user_id=access.auth.user.id,
        payload=body,
    )
    return ApiResponse(data=state, meta=_meta(request))


@businesses_router.patch(
    "/{business_id}/discoverability", response_model=ApiResponse[OnboardingStateResponse]
)
async def update_business_discoverability(
    body: BusinessDiscoverabilityUpdateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[OnboardingStateResponse]:
    state = await BusinessService(session).update_discoverability(
        business_id=access.business_id,
        actor_user_id=access.auth.user.id,
        payload=body,
    )
    return ApiResponse(data=state, meta=_meta(request))


@businesses_router.patch(
    "/{business_id}/presence", response_model=ApiResponse[OnboardingStateResponse]
)
async def update_business_presence(
    body: BusinessPresenceUpdateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[OnboardingStateResponse]:
    state = await BusinessService(session).update_presence(
        business_id=access.business_id,
        actor_user_id=access.auth.user.id,
        payload=body,
    )
    return ApiResponse(data=state, meta=_meta(request))


@businesses_router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[BusinessResponse],
)
async def create_business(
    body: BusinessCreateRequest,
    request: Request,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[BusinessResponse]:
    biz = await BusinessService(session).create_business(owner=auth.user, payload=body)
    return ApiResponse(data=biz, meta=_meta(request))


@businesses_router.get("/mine", response_model=ApiResponse[list[BusinessResponse]])
async def list_my_businesses(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[BusinessResponse]]:
    items = await BusinessService(session).list_user_businesses(auth.user.id)
    return ApiResponse(data=items, meta=_meta(request))


@businesses_router.get("/{business_id}", response_model=ApiResponse[BusinessResponse])
async def get_business(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[BusinessResponse]:
    svc = BusinessService(session)
    biz = await svc.get_business_or_404(access.business_id)
    return ApiResponse(data=await svc.to_response(biz), meta=_meta(request))


@businesses_router.patch("/{business_id}", response_model=ApiResponse[BusinessResponse])
async def update_business(
    body: BusinessUpdateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[BusinessResponse]:
    biz = await BusinessService(session).update_business(
        business_id=access.business_id,
        actor_user_id=access.auth.user.id,
        payload=body,
    )
    return ApiResponse(data=biz, meta=_meta(request))


# --- Submission & Moderator Approval Workflow ---


@businesses_router.post("/{business_id}/submit", response_model=ApiResponse[BusinessResponse])
async def submit_business_for_review(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[BusinessResponse]:
    biz = await BusinessService(session).submit_for_review(
        business_id=access.business_id, actor=access.auth.user
    )
    return ApiResponse(data=biz, meta=_meta(request))


@businesses_router.post("/{business_id}/moderate", response_model=ApiResponse[BusinessResponse])
async def moderate_business(
    business_id: UUID,
    body: ModerationDecisionRequest,
    request: Request,
    auth: AuthContext = Depends(
        require_roles(UserRoleType.MODERATOR, UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[BusinessResponse]:
    biz = await BusinessService(session).moderate_business(
        business_id=business_id,
        moderator_id=auth.user.id,
        decision=body.decision,
        notes=body.notes,
    )
    return ApiResponse(data=biz, meta=_meta(request))


# --- Opening Hours ---


@businesses_router.get(
    "/{business_id}/hours", response_model=ApiResponse[list[BusinessHourResponse]]
)
async def list_hours(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[BusinessHourResponse]]:
    rows = await BusinessService(session).list_hours(access.business_id)
    return ApiResponse(
        data=[
            BusinessHourResponse(
                id=h.id,
                day_of_week=h.day_of_week,
                open_time=h.open_time,
                close_time=h.close_time,
                is_closed=h.is_closed,
                is_24_hours=h.is_24_hours,
            )
            for h in rows
        ],
        meta=_meta(request),
    )


@businesses_router.put(
    "/{business_id}/hours", response_model=ApiResponse[list[BusinessHourResponse]]
)
async def replace_hours(
    body: BusinessHoursReplaceRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[BusinessHourResponse]]:
    rows = await BusinessService(session).replace_hours(
        business_id=access.business_id, hours=body.hours
    )
    return ApiResponse(
        data=[
            BusinessHourResponse(
                id=h.id,
                day_of_week=h.day_of_week,
                open_time=h.open_time,
                close_time=h.close_time,
                is_closed=h.is_closed,
                is_24_hours=h.is_24_hours,
            )
            for h in rows
        ],
        meta=_meta(request),
    )


# --- Products & Services ---


@businesses_router.get(
    "/{business_id}/catalog-items", response_model=ApiResponse[list[CatalogItemResponse]]
)
async def list_catalog_items(
    request: Request,
    item_type: CatalogItemType | None = Query(default=None),
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CatalogItemResponse]]:
    rows = await BusinessService(session).list_catalog_items(access.business_id, item_type)
    return ApiResponse(
        data=[
            CatalogItemResponse(
                id=i.id,
                item_type=i.item_type,
                name_en=i.name_en,
                name_te=i.name_te,
                description_en=i.description_en,
                description_te=i.description_te,
                price_paise=i.price_paise,
                currency_code=i.currency_code,
                is_available=i.is_available,
                sort_order=i.sort_order,
            )
            for i in rows
        ],
        meta=_meta(request),
    )


@businesses_router.post(
    "/{business_id}/catalog-items",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[CatalogItemResponse],
)
async def create_catalog_item(
    body: CatalogItemCreateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CatalogItemResponse]:
    i = await BusinessService(session).create_catalog_item(
        business_id=access.business_id, payload=body
    )
    return ApiResponse(
        data=CatalogItemResponse(
            id=i.id,
            item_type=i.item_type,
            name_en=i.name_en,
            name_te=i.name_te,
            description_en=i.description_en,
            description_te=i.description_te,
            price_paise=i.price_paise,
            currency_code=i.currency_code,
            is_available=i.is_available,
            sort_order=i.sort_order,
        ),
        meta=_meta(request),
    )


@businesses_router.delete(
    "/{business_id}/catalog-items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_catalog_item(
    item_id: UUID,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await BusinessService(session).delete_catalog_item(
        business_id=access.business_id, item_id=item_id
    )


class ParsedMenuItemDTO(BaseModel):
    name_en: str
    name_te: str | None = None
    price_inr: float | None = None
    description_en: str | None = None


class ParseMenuResponse(BaseModel):
    items: list[ParsedMenuItemDTO]
    source: str
    raw_text_preview: str | None = None
    warning: str | None = None


class BulkCatalogItemCreateRequest(BaseModel):
    items: list[CatalogItemCreateRequest] = Field(min_length=1, max_length=100)


@businesses_router.post(
    "/{business_id}/catalog-items/parse-menu",
    response_model=ApiResponse[ParseMenuResponse],
)
async def parse_menu_for_catalog(
    request: Request,
    file: UploadFile | None = File(default=None),
    raw_text: str | None = Form(default=None),
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[ParseMenuResponse]:
    """Scan/parse a menu photo (JPG/PNG/WebP), CSV/TXT file, or pasted text."""
    from app.modules.listings.menu_parser import extract_menu_items

    allowed, _retry = await rate_limiter.check(
        f"menu:parse:{access.auth.user.id}", limit=30, window_seconds=3600
    )
    if not allowed:
        raise AppError(
            code="RATE_LIMITED",
            message="Too many menu scan requests. Please try again shortly.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    file_bytes = await file.read() if file is not None else None
    items, source, preview, warning = await extract_menu_items(
        settings=settings,
        file_bytes=file_bytes,
        filename=file.filename if file is not None else None,
        content_type=file.content_type if file is not None else None,
        raw_text=raw_text,
    )
    return ApiResponse(
        data=ParseMenuResponse(
            items=[
                ParsedMenuItemDTO(
                    name_en=i.name_en,
                    name_te=i.name_te,
                    price_inr=i.price_inr,
                    description_en=i.description_en,
                )
                for i in items
            ],
            source=source,
            raw_text_preview=preview,
            warning=warning,
        ),
        meta=_meta(request),
    )


@businesses_router.post(
    "/{business_id}/catalog-items/bulk",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[list[CatalogItemResponse]],
)
async def bulk_create_catalog_items(
    body: BulkCatalogItemCreateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CatalogItemResponse]]:
    rows = await BusinessService(session).bulk_create_catalog_items(
        business_id=access.business_id, payloads=body.items
    )
    return ApiResponse(
        data=[
            CatalogItemResponse(
                id=i.id,
                item_type=i.item_type,
                name_en=i.name_en,
                name_te=i.name_te,
                description_en=i.description_en,
                description_te=i.description_te,
                price_paise=i.price_paise,
                currency_code=i.currency_code,
                is_available=i.is_available,
                sort_order=i.sort_order,
            )
            for i in rows
        ],
        meta=_meta(request),
    )


# --- Secure Media Uploads ---


@businesses_router.get("/{business_id}/media", response_model=ApiResponse[list[MediaResponse]])
async def list_media(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MediaResponse]]:
    rows = await BusinessService(session).list_media(access.business_id)
    return ApiResponse(
        data=[
            MediaResponse(
                id=m.id,
                media_type=m.media_type,
                storage_key=m.storage_key,
                mime_type=m.mime_type,
                size_bytes=m.size_bytes,
                status=m.status,
                is_cover=m.is_cover,
                sort_order=m.sort_order,
            )
            for m in rows
        ],
        meta=_meta(request),
    )


@businesses_router.post(
    "/{business_id}/media/presign",
    response_model=ApiResponse[MediaPresignResponse],
)
async def presign_media_upload(
    body: MediaPresignRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[MediaPresignResponse]:
    storage_key = make_safe_storage_key(
        business_id=access.business_id,
        mime_type=body.mime_type,
        is_private=(body.media_type == MediaType.DOCUMENT),
    )
    presigned = build_media_storage(settings).create_presigned_upload(
        storage_key=storage_key,
        content_type=body.mime_type,
        max_size_bytes=min(body.size_bytes, settings.media_max_size_bytes),
    )
    return ApiResponse(
        data=MediaPresignResponse(
            provider=presigned.provider,
            storage_key=presigned.storage_key,
            upload_url=presigned.upload_url,
            method=presigned.method,
            headers=presigned.headers,
            expires_in_seconds=presigned.expires_in_seconds,
        ),
        meta=_meta(request),
    )


@businesses_router.post(
    "/{business_id}/media",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[MediaResponse],
)
async def upload_media(
    request: Request,
    file: UploadFile = File(...),
    media_type: MediaType = Form(default=MediaType.PHOTO),
    is_cover: bool = Form(default=False),
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[MediaResponse]:
    is_private = media_type == MediaType.DOCUMENT
    (
        storage_key,
        detected_mime,
        size_bytes,
        width_px,
        height_px,
        storage_provider,
    ) = await validate_and_store_business_image(
        business_id=access.business_id,
        file=file,
        settings=settings,
        is_private=is_private,
    )
    m = await BusinessService(session).record_media(
        business_id=access.business_id,
        storage_key=storage_key,
        mime_type=detected_mime,
        size_bytes=size_bytes,
        media_type=media_type,
        is_cover=is_cover,
        width_px=width_px,
        height_px=height_px,
        storage_provider=storage_provider,
        is_private=is_private,
    )
    return ApiResponse(
        data=MediaResponse(
            id=m.id,
            media_type=m.media_type,
            storage_key=m.storage_key,
            storage_provider=m.storage_provider,
            mime_type=m.mime_type,
            size_bytes=m.size_bytes,
            width_px=m.width_px,
            height_px=m.height_px,
            is_private=m.is_private,
            status=m.status,
            is_cover=m.is_cover,
            sort_order=m.sort_order,
        ),
        meta=_meta(request),
    )


@businesses_router.patch(
    "/{business_id}/media/{media_id}",
    response_model=ApiResponse[MediaResponse],
)
async def update_media(
    media_id: UUID,
    body: MediaUpdateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MediaResponse]:
    m = await BusinessService(session).update_media(
        business_id=access.business_id, media_id=media_id, payload=body
    )
    return ApiResponse(
        data=MediaResponse(
            id=m.id,
            media_type=m.media_type,
            storage_key=m.storage_key,
            storage_provider=m.storage_provider,
            mime_type=m.mime_type,
            size_bytes=m.size_bytes,
            width_px=m.width_px,
            height_px=m.height_px,
            is_private=m.is_private,
            status=m.status,
            is_cover=m.is_cover,
            sort_order=m.sort_order,
        ),
        meta=_meta(request),
    )


@businesses_router.delete("/{business_id}/media/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_media(
    media_id: UUID,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await BusinessService(session).delete_media(business_id=access.business_id, media_id=media_id)


# --- Offers ---


@businesses_router.get("/{business_id}/offers", response_model=ApiResponse[list[OfferResponse]])
async def list_offers(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[OfferResponse]]:
    rows = await BusinessService(session).list_offers(access.business_id)
    return ApiResponse(
        data=[
            OfferResponse(
                id=o.id,
                title_en=o.title_en,
                title_te=o.title_te,
                description_en=o.description_en,
                description_te=o.description_te,
                status=o.status,
                starts_at=o.starts_at,
                ends_at=o.ends_at,
            )
            for o in rows
        ],
        meta=_meta(request),
    )


@businesses_router.post(
    "/{business_id}/offers",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[OfferResponse],
)
async def create_offer(
    body: OfferCreateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[OfferResponse]:
    o = await BusinessService(session).create_offer(business_id=access.business_id, payload=body)
    return ApiResponse(
        data=OfferResponse(
            id=o.id,
            title_en=o.title_en,
            title_te=o.title_te,
            description_en=o.description_en,
            description_te=o.description_te,
            status=o.status,
            starts_at=o.starts_at,
            ends_at=o.ends_at,
        ),
        meta=_meta(request),
    )


# --- Engagement, Subscription & Team ---


@businesses_router.get(
    "/{business_id}/engagement", response_model=ApiResponse[EngagementSummaryResponse]
)
async def get_engagement(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER,
            MembershipRole.MANAGER,
            MembershipRole.STAFF,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EngagementSummaryResponse]:
    summary = await BusinessService(session).get_engagement_summary(access.business_id)
    return ApiResponse(data=summary, meta=_meta(request))


@businesses_router.get(
    "/{business_id}/subscription", response_model=ApiResponse[SubscriptionSummaryResponse]
)
async def get_subscription(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=False)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SubscriptionSummaryResponse]:
    summary = await BusinessService(session).get_subscription_summary(access.business_id)
    return ApiResponse(data=summary, meta=_meta(request))


@businesses_router.get("/{business_id}/team", response_model=ApiResponse[TeamOverviewResponse])
async def get_team(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=False)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[TeamOverviewResponse]:
    team = await BusinessService(session).get_team(access.business_id)
    return ApiResponse(data=team, meta=_meta(request))


@businesses_router.post(
    "/{business_id}/team/invitations",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[StaffInvitationResponse],
)
async def invite_staff(
    body: StaffInviteRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[StaffInvitationResponse]:
    inv = await BusinessService(session).invite_staff(
        business_id=access.business_id,
        inviter_id=access.auth.user.id,
        payload=body,
    )
    return ApiResponse(
        data=StaffInvitationResponse(
            id=inv.id,
            invited_phone_e164=inv.invited_phone_e164,
            invited_email=inv.invited_email,
            role=inv.role,
            status=inv.status,
            expires_at=inv.expires_at,
        ),
        meta=_meta(request),
    )
