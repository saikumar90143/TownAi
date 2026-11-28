from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AnalyticsEventType(StrEnum):
    SEARCH_IMPRESSION = "search_impression"
    SPONSORED_IMPRESSION = "sponsored_impression"
    SPONSORED_CLICK = "sponsored_click"
    PROFILE_VIEW = "profile_view"
    CALL_CLICK = "call_click"
    WHATSAPP_CLICK = "whatsapp_click"
    WEBSITE_CLICK = "website_click"
    DIRECTIONS_CLICK = "directions_click"
    SHARE_CLICK = "share_click"
    OFFER_VIEW = "offer_view"
    OFFER_CLICK = "offer_click"
    SUBSCRIPTION_CONVERSION = "subscription_conversion"


class AnalyticsEvent(Base):
    """Append-only anonymized resident engagement events."""

    __tablename__ = "analytics_events"
    __table_args__ = (
        Index("ix_analytics_events_town_business_time", "town_id", "business_id", "occurred_at"),
        Index("ix_analytics_events_business_type_time", "business_id", "event_type", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    town_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("towns.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[AnalyticsEventType] = mapped_column(
        Enum(
            AnalyticsEventType,
            name="analytics_event_type",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    locale: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    session_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    campaign_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("sponsored_campaigns.id", ondelete="SET NULL"),
        nullable=True,
    )
    placement_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("campaign_placements.id", ondelete="SET NULL"),
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
