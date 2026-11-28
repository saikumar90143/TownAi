from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_delete_prefix
from app.core.database import get_db_session
from app.modules.admin.schemas import (
    AdminActivityResponse,
    AdminOverviewResponse,
    AdminVerificationItem,
    AreaCreateRequest,
    BulkApproveRequest,
    BulkApproveResponse,
    CategoryCreateRequest,
    PaginatedAdminList,
    RoleAssignRequest,
    TownCreateRequest,
    UserStatusChangeRequest,
)
from app.modules.admin.service import AdminPlatformService
from app.modules.catalog.models import TagStatus
from app.modules.identity.dependencies import AuthContext, require_roles
from app.modules.identity.models import UserRoleType
from app.modules.listings.discoverability import DiscoverabilityService
from app.modules.listings.models import BusinessStatus, OfferStatus, VerificationStatus
from app.modules.listings.schemas import (
    AdminTagCreateRequest,
    AdminTagModerateRequest,
    CategoryAttributeCreateRequest,
    CategoryAttributeResponse,
    CategoryAttributeUpdateRequest,
    TagResponse,
)
from app.modules.moderation.models import ReportStatus, ReviewStatus
from app.modules.monetization.models import CampaignStatus
from app.modules.monetization.sponsored_service import (
    CampaignHistoryResponse,
    EligibleBusinessDTO,
    PlacementAssignRequest,
    PlacementRecordDTO,
    PlacementUpdateRequest,
    PositionBoardResponse,
    SponsoredPlacementService,
)
from app.shared.schemas import ApiResponse, ResponseMeta

admin_router = APIRouter(prefix="/admin", tags=["Admin & Moderation Platform"])

MOD_ROLES = (UserRoleType.MODERATOR, UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN)
ADMIN_ROLES = (UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN)


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


# --- Moderator + Admin + Super Admin ---


@admin_router.get("/overview", response_model=ApiResponse[AdminOverviewResponse])
async def admin_overview(
    request: Request,
    _auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminOverviewResponse]:
    return ApiResponse(data=await AdminPlatformService(session).get_overview(), meta=_meta(request))


