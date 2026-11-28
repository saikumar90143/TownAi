from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.modules.identity.dependencies import BusinessAccessContext, require_business_access
from app.modules.listings.models import MembershipRole
from app.modules.monetization.provider import PaymentProvider, build_payment_provider
from app.modules.monetization.schemas import (
    CampaignCreateRequest,
    CampaignEventRequest,
    CampaignResponse,
    CheckoutRequest,
    CheckoutResponse,
    EntitlementsResponse,
    InvoiceResponse,
    PlanComparisonItem,
    WebhookProcessResponse,
)
from app.modules.monetization.service import MonetizationService
from app.shared.schemas import ApiResponse, ResponseMeta

monetization_router = APIRouter(tags=["Monetization & Billing"])


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


def get_payment_provider(settings: Settings = Depends(get_settings)) -> PaymentProvider:
    return build_payment_provider(settings)


@monetization_router.get(
    "/monetization/plans", response_model=ApiResponse[list[PlanComparisonItem]]
)
async def list_plans(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[list[PlanComparisonItem]]:
    plans = await MonetizationService(session, provider).list_plans()
    return ApiResponse(data=plans, meta=_meta(request))


@monetization_router.post(
    "/businesses/{business_id}/subscriptions/checkout",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[CheckoutResponse],
)
async def create_subscription_checkout(
    body: CheckoutRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[CheckoutResponse]:
    res = await MonetizationService(session, provider).create_checkout(
        business_id=access.business_id,
        actor_user_id=access.auth.user.id,
        plan_code=body.plan_code,
        auto_renew=body.auto_renew,
    )
    return ApiResponse(data=res, meta=_meta(request))


@monetization_router.post(
    "/businesses/{business_id}/subscriptions/{subscription_id}/cancel",
)
async def cancel_subscription(
    subscription_id: UUID,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[dict[str, str]]:
    sub = await MonetizationService(session, provider).cancel_subscription(
        business_id=access.business_id,
        subscription_id=subscription_id,
        actor_user_id=access.auth.user.id,
    )
    return ApiResponse(
        data={"subscription_id": str(sub.id), "status": sub.status.value}, meta=_meta(request)
    )


@monetization_router.get(
    "/businesses/{business_id}/entitlements",
    response_model=ApiResponse[EntitlementsResponse],
)
async def get_business_entitlements(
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
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[EntitlementsResponse]:
    ent = await MonetizationService(session, provider).get_entitlements(access.business_id)
    return ApiResponse(data=ent, meta=_meta(request))


@monetization_router.get(
    "/businesses/{business_id}/invoices",
    response_model=ApiResponse[list[InvoiceResponse]],
)
async def list_business_invoices(
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=False)
    ),
    session: AsyncSession = Depends(get_db_session),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[list[InvoiceResponse]]:
    invoices = await MonetizationService(session, provider).list_invoices(access.business_id)
    return ApiResponse(data=invoices, meta=_meta(request))


@monetization_router.post(
    "/monetization/webhooks/{provider_name}",
    response_model=ApiResponse[WebhookProcessResponse],
)
async def handle_payment_webhook(
    provider_name: str,
    request: Request,
    x_webhook_signature: str = Header(default=""),
    session: AsyncSession = Depends(get_db_session),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[WebhookProcessResponse]:
    raw_body = await request.body()
    res = await MonetizationService(session, provider).process_webhook(
        provider_name=provider_name,
        raw_body=raw_body,
        signature=x_webhook_signature,
    )
    return ApiResponse(data=res, meta=_meta(request))


@monetization_router.post(
    "/businesses/{business_id}/campaigns",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[CampaignResponse],
)
async def create_sponsored_campaign(
    body: CampaignCreateRequest,
    request: Request,
    access: BusinessAccessContext = Depends(
        require_business_access(MembershipRole.OWNER, MembershipRole.MANAGER, require_csrf=True)
    ),
    session: AsyncSession = Depends(get_db_session),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[CampaignResponse]:
    camp = await MonetizationService(session, provider).create_campaign(
        business_id=access.business_id,
        actor_user_id=access.auth.user.id,
        payload=body,
    )
    return ApiResponse(data=camp, meta=_meta(request))


@monetization_router.get(
    "/businesses/{business_id}/campaigns",
    response_model=ApiResponse[list[CampaignResponse]],
)
async def list_sponsored_campaigns(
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
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[list[CampaignResponse]]:
    camps = await MonetizationService(session, provider).list_campaigns(access.business_id)
    return ApiResponse(data=camps, meta=_meta(request))


@monetization_router.post(
    "/campaigns/{campaign_id}/events",
    response_model=ApiResponse[CampaignResponse],
)
async def record_campaign_event(
    campaign_id: UUID,
    body: CampaignEventRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ApiResponse[CampaignResponse]:
    camp = await MonetizationService(session, provider).record_campaign_event(
        campaign_id, body.event_type
    )
    return ApiResponse(data=camp, meta=_meta(request))
