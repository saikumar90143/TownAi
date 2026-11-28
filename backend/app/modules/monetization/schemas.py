from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.modules.monetization.models import (
    CampaignPlacementType,
    CampaignStatus,
    InvoiceStatus,
    SubscriptionStatus,
)


class PlanComparisonItem(BaseModel):
    id: UUID
    code: str
    name_en: str
    name_te: str | None = None
    duration_days: int
    base_price_paise: int
    currency_code: str
    features: dict[str, Any] = Field(default_factory=dict)


class CheckoutRequest(BaseModel):
    plan_code: str = Field(min_length=2, max_length=64)
    auto_renew: bool = False


class CheckoutResponse(BaseModel):
    subscription_id: UUID
    payment_id: UUID | None = None
    invoice_id: UUID
    invoice_number: str
    provider: str
    provider_order_id: str | None = None
    amount_paise: int
    currency_code: str
    subscription_status: SubscriptionStatus


class EntitlementsResponse(BaseModel):
    plan_code: str
    subscription_status: str
    ends_at: datetime | None = None
    max_photos: int
    max_active_offers: int
    sponsored_slots: int
    analytics_access: bool


class InvoiceResponse(BaseModel):
    id: UUID
    invoice_number: str
    subscription_id: UUID
    amount_paise: int
    currency_code: str
    status: InvoiceStatus
    issued_at: datetime
    paid_at: datetime | None = None


class WebhookProcessResponse(BaseModel):
    event_id: str
    duplicate: bool
    processed: bool


class CampaignCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    placement_type: CampaignPlacementType = CampaignPlacementType.SEARCH_TOP
    category_id: UUID | None = None
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def validate_dates(self) -> "CampaignCreateRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class CampaignResponse(BaseModel):
    id: UUID
    business_id: UUID
    category_id: UUID | None = None
    placement_type: CampaignPlacementType
    title: str
    status: CampaignStatus
    starts_at: datetime
    ends_at: datetime
    impressions: int
    clicks: int
    ctr_percent: float


class CampaignEventRequest(BaseModel):
    event_type: Literal["impression", "click"]