@admin_router.get("/businesses", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_businesses(
    request: Request,
    status_filter: BusinessStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_businesses(
        status_filter=status_filter, q=q, page=page, page_size=page_size
    )
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.post("/businesses/bulk-approve", response_model=ApiResponse[BulkApproveResponse])
async def admin_bulk_approve(
    body: BulkApproveRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[BulkApproveResponse]:
    res = await AdminPlatformService(session).bulk_approve_businesses(
        business_ids=body.business_ids, moderator_id=auth.user.id, notes=body.notes
    )
    return ApiResponse(data=res, meta=_meta(request))


@admin_router.get(
    "/verifications", response_model=ApiResponse[PaginatedAdminList[AdminVerificationItem]]
)
async def admin_list_verifications(
    request: Request,
    status_filter: VerificationStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[AdminVerificationItem]]:
    data = await AdminPlatformService(session).list_verifications(
        status_filter=status_filter, page=page, page_size=page_size
    )
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.get("/reviews", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_reviews(
    request: Request,
    status_filter: ReviewStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_reviews(
        status_filter=status_filter, page=page, page_size=page_size
    )
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.get("/reports", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_reports(
    request: Request,
    status_filter: ReportStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_reports(
        status_filter=status_filter, page=page, page_size=page_size
    )
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.get("/offers", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_offers(
    request: Request,
    status_filter: OfferStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_offers(
        status_filter=status_filter, page=page, page_size=page_size
    )
    return ApiResponse(data=data, meta=_meta(request))


# --- Admin + Super Admin ONLY (Moderators blocked with 403) ---


@admin_router.get("/users", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_users(
    request: Request,
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_users(q=q, page=page, page_size=page_size)
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.post("/users/{user_id}/status")
async def admin_set_user_status(
    user_id: UUID,
    body: UserStatusChangeRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    res = await AdminPlatformService(session).set_user_status(
        user_id=user_id, actor_id=auth.user.id, payload=body
    )
    return ApiResponse(data=res, meta=_meta(request))


@admin_router.post("/categories", status_code=status.HTTP_201_CREATED)
async def admin_create_category(
    body: CategoryCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    res = await AdminPlatformService(session).create_category(actor_id=auth.user.id, payload=body)
    return ApiResponse(data=res, meta=_meta(request))


@admin_router.post("/towns", status_code=status.HTTP_201_CREATED)
async def admin_create_town(
    body: TownCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    res = await AdminPlatformService(session).create_town(actor_id=auth.user.id, payload=body)
    return ApiResponse(data=res, meta=_meta(request))


@admin_router.post("/towns/{town_id}/areas", status_code=status.HTTP_201_CREATED)
async def admin_create_area(
    town_id: UUID,
    body: AreaCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    res = await AdminPlatformService(session).create_area(
        town_id=town_id, actor_id=auth.user.id, payload=body
    )
    return ApiResponse(data=res, meta=_meta(request))


@admin_router.get("/campaigns", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_campaigns(
    request: Request,
    status_filter: CampaignStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_campaigns(
        status_filter=status_filter, page=page, page_size=page_size
    )
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.get("/subscriptions", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_subscriptions(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_subscriptions(page=page, page_size=page_size)
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.get("/payments", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_payments(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_payments(page=page, page_size=page_size)
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.get("/analytics", response_model=ApiResponse[AdminActivityResponse])
async def admin_analytics(
    request: Request,
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminActivityResponse]:
    return ApiResponse(
        data=await AdminPlatformService(session).get_analytics_and_activity(), meta=_meta(request)
    )


@admin_router.get("/audit-logs", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_audit_logs(
    request: Request,
    action: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_audit_logs(
        action=action, page=page, page_size=page_size
    )
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.get("/exports/audit-logs")
async def admin_export_audit_logs(
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    csv_text = await AdminPlatformService(session).export_audit_logs_csv(actor_id=auth.user.id)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit-logs.csv"'},
    )


# --- Super Admin ONLY (Moderators & Admins blocked with 403) ---


@admin_router.get("/roles", response_model=ApiResponse[PaginatedAdminList[dict[str, Any]]])
async def admin_list_roles(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _auth: AuthContext = Depends(require_roles(UserRoleType.SUPER_ADMIN, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PaginatedAdminList[dict[str, Any]]]:
    data = await AdminPlatformService(session).list_roles(page=page, page_size=page_size)
    return ApiResponse(data=data, meta=_meta(request))


@admin_router.post("/roles", status_code=status.HTTP_201_CREATED)
async def admin_assign_role(
    body: RoleAssignRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(UserRoleType.SUPER_ADMIN, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    res = await AdminPlatformService(session).assign_role(actor_id=auth.user.id, payload=body)
    return ApiResponse(data=res, meta=_meta(request))


@admin_router.get("/performance", response_model=ApiResponse[dict[str, Any]])
async def admin_performance_metrics(
    request: Request,
    _auth: AuthContext = Depends(
        require_roles(UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN, require_csrf=False)
    ),
) -> ApiResponse[dict[str, Any]]:
    """Admin-only API latency/error percentiles and Core Web Vitals snapshot."""
    from app.core.metrics import metrics_registry

    return ApiResponse(data=metrics_registry.snapshot(), meta=_meta(request))


# --- Dynamic Category Attributes & Search Tags Management ---


@admin_router.post(
    "/categories/{category_id}/attributes",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[CategoryAttributeResponse],
)
async def admin_create_category_attribute(
    category_id: UUID,
    body: CategoryAttributeCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CategoryAttributeResponse]:
    a = await DiscoverabilityService(session).create_category_attribute(
        category_id=category_id,
        actor_user_id=auth.user.id,
        key=body.key,
        label_en=body.label_en,
        label_te=body.label_te,
        value_type=body.value_type,
        options=body.options,
        is_filterable=body.is_filterable,
        is_required=body.is_required,
        validation_rules=body.validation_rules,
        sort_order=body.sort_order,
    )
    return ApiResponse(
        data=CategoryAttributeResponse(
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
        ),
        meta=_meta(request),
    )


@admin_router.patch(
    "/categories/{category_id}/attributes/{attribute_id}",
    response_model=ApiResponse[CategoryAttributeResponse],
)
async def admin_update_category_attribute(
    category_id: UUID,
    attribute_id: UUID,
    body: CategoryAttributeUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CategoryAttributeResponse]:
    a = await DiscoverabilityService(session).update_category_attribute(
        category_id=category_id,
        attribute_id=attribute_id,
        actor_user_id=auth.user.id,
        updates=body.model_dump(exclude_unset=True),
    )
    return ApiResponse(
        data=CategoryAttributeResponse(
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
        ),
        meta=_meta(request),
    )


@admin_router.delete(
    "/categories/{category_id}/attributes/{attribute_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def admin_delete_category_attribute(
    category_id: UUID,
    attribute_id: UUID,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await DiscoverabilityService(session).delete_category_attribute(
        category_id=category_id, attribute_id=attribute_id, actor_user_id=auth.user.id
    )


@admin_router.get("/tags", response_model=ApiResponse[list[TagResponse]])
async def admin_list_tags(
    request: Request,
    status_filter: TagStatus | None = Query(default=None, alias="status"),
    category_id: UUID | None = Query(default=None),
    _auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[TagResponse]]:
    tags = await DiscoverabilityService(session).list_admin_tags(
        status_filter=status_filter, category_id=category_id
    )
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


@admin_router.post(
    "/tags", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[TagResponse]
)
async def admin_create_tag(
    body: AdminTagCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[TagResponse]:
    t = await DiscoverabilityService(session).create_admin_tag(
        actor_user_id=auth.user.id,
        name_en=body.name_en,
        name_te=body.name_te,
        transliterations=body.transliterations,
        category_id=body.category_id,
    )
    return ApiResponse(
        data=TagResponse(
            id=t.id,
            slug=t.slug,
            name_en=t.name_en,
            name_te=t.name_te,
            transliterations=list(t.transliterations or []),
            category_id=t.category_id,
            status=t.status,
            is_active=t.is_active,
        ),
        meta=_meta(request),
    )


@admin_router.patch("/tags/{tag_id}", response_model=ApiResponse[TagResponse])
async def admin_moderate_tag(
    tag_id: UUID,
    body: AdminTagModerateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*MOD_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[TagResponse]:
    t = await DiscoverabilityService(session).moderate_tag(
        tag_id=tag_id,
        actor_user_id=auth.user.id,
        new_status=body.status,
        is_active=body.is_active,
        name_te=body.name_te,
        transliterations=body.transliterations,
    )
    return ApiResponse(
        data=TagResponse(
            id=t.id,
            slug=t.slug,
            name_en=t.name_en,
            name_te=t.name_te,
            transliterations=list(t.transliterations or []),
            category_id=t.category_id,
            status=t.status,
            is_active=t.is_active,
        ),
        meta=_meta(request),
    )


# --- Category-Based Sponsored Search Priority Management (Positions 1-5) ---


@admin_router.get("/sponsored/positions", response_model=ApiResponse[PositionBoardResponse])
async def admin_sponsored_positions(
    request: Request,
    town_id: UUID = Query(...),
    category_id: UUID = Query(...),
    subcategory_id: UUID | None = Query(default=None),
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PositionBoardResponse]:
    board = await SponsoredPlacementService(session).get_position_board(
        town_id=town_id, category_id=category_id, subcategory_id=subcategory_id
    )
    return ApiResponse(data=board, meta=_meta(request))


@admin_router.get(
    "/sponsored/eligible-businesses", response_model=ApiResponse[list[EligibleBusinessDTO]]
)
async def admin_sponsored_eligible_businesses(
    request: Request,
    town_id: UUID = Query(...),
    category_id: UUID = Query(...),
    subcategory_id: UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[EligibleBusinessDTO]]:
    items = await SponsoredPlacementService(session).list_eligible_businesses(
        town_id=town_id, category_id=category_id, subcategory_id=subcategory_id, q=q
    )
    return ApiResponse(data=items, meta=_meta(request))


@admin_router.post(
    "/sponsored/placements",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[PlacementRecordDTO],
)
async def admin_assign_sponsored_placement(
    body: PlacementAssignRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PlacementRecordDTO]:
    rec = await SponsoredPlacementService(session).assign_placement(
        actor_id=auth.user.id, payload=body
    )
    return ApiResponse(data=rec, meta=_meta(request))


@admin_router.patch(
    "/sponsored/placements/{placement_id}",
    response_model=ApiResponse[PlacementRecordDTO],
)
async def admin_update_sponsored_placement(
    placement_id: UUID,
    body: PlacementUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PlacementRecordDTO]:
    rec = await SponsoredPlacementService(session).update_placement(
        placement_id=placement_id, actor_id=auth.user.id, payload=body
    )
    return ApiResponse(data=rec, meta=_meta(request))


@admin_router.get("/categories", response_model=ApiResponse[list[dict[str, Any]]])
async def admin_list_all_categories(
    request: Request,
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[dict[str, Any]]]:
    cats = await DiscoverabilityService(session).list_all_categories()
    return ApiResponse(
        data=[
            {
                "id": str(c.id),
                "parent_id": str(c.parent_id) if c.parent_id else None,
                "slug": c.slug,
                "name_en": c.name_en,
                "name_te": c.name_te,
                "sort_order": c.sort_order,
                "is_active": c.is_active,
            }
            for c in cats
        ],
        meta=_meta(request),
    )


@admin_router.patch("/categories/{category_id}", response_model=ApiResponse[dict[str, Any]])
async def admin_update_category_status(
    category_id: UUID,
    body: dict[str, bool],
    request: Request,
    auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=True)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    cat = await DiscoverabilityService(session).set_category_active(
        category_id=category_id,
        actor_user_id=auth.user.id,
        is_active=bool(body.get("is_active", True)),
    )
    await cache_delete_prefix("ref:categories")
    return ApiResponse(
        data={
            "id": str(cat.id),
            "slug": cat.slug,
            "name_en": cat.name_en,
            "name_te": cat.name_te,
            "is_active": cat.is_active,
        },
        meta=_meta(request),
    )


@admin_router.get(
    "/sponsored/campaigns/{campaign_id}/history",
    response_model=ApiResponse[CampaignHistoryResponse],
)
async def admin_sponsored_campaign_history(
    campaign_id: UUID,
    request: Request,
    _auth: AuthContext = Depends(require_roles(*ADMIN_ROLES, require_csrf=False)),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CampaignHistoryResponse]:
    history = await SponsoredPlacementService(session).get_campaign_history(campaign_id)
    return ApiResponse(data=history, meta=_meta(request))
