from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.engagement.models import AnalyticsEventType

# Publicly ingestible event types (subscription_conversion is server-side only)
PublicAnalyticsEventType = Literal[
    "search_impression",
    "sponsored_impression",
    "sponsored_click",
    "profile_view",
    "call_click",
    "whatsapp_click",
    "website_click",
    "directions_click",
    "share_click",
    "offer_view",
    "offer_click",
]


class AnalyticsEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_id: UUID
    event_type: PublicAnalyticsEventType
    locale: str = Field(default="en", min_length=2, max_length=8)
    campaign_id: UUID | None = None
    placement_id: UUID | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnalyticsBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[AnalyticsEventIn] = Field(min_length=1, max_length=25)


class AnalyticsIngestResponse(BaseModel):
    accepted: int
    dropped: int


class BusinessFunnelSummary(BaseModel):
    business_id: UUID
    days: int
    search_impressions: int
    sponsored_impressions: int = 0
    sponsored_clicks: int = 0
    profile_views: int
    call_clicks: int
    whatsapp_clicks: int
    website_clicks: int = 0
    directions_clicks: int
    share_clicks: int
    offer_views: int
    offer_clicks: int
    subscription_conversions: int
    total_events: int


class WebVitalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: Literal["LCP", "INP", "CLS", "FCP", "TTFB"]
    value: float = Field(ge=0, le=60000)
    path: str | None = Field(default=None, max_length=200)


class WebVitalAck(BaseModel):
    recorded: bool


EVENT_TYPE_TO_FIELD: dict[AnalyticsEventType, str] = {
    AnalyticsEventType.SEARCH_IMPRESSION: "search_impressions",
    AnalyticsEventType.SPONSORED_IMPRESSION: "sponsored_impressions",
    AnalyticsEventType.SPONSORED_CLICK: "sponsored_clicks",
    AnalyticsEventType.PROFILE_VIEW: "profile_views",
    AnalyticsEventType.CALL_CLICK: "call_clicks",
    AnalyticsEventType.WHATSAPP_CLICK: "whatsapp_clicks",
    AnalyticsEventType.WEBSITE_CLICK: "website_clicks",
    AnalyticsEventType.DIRECTIONS_CLICK: "directions_clicks",
    AnalyticsEventType.SHARE_CLICK: "share_clicks",
    AnalyticsEventType.OFFER_VIEW: "offer_views",
    AnalyticsEventType.OFFER_CLICK: "offer_clicks",
    AnalyticsEventType.SUBSCRIPTION_CONVERSION: "subscription_conversions",
}
