from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.metrics import metrics_registry
from app.modules.engagement.schemas import (
    AnalyticsBatchIn,
    AnalyticsEventIn,
    AnalyticsIngestResponse,
    BusinessFunnelSummary,
    WebVitalAck,
    WebVitalIn,
)
from app.modules.engagement.service import AnalyticsService
from app.modules.identity.dependencies import BusinessAccessContext, require_business_access
from app.modules.listings.models import MembershipRole
from app.shared.schemas import ApiResponse, ResponseMeta

analytics_router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _meta(request: Request) -> ResponseMeta:
    return ResponseMeta(request_id=getattr(request.state, "request_id", None))


@analytics_router.post(
    "/events",
    response_model=ApiResponse[AnalyticsIngestResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_analytics_events(
    body: AnalyticsBatchIn | AnalyticsEventIn,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AnalyticsIngestResponse]:
    """Ingest anonymized resident engagement events (single or batch up to 25)."""
    response.headers["Cache-Control"] = "no-store"
    events = body.events if isinstance(body, AnalyticsBatchIn) else [body]
    fingerprint = (
        request.headers.get("User-Agent", "")
        + "|"
        + (request.client.host if request.client else "")
    )
    data = await AnalyticsService(session).ingest_batch(events, session_fingerprint=fingerprint)
    return ApiResponse(data=data, meta=_meta(request))


@analytics_router.post(
    "/web-vitals",
    response_model=ApiResponse[WebVitalAck],
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_web_vital(
    body: WebVitalIn,
    request: Request,
    response: Response,
) -> ApiResponse[WebVitalAck]:
    """Record an anonymized Core Web Vital sample (LCP, INP, CLS, FCP, TTFB)."""
    response.headers["Cache-Control"] = "no-store"
    metrics_registry.record_web_vital(body.metric, body.value)
    return ApiResponse(data=WebVitalAck(recorded=True), meta=_meta(request))


@analytics_router.get(
    "/businesses/{business_id}/summary",
    response_model=ApiResponse[BusinessFunnelSummary],
)
async def get_business_analytics_summary(
    business_id: UUID,
    request: Request,
    response: Response,
    days: int = Query(default=30, ge=1, le=365),
    _ctx: BusinessAccessContext = Depends(
        require_business_access(
            MembershipRole.OWNER, MembershipRole.MANAGER, MembershipRole.STAFF, require_csrf=False
        )
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[BusinessFunnelSummary]:
    """Authorized merchant/admin funnel analytics for a business."""
    response.headers["Cache-Control"] = "no-store"
    data = await AnalyticsService(session).get_business_funnel(business_id, days=days)
    return ApiResponse(data=data, meta=_meta(request))
