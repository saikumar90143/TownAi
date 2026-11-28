import hashlib
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.engagement.models import AnalyticsEvent, AnalyticsEventType
from app.modules.engagement.schemas import (
    EVENT_TYPE_TO_FIELD,
    AnalyticsEventIn,
    AnalyticsIngestResponse,
    BusinessFunnelSummary,
)
from app.modules.listings.models import Business, BusinessStatus


def hash_session_fingerprint(raw: str | None) -> str | None:
    if not raw:
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


class AnalyticsService:
    """Anonymized resident engagement ingestion and merchant funnel aggregation."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ingest_batch(
        self,
        events: list[AnalyticsEventIn],
        *,
        session_fingerprint: str | None = None,
    ) -> AnalyticsIngestResponse:
        business_ids = {e.business_id for e in events}
        rows = (
            await self.session.execute(
                select(Business.id, Business.town_id).where(
                    Business.id.in_(business_ids),
                    Business.status == BusinessStatus.PUBLISHED,
                    Business.deleted_at.is_(None),
                )
            )
        ).all()
        town_by_business = {bid: tid for bid, tid in rows}

        session_hash = hash_session_fingerprint(session_fingerprint)
        seen_in_batch: set[tuple[UUID, str, UUID | None]] = set()
        accepted = 0
        dropped = 0
        for item in events:
            town_id = town_by_business.get(item.business_id)
            if town_id is None:
                dropped += 1
                continue
            dedup_key = (item.business_id, item.event_type, item.placement_id)
            if dedup_key in seen_in_batch:
                dropped += 1
                continue
            seen_in_batch.add(dedup_key)
            # Keep metadata bounded and free of unexpected large blobs
            safe_meta = {str(k)[:32]: str(v)[:120] for k, v in list(item.metadata.items())[:8]}
            self.session.add(
                AnalyticsEvent(
                    town_id=town_id,
                    business_id=item.business_id,
                    event_type=AnalyticsEventType(item.event_type),
                    locale=item.locale[:8],
                    session_hash=session_hash,
                    campaign_id=item.campaign_id,
                    placement_id=item.placement_id,
                    metadata_json=safe_meta,
                )
            )
            accepted += 1

        if accepted:
            await self.session.flush()
        return AnalyticsIngestResponse(accepted=accepted, dropped=dropped)

    async def get_business_funnel(
        self, business_id: UUID, *, days: int = 30
    ) -> BusinessFunnelSummary:
        since = datetime.now(UTC) - timedelta(days=days)
        rows = (
            await self.session.execute(
                select(AnalyticsEvent.event_type, func.count(AnalyticsEvent.id))
                .where(
                    AnalyticsEvent.business_id == business_id,
                    AnalyticsEvent.occurred_at >= since,
                )
                .group_by(AnalyticsEvent.event_type)
            )
        ).all()

        counts: dict[str, int] = {field: 0 for field in EVENT_TYPE_TO_FIELD.values()}
        total = 0
        for event_type, cnt in rows:
            n = int(cnt)
            total += n
            field = EVENT_TYPE_TO_FIELD.get(event_type)
            if field is not None:
                counts[field] = n

        return BusinessFunnelSummary(
            business_id=business_id,
            days=days,
            total_events=total,
            **counts,
        )
