from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.modules.identity.dependencies import (
    AuthContext,
    BusinessAccessContext,
    require_business_access,
    require_roles,
    verify_csrf,
)
from app.modules.identity.models import UserRoleType
from app.modules.listings.models import MembershipRole
from app.modules.listings.uploads import validate_and_store_business_image
from app.modules.moderation.schemas import (
    DuplicateCandidateResponse,
    MapPinResponse,
    OfferModerationRequest,
    PublicOfferResponse,
    PublicReviewsSummaryResponse,
    ReportCreateRequest,
    ReportResolveRequest,
    ReportResponse,
    ReviewCreateRequest,
    ReviewModerationRequest,
    ReviewResponse,
    ReviewUpdateRequest,
    VerificationDecisionRequest,
    VerificationRecordResponse,
)
from app.modules.moderation.service import TrustEngagementService
from app.shared.schemas import ApiResponse, ResponseMeta

trust_router = APIRouter(tags=["Maps, Reviews, Offers & Trust"])


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


# --- Map Discovery ---


@trust_router.get(
    "/towns/{town_slug}/map/businesses", response_model=ApiResponse[list[MapPinResponse]]
)
async def get_map_businesses(
    town_slug: str,
    request: Request,
    min_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    max_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    min_lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    max_lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    radius_m: float | None = Query(default=None, ge=100.0, le=25000.0),
    area: str | None = Query(default=None),
    category_id: UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MapPinResponse]]:
    pins = await TrustEngagementService(session).get_map_pins(
        town_slug=town_slug,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lng=min_lng,
        max_lng=max_lng,
        lat=lat,
        lng=lng,
        radius_m=radius_m,
        area_slug=area,
        category_id=category_id,
    )
    return ApiResponse(data=pins, meta=_meta(request))


# --- Reviews ---


@trust_router.get(
    "/towns/{town_slug}/businesses/{business_id}/reviews",
    response_model=ApiResponse[PublicReviewsSummaryResponse],
)
async def list_public_reviews(
    town_slug: str,
    business_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PublicReviewsSummaryResponse]:
    summary = await TrustEngagementService(session).get_public_reviews(
        town_slug=town_slug, business_id=business_id
    )
    return ApiResponse(data=summary, meta=_meta(request))


@trust_router.post(
    "/towns/{town_slug}/businesses/{business_id}/reviews",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[ReviewResponse],
)
async def submit_review(
    town_slug: str,
    business_id: UUID,
    body: ReviewCreateRequest,
    request: Request,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ReviewResponse]:
    r = await TrustEngagementService(session).create_review(
        town_slug=town_slug, business_id=business_id, author=auth.user, payload=body
    )
    return ApiResponse(
        data=ReviewResponse(
            id=r.id,
            business_id=r.business_id,
            author_user_id=r.author_user_id,
            rating=r.rating,
            comment=r.comment,
            status=r.status,
            created_at=r.created_at,
            updated_at=r.updated_at,
        ),
        meta=_meta(request),
    )


@trust_router.patch(
    "/towns/{town_slug}/reviews/{review_id}",
    response_model=ApiResponse[ReviewResponse],
)
async def edit_review(
    town_slug: str,
    review_id: UUID,
    body: ReviewUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(verify_csrf),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ReviewResponse]:
    r = await TrustEngagementService(session).edit_review(
        town_slug=town_slug, review_id=review_id, author_id=auth.user.id, payload=body
    )
    return ApiResponse(
        data=ReviewResponse(
            id=r.id,
            business_id=r.business_id,
            author_user_id=r.author_user_id,
            rating=r.rating,
            comment=r.comment,
            status=r.status,
            created_at=r.created_at,
            updated_at=r.updated_at,
        ),
        meta=_meta(request),
    )


@trust_router.post(
    "/moderation/reviews/{review_id}/decision",
    response_model=ApiResponse[ReviewResponse],
)
async def moderate_review(
    review_id: UUID,
    body: ReviewModerationRequest,
    request: Request,
    auth: AuthContext = Depends(
        require_roles(UserRoleType.MODERATOR, UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ReviewResponse]:
    r = await TrustEngagementService(session).moderate_review(
        review_id=review_id,
        moderator_id=auth.user.id,
        decision=body.decision,
        reason=body.reason,
    )
    return ApiResponse(
        data=ReviewResponse(
            id=r.id,
            business_id=r.business_id,
            author_user_id=r.author_user_id,
            rating=r.rating,
            comment=r.comment,
            status=r.status,
            created_at=r.created_at,
            updated_at=r.updated_at,
        ),
        meta=_meta(request),
    )


# --- Public Offers & Offer Moderation ---


@trust_router.get(
    "/towns/{town_slug}/offers", response_model=ApiResponse[list[PublicOfferResponse]]
)
async def list_public_offers(
    town_slug: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PublicOfferResponse]]:
    offers = await TrustEngagementService(session).list_public_offers(town_slug)
    return ApiResponse(data=offers, meta=_meta(request))


@trust_router.post("/moderation/offers/{offer_id}/decision")
async def moderate_offer(
    offer_id: UUID,
    body: OfferModerationRequest,
    request: Request,
    auth: AuthContext = Depends(
        require_roles(UserRoleType.MODERATOR, UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    offer = await TrustEngagementService(session).moderate_offer(
        offer_id=offer_id,
        moderator_id=auth.user.id,
        decision=body.decision,
        reason=body.reason,
    )
    return ApiResponse(
        data={"id": str(offer.id), "status": offer.status.value},
        meta=_meta(request),
    )


# --- Verification Evidence, Reports & Duplicate Detection ---


@trust_router.post(
    "/businesses/{business_id}/verification",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[VerificationRecordResponse],
)
async def upload_verification_evidence(
    request: Request,
    file: UploadFile = File(...),
    notes: str | None = Form(default=None),
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[VerificationRecordResponse]:
    storage_key, _mime, _size, _w, _h, _prov = await validate_and_store_business_image(
        business_id=access.business_id, file=file, settings=settings, is_private=True
    )
    rec = await TrustEngagementService(session).submit_verification_evidence(
        business_id=access.business_id,
        actor_id=access.auth.user.id,
        storage_key=storage_key,
        notes=notes,
    )
    return ApiResponse(
        data=VerificationRecordResponse(
            id=rec.id,
            business_id=rec.business_id,
            verification_method=rec.verification_method,
            status=rec.status,
            proof_storage_key=rec.proof_storage_key,
            notes=rec.notes,
            reviewed_at=rec.reviewed_at,
            created_at=rec.created_at,
        ),
        meta=_meta(request),
    )


@trust_router.post(
    "/moderation/verifications/{record_id}/decision",
    response_model=ApiResponse[VerificationRecordResponse],
)
async def decide_verification(
    record_id: UUID,
    body: VerificationDecisionRequest,
    request: Request,
    auth: AuthContext = Depends(
        require_roles(UserRoleType.MODERATOR, UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[VerificationRecordResponse]:
    rec = await TrustEngagementService(session).decide_verification(
        record_id=record_id,
        moderator_id=auth.user.id,
        decision=body.decision,
        notes=body.notes,
    )
    return ApiResponse(
        data=VerificationRecordResponse(
            id=rec.id,
            business_id=rec.business_id,
            verification_method=rec.verification_method,
            status=rec.status,
            proof_storage_key=rec.proof_storage_key,
            notes=rec.notes,
            reviewed_at=rec.reviewed_at,
            created_at=rec.created_at,
        ),
        meta=_meta(request),
    )


@trust_router.post(
    "/towns/{town_slug}/reports",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[ReportResponse],
)
async def submit_report(
    town_slug: str,
    body: ReportCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ReportResponse]:
    rep = await TrustEngagementService(session).create_report(
        town_slug=town_slug, reporter_user_id=None, payload=body
    )
    return ApiResponse(
        data=ReportResponse(
            id=rep.id,
            town_id=rep.town_id,
            target_type=rep.target_type,
            target_id=rep.target_id,
            business_id=rep.business_id,
            reason_code=rep.reason_code,
            description=rep.description,
            status=rep.status,
            created_at=rep.created_at,
        ),
        meta=_meta(request),
    )


@trust_router.post(
    "/moderation/reports/{report_id}/resolve",
    response_model=ApiResponse[ReportResponse],
)
async def resolve_report(
    report_id: UUID,
    body: ReportResolveRequest,
    request: Request,
    auth: AuthContext = Depends(
        require_roles(UserRoleType.MODERATOR, UserRoleType.ADMIN, UserRoleType.SUPER_ADMIN)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ReportResponse]:
    rep = await TrustEngagementService(session).resolve_report(
        report_id=report_id,
        moderator_id=auth.user.id,
        new_status=body.status,
        notes=body.notes,
    )
    return ApiResponse(
        data=ReportResponse(
            id=rep.id,
            town_id=rep.town_id,
            target_type=rep.target_type,
            target_id=rep.target_id,
            business_id=rep.business_id,
            reason_code=rep.reason_code,
            description=rep.description,
            status=rep.status,
            created_at=rep.created_at,
        ),
        meta=_meta(request),
    )


@trust_router.get(
    "/moderation/businesses/{business_id}/duplicates",
    response_model=ApiResponse[list[DuplicateCandidateResponse]],
)
async def check_duplicate_listings(
    business_id: UUID,
    request: Request,
    _auth: AuthContext = Depends(
        require_roles(
            UserRoleType.MODERATOR,
            UserRoleType.ADMIN,
            UserRoleType.SUPER_ADMIN,
            require_csrf=False,
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[DuplicateCandidateResponse]]:
    candidates = await TrustEngagementService(session).find_duplicate_candidates(business_id)
    return ApiResponse(data=candidates, meta=_meta(request))
