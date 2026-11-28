from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.catalog.models import Category
from app.modules.engagement.models import AnalyticsEvent, AnalyticsEventType
from app.modules.listings.models import Business, BusinessCategory, BusinessStatus
from app.modules.moderation.models import AuditLog
from app.modules.monetization.models import (
    SENTINEL_SUBCATEGORY_UUID,
    CampaignPlacement,
    CampaignPlacementType,
    CampaignStatus,
    Payment,
    PaymentStatus,
    PlacementStatus,
    SponsoredCampaign,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.modules.towns.models import Town

# --- Pydantic Schemas for Admin Sponsored Placement Management ---

SlotDisplayStatus = Literal[
    "available",
    "occupied",
    "pending_approval",
    "active",
    "paused",
    "expired",
    "payment_pending",
]


class PlacementAssignRequest(BaseModel):
    town_id: UUID
    category_id: UUID
    subcategory_id: UUID | None = None
    business_id: UUID
    position: int = Field(ge=1, le=5)
    title: str = Field(min_length=3, max_length=160)
    starts_at: datetime
    ends_at: datetime
    activate_immediately: bool = True
    replace_existing: bool = False
    allow_parent_fallback: bool = False
    payment_id: UUID | None = None
    subscription_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_dates(self) -> "PlacementAssignRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class PlacementUpdateRequest(BaseModel):
    status: PlacementStatus | None = None
    position: int | None = Field(default=None, ge=1, le=5)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    allow_parent_fallback: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=500)


class PlacementSlotDTO(BaseModel):
    position: int
    slot_status: SlotDisplayStatus
    placement_id: UUID | None = None
    campaign_id: UUID | None = None
    business_id: UUID | None = None
    business_name: str | None = None
    campaign_title: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    impressions: int = 0
    clicks: int = 0
    profile_views: int = 0
    contact_clicks: int = 0
    allow_parent_fallback: bool = False


class PositionBoardResponse(BaseModel):
    town_id: UUID
    town_timezone: str
    category_id: UUID
    subcategory_id: UUID | None = None
    evaluated_at: datetime
    slots: list[PlacementSlotDTO]


class EligibleBusinessDTO(BaseModel):
    business_id: UUID
    name_en: str
    name_te: str | None = None
    is_verified: bool
    subscription_tier: str
    subscription_status: str
    payment_confirmed: bool
    eligible_for_sponsored: bool
    priority_rank: int
    has_active_placement_in_scope: bool


class PlacementRecordDTO(BaseModel):
    id: UUID
    campaign_id: UUID
    business_id: UUID
    town_id: UUID
    category_id: UUID
    subcategory_id: UUID | None = None
    position: int
    starts_at: datetime
    ends_at: datetime
    status: PlacementStatus
    approved_by: UUID | None = None
    created_at: datetime
    updated_at: datetime


class CampaignHistoryResponse(BaseModel):
    campaign_id: UUID
    title: str
    business_id: UUID
    town_id: UUID
    category_id: UUID | None = None
    subcategory_id: UUID | None = None
    status: CampaignStatus
    starts_at: datetime
    ends_at: datetime
    impressions: int
    clicks: int
    profile_views: int
    call_clicks: int
    whatsapp_clicks: int
    website_clicks: int
    placements: list[PlacementRecordDTO]
    audit_logs: list[dict[str, Any]]


class SponsoredPlacementService:
    """Category-based sponsored search priority (positions 1-5) with eligibility & locking."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _acquire_scope_lock(
        self, town_id: UUID, category_id: UUID, subcategory_id: UUID | None
    ) -> None:
        """Transaction-scoped PostgreSQL advisory lock to serialize concurrent slot assignments."""
        scope_key = (
            f"sponsored:{town_id}:{category_id}:{subcategory_id or SENTINEL_SUBCATEGORY_UUID}"
        )
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:scope_key))"),
            {"scope_key": scope_key},
        )

    async def _audit(
        self,
        *,
        actor_id: UUID,
        town_id: UUID,
        action: str,
        entity_type: str,
        entity_id: UUID,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                town_id=town_id,
                actor_user_id=actor_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                before_state=before_state,
                after_state=after_state,
                reason=reason,
            )
        )
        await self.session.flush()

    async def _resolve_payment_eligibility(
        self,
        *,
        business_id: UUID,
        payment_id: UUID | None = None,
        subscription_id: UUID | None = None,
        now: datetime | None = None,
    ) -> tuple[bool, UUID | None, UUID | None, str, int]:
        """Return (is_eligible, resolved_sub_id, resolved_payment_id, tier_label, priority_rank)."""
        ts = now or datetime.now(UTC)

        # 1. Explicit captured payment check
        if payment_id is not None:
            payment = await self.session.get(Payment, payment_id)
            if payment is not None and payment.status == PaymentStatus.CAPTURED:
                sub = await self.session.get(Subscription, payment.subscription_id)
                if sub is not None and sub.business_id == business_id:
                    return True, sub.id, payment.id, "Paid Campaign", 2

        # 2. Active subscription with sponsored eligibility entitlement
        sub_stmt = (
            select(Subscription, SubscriptionPlan)
            .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
            .where(
                Subscription.business_id == business_id,
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.starts_at <= ts,
                Subscription.ends_at > ts,
            )
            .order_by(SubscriptionPlan.base_price_paise.desc())
        )
        if subscription_id is not None:
            sub_stmt = sub_stmt.where(Subscription.id == subscription_id)

        row = (await self.session.execute(sub_stmt.limit(1))).first()
        if row is not None:
            sub, plan = row
            features = plan.features or {}
            is_entitled = bool(
                features.get("sponsored_eligible")
                or features.get("priority_listing")
                or int(features.get("max_campaigns", 0)) > 0
            )
            # Also confirm a captured payment exists for paid plans (base_price_paise > 0)
            has_payment = True
            resolved_pay_id: UUID | None = None
            if plan.base_price_paise > 0:
                pay = (
                    await self.session.execute(
                        select(Payment)
                        .where(
                            Payment.subscription_id == sub.id,
                            Payment.status == PaymentStatus.CAPTURED,
                        )
                        .order_by(Payment.paid_at.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                has_payment = pay is not None
                resolved_pay_id = pay.id if pay else None

            priority_rank = int(features.get("sponsored_priority_rank", 0))
            if priority_rank == 0:
                code_l = plan.code.lower()
                if "premium" in code_l or "pro" in code_l:
                    priority_rank = 3
                elif "growth" in code_l or "standard" in code_l:
                    priority_rank = 2
                else:
                    priority_rank = 1

            return (
                bool(is_entitled and has_payment),
                sub.id,
                resolved_pay_id,
                plan.name_en,
                priority_rank,
            )

        return False, None, None, "Free", 0

    async def validate_eligibility(
        self,
        *,
        town_id: UUID,
        category_id: UUID,
        subcategory_id: UUID | None,
        business_id: UUID,
        payment_id: UUID | None = None,
        subscription_id: UUID | None = None,
        require_payment: bool = True,
    ) -> tuple[Business, UUID | None, UUID | None]:
        """Enforce all business, town, category, and payment eligibility rules server-side."""
        town = await self.session.get(Town, town_id)
        if town is None or not town.is_active:
            raise AppError(
                code="NOT_FOUND",
                message="Town not found or inactive.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        cat = await self.session.get(Category, category_id)
        if cat is None or not cat.is_active:
            raise AppError(
                code="NOT_FOUND",
                message="Target category not found or inactive.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        if subcategory_id is not None:
            subcat = await self.session.get(Category, subcategory_id)
            if subcat is None or not subcat.is_active or subcat.parent_id != category_id:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="Subcategory must be an active child of the selected category.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        biz = await self.session.get(Business, business_id)
        if biz is None or biz.deleted_at is not None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if biz.town_id != town_id:
            raise AppError(
                code="CROSS_TOWN_FORBIDDEN",
                message="Business does not belong to the selected town.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if biz.status != BusinessStatus.PUBLISHED:
            raise AppError(
                code="BUSINESS_NOT_ELIGIBLE",
                message=(
                    "Only published businesses can be sponsored "
                    f"(current status: '{biz.status.value}')."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        # Verify business belongs to targeted category/subcategory
        biz_cat_ids = set(
            (
                await self.session.execute(
                    select(BusinessCategory.category_id).where(
                        BusinessCategory.business_id == biz.id
                    )
                )
            )
            .scalars()
            .all()
        )
        if subcategory_id is not None:
            if subcategory_id not in biz_cat_ids:
                raise AppError(
                    code="CATEGORY_MISMATCH",
                    message="Business does not belong to the targeted subcategory.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        else:
            # Business must belong to category_id or one of its active child subcategories
            child_ids = set(
                (
                    await self.session.execute(
                        select(Category.id).where(
                            Category.parent_id == category_id, Category.is_active.is_(True)
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not (biz_cat_ids & ({category_id} | child_ids)):
                raise AppError(
                    code="CATEGORY_MISMATCH",
                    message="Business does not belong to the targeted category.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        (
            eligible,
            resolved_sub_id,
            resolved_pay_id,
            _tier,
            _prio,
        ) = await self._resolve_payment_eligibility(
            business_id=biz.id,
            payment_id=payment_id,
            subscription_id=subscription_id,
        )
        if require_payment and not eligible:
            raise AppError(
                code="PAYMENT_OR_PLAN_REQUIRED",
                message=(
                    "Business does not have confirmed payment or an active eligible subscription "
                    "for sponsored placement."
                ),
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
            )
        return biz, resolved_sub_id, resolved_pay_id

    async def assign_placement(
        self, *, actor_id: UUID, payload: PlacementAssignRequest
    ) -> PlacementRecordDTO:
        scope_sub = payload.subcategory_id or SENTINEL_SUBCATEGORY_UUID
        await self._acquire_scope_lock(payload.town_id, payload.category_id, payload.subcategory_id)

        biz, resolved_sub_id, resolved_pay_id = await self.validate_eligibility(
            town_id=payload.town_id,
            category_id=payload.category_id,
            subcategory_id=payload.subcategory_id,
            business_id=payload.business_id,
            payment_id=payload.payment_id,
            subscription_id=payload.subscription_id,
            require_payment=payload.activate_immediately,
        )

        # Check overlapping active placements in this position
        overlap_slot = list(
            (
                await self.session.execute(
                    select(CampaignPlacement).where(
                        CampaignPlacement.town_id == payload.town_id,
                        CampaignPlacement.category_id == payload.category_id,
                        CampaignPlacement.scope_subcategory_id == scope_sub,
                        CampaignPlacement.position == payload.position,
                        CampaignPlacement.status == PlacementStatus.ACTIVE,
                        CampaignPlacement.starts_at < payload.ends_at,
                        CampaignPlacement.ends_at > payload.starts_at,
                    )
                )
            )
            .scalars()
            .all()
        )
        if payload.activate_immediately and overlap_slot:
            if not payload.replace_existing:
                raise AppError(
                    code="PLACEMENT_SLOT_CONFLICT",
                    message=(
                        f"Position {payload.position} is already occupied during the requested "
                        "date range. Set replace_existing=true to override."
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                )
            for existing in overlap_slot:
                before = {"status": existing.status.value, "position": existing.position}
                existing.status = PlacementStatus.CANCELLED
                await self._audit(
                    actor_id=actor_id,
                    town_id=payload.town_id,
                    action="sponsored.placement_replaced",
                    entity_type="campaign_placement",
                    entity_id=existing.id,
                    before_state=before,
                    after_state={"status": PlacementStatus.CANCELLED.value},
                    reason=f"Replaced by business {biz.id} in position {payload.position}",
                )
            await self.session.flush()

        # Prevent duplicate active placement for the same business in the same scope
        if payload.activate_immediately:
            dup_biz = (
                await self.session.execute(
                    select(CampaignPlacement.id).where(
                        CampaignPlacement.town_id == payload.town_id,
                        CampaignPlacement.category_id == payload.category_id,
                        CampaignPlacement.scope_subcategory_id == scope_sub,
                        CampaignPlacement.business_id == biz.id,
                        CampaignPlacement.status == PlacementStatus.ACTIVE,
                        CampaignPlacement.starts_at < payload.ends_at,
                        CampaignPlacement.ends_at > payload.starts_at,
                    )
                )
            ).scalar_one_or_none()
            if dup_biz is not None:
                raise AppError(
                    code="DUPLICATE_BUSINESS_PLACEMENT",
                    message=(
                        "Business already holds an active sponsored position in this "
                        "category scope during this window."
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                )

        now = datetime.now(UTC)
        camp_status = (
            CampaignStatus.ACTIVE
            if payload.activate_immediately
            else (
                CampaignStatus.PENDING_APPROVAL
                if resolved_sub_id or resolved_pay_id
                else CampaignStatus.PAYMENT_PENDING
            )
        )
        place_status = (
            PlacementStatus.ACTIVE
            if payload.activate_immediately
            else PlacementStatus.PENDING_APPROVAL
        )

        campaign = SponsoredCampaign(
            town_id=payload.town_id,
            business_id=biz.id,
            category_id=payload.category_id,
            subcategory_id=payload.subcategory_id,
            subscription_id=resolved_sub_id,
            payment_id=resolved_pay_id,
            allow_parent_fallback=payload.allow_parent_fallback,
            placement_type=CampaignPlacementType.CATEGORY_TOP,
            title=payload.title.strip(),
            status=camp_status,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            approved_by_user_id=actor_id if payload.activate_immediately else None,
            approved_at=now if payload.activate_immediately else None,
            notes=payload.notes,
        )
        self.session.add(campaign)
        await self.session.flush()

        placement = CampaignPlacement(
            campaign_id=campaign.id,
            business_id=biz.id,
            town_id=payload.town_id,
            category_id=payload.category_id,
            subcategory_id=payload.subcategory_id,
            scope_subcategory_id=scope_sub,
            position=payload.position,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
            status=place_status,
            approved_by=actor_id if payload.activate_immediately else None,
        )
        self.session.add(placement)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise AppError(
                code="PLACEMENT_SLOT_CONFLICT",
                message="Conflicting active sponsored placement for this slot or business.",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc

        await self._audit(
            actor_id=actor_id,
            town_id=payload.town_id,
            action="sponsored.placement_assigned",
            entity_type="campaign_placement",
            entity_id=placement.id,
            after_state={
                "campaign_id": str(campaign.id),
                "business_id": str(biz.id),
                "category_id": str(payload.category_id),
                "subcategory_id": str(payload.subcategory_id) if payload.subcategory_id else None,
                "position": placement.position,
                "status": placement.status.value,
                "starts_at": placement.starts_at.isoformat(),
                "ends_at": placement.ends_at.isoformat(),
            },
            reason=payload.notes,
        )
        await self.session.refresh(placement)
        return self._to_dto(placement)

    async def update_placement(
        self, *, placement_id: UUID, actor_id: UUID, payload: PlacementUpdateRequest
    ) -> PlacementRecordDTO:
        placement = await self.session.get(CampaignPlacement, placement_id)
        if placement is None:
            raise AppError(
                code="NOT_FOUND",
                message="Sponsored placement not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        await self._acquire_scope_lock(
            placement.town_id, placement.category_id, placement.subcategory_id
        )
        campaign = await self.session.get(SponsoredCampaign, placement.campaign_id)
        before = {
            "status": placement.status.value,
            "position": placement.position,
            "starts_at": placement.starts_at.isoformat(),
            "ends_at": placement.ends_at.isoformat(),
        }

        new_starts = payload.starts_at or placement.starts_at
        new_ends = payload.ends_at or placement.ends_at
        if new_ends <= new_starts:
            raise AppError(
                code="VALIDATION_ERROR",
                message="ends_at must be after starts_at.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        new_status = payload.status or placement.status
        new_position = payload.position or placement.position

        if new_status == PlacementStatus.ACTIVE:
            await self.validate_eligibility(
                town_id=placement.town_id,
                category_id=placement.category_id,
                subcategory_id=placement.subcategory_id,
                business_id=placement.business_id,
                payment_id=campaign.payment_id if campaign else None,
                subscription_id=campaign.subscription_id if campaign else None,
                require_payment=True,
            )
            placement.approved_by = actor_id

        placement.starts_at = new_starts
        placement.ends_at = new_ends
        placement.position = new_position
        placement.status = new_status

        if campaign is not None:
            campaign.starts_at = new_starts
            campaign.ends_at = new_ends
            if payload.allow_parent_fallback is not None:
                campaign.allow_parent_fallback = payload.allow_parent_fallback
            if payload.notes is not None:
                campaign.notes = payload.notes
            if new_status == PlacementStatus.ACTIVE:
                campaign.status = CampaignStatus.ACTIVE
                campaign.approved_by_user_id = actor_id
                campaign.approved_at = datetime.now(UTC)
            elif new_status == PlacementStatus.PAUSED:
                campaign.status = CampaignStatus.PAUSED
            elif new_status == PlacementStatus.CANCELLED:
                campaign.status = CampaignStatus.CANCELLED
                campaign.cancelled_at = datetime.now(UTC)
            elif new_status == PlacementStatus.EXPIRED:
                campaign.status = CampaignStatus.EXPIRED

        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise AppError(
                code="PLACEMENT_SLOT_CONFLICT",
                message="Update conflicts with another active placement in this position or scope.",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc

        await self._audit(
            actor_id=actor_id,
            town_id=placement.town_id,
            action="sponsored.placement_updated",
            entity_type="campaign_placement",
            entity_id=placement.id,
            before_state=before,
            after_state={
                "status": placement.status.value,
                "position": placement.position,
                "starts_at": placement.starts_at.isoformat(),
                "ends_at": placement.ends_at.isoformat(),
            },
            reason=payload.reason or payload.notes,
        )
        await self.session.refresh(placement)
        return self._to_dto(placement)

    async def get_position_board(
        self,
        *,
        town_id: UUID,
        category_id: UUID,
        subcategory_id: UUID | None = None,
        at: datetime | None = None,
    ) -> PositionBoardResponse:
        town = await self.session.get(Town, town_id)
        if town is None:
            raise AppError(
                code="NOT_FOUND", message="Town not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        ts = at or datetime.now(UTC)
        scope_sub = subcategory_id or SENTINEL_SUBCATEGORY_UUID

        rows = (
            await self.session.execute(
                select(CampaignPlacement, SponsoredCampaign, Business)
                .join(SponsoredCampaign, SponsoredCampaign.id == CampaignPlacement.campaign_id)
                .join(Business, Business.id == CampaignPlacement.business_id)
                .where(
                    CampaignPlacement.town_id == town_id,
                    CampaignPlacement.category_id == category_id,
                    CampaignPlacement.scope_subcategory_id == scope_sub,
                    CampaignPlacement.status.in_(
                        [
                            PlacementStatus.ACTIVE,
                            PlacementStatus.PAUSED,
                            PlacementStatus.PENDING_APPROVAL,
                        ]
                    ),
                    CampaignPlacement.ends_at > ts,
                )
                .order_by(CampaignPlacement.position.asc(), CampaignPlacement.created_at.desc())
            )
        ).all()

        by_pos: dict[int, tuple[CampaignPlacement, SponsoredCampaign, Business]] = {}
        for pl, camp, biz in rows:
            if pl.position not in by_pos or pl.status == PlacementStatus.ACTIVE:
                by_pos[pl.position] = (pl, camp, biz)

        slots: list[PlacementSlotDTO] = []
        for pos in range(1, 6):
            entry = by_pos.get(pos)
            if entry is None:
                slots.append(PlacementSlotDTO(position=pos, slot_status="available"))
                continue
            pl, camp, biz = entry
            if pl.status == PlacementStatus.ACTIVE and pl.starts_at <= ts < pl.ends_at:
                slot_status: SlotDisplayStatus = "active"
            elif pl.status == PlacementStatus.PAUSED:
                slot_status = "paused"
            elif camp.status == CampaignStatus.PAYMENT_PENDING:
                slot_status = "payment_pending"
            elif pl.status == PlacementStatus.PENDING_APPROVAL:
                slot_status = "pending_approval"
            elif pl.ends_at <= ts:
                slot_status = "expired"
            else:
                slot_status = "occupied"

            # Aggregate engagement counts for this business/campaign
            ev_rows = (
                await self.session.execute(
                    select(AnalyticsEvent.event_type, func.count())
                    .where(
                        AnalyticsEvent.business_id == biz.id,
                        or_(
                            AnalyticsEvent.campaign_id == camp.id,
                            AnalyticsEvent.occurred_at >= pl.starts_at,
                        ),
                    )
                    .group_by(AnalyticsEvent.event_type)
                )
            ).all()
            ev_map = {r[0]: int(r[1]) for r in ev_rows}
            contact_clicks = (
                ev_map.get(AnalyticsEventType.CALL_CLICK, 0)
                + ev_map.get(AnalyticsEventType.WHATSAPP_CLICK, 0)
                + ev_map.get(AnalyticsEventType.WEBSITE_CLICK, 0)
            )
            slots.append(
                PlacementSlotDTO(
                    position=pos,
                    slot_status=slot_status,
                    placement_id=pl.id,
                    campaign_id=camp.id,
                    business_id=biz.id,
                    business_name=biz.name_en,
                    campaign_title=camp.title,
                    starts_at=pl.starts_at,
                    ends_at=pl.ends_at,
                    impressions=camp.impressions
                    + ev_map.get(AnalyticsEventType.SPONSORED_IMPRESSION, 0),
                    clicks=camp.clicks + ev_map.get(AnalyticsEventType.SPONSORED_CLICK, 0),
                    profile_views=ev_map.get(AnalyticsEventType.PROFILE_VIEW, 0),
                    contact_clicks=contact_clicks,
                    allow_parent_fallback=camp.allow_parent_fallback,
                )
            )

        return PositionBoardResponse(
            town_id=town_id,
            town_timezone=town.timezone,
            category_id=category_id,
            subcategory_id=subcategory_id,
            evaluated_at=ts,
            slots=slots,
        )

    async def list_eligible_businesses(
        self,
        *,
        town_id: UUID,
        category_id: UUID,
        subcategory_id: UUID | None = None,
        q: str | None = None,
    ) -> list[EligibleBusinessDTO]:
        now = datetime.now(UTC)
        scope_sub = subcategory_id or SENTINEL_SUBCATEGORY_UUID

        target_cat_ids = [subcategory_id] if subcategory_id is not None else [category_id]
        if subcategory_id is None:
            child_ids = list(
                (
                    await self.session.execute(
                        select(Category.id).where(
                            Category.parent_id == category_id, Category.is_active.is_(True)
                        )
                    )
                )
                .scalars()
                .all()
            )
            target_cat_ids.extend(child_ids)

        stmt = (
            select(Business)
            .join(BusinessCategory, BusinessCategory.business_id == Business.id)
            .where(
                Business.town_id == town_id,
                Business.status == BusinessStatus.PUBLISHED,
                Business.deleted_at.is_(None),
                BusinessCategory.category_id.in_(target_cat_ids),
            )
            .distinct()
        )
        if q and q.strip():
            stmt = stmt.where(Business.name_en.ilike(f"%{q.strip()}%"))
        businesses = list((await self.session.execute(stmt.limit(50))).scalars().all())

        active_biz_ids = set(
            (
                await self.session.execute(
                    select(CampaignPlacement.business_id).where(
                        CampaignPlacement.town_id == town_id,
                        CampaignPlacement.category_id == category_id,
                        CampaignPlacement.scope_subcategory_id == scope_sub,
                        CampaignPlacement.status == PlacementStatus.ACTIVE,
                        CampaignPlacement.starts_at <= now,
                        CampaignPlacement.ends_at > now,
                    )
                )
            )
            .scalars()
            .all()
        )

        items: list[EligibleBusinessDTO] = []
        for biz in businesses:
            eligible, sub_id, pay_id, tier, prio = await self._resolve_payment_eligibility(
                business_id=biz.id, now=now
            )
            items.append(
                EligibleBusinessDTO(
                    business_id=biz.id,
                    name_en=biz.name_en,
                    name_te=biz.name_te,
                    is_verified=biz.is_verified,
                    subscription_tier=tier,
                    subscription_status="active" if sub_id else "none",
                    payment_confirmed=bool(pay_id or eligible),
                    eligible_for_sponsored=eligible,
                    priority_rank=prio,
                    has_active_placement_in_scope=biz.id in active_biz_ids,
                )
            )
        items.sort(key=lambda x: (-int(x.eligible_for_sponsored), -x.priority_rank, x.name_en))
        return items

    async def get_campaign_history(self, campaign_id: UUID) -> CampaignHistoryResponse:
        camp = await self.session.get(SponsoredCampaign, campaign_id)
        if camp is None:
            raise AppError(
                code="NOT_FOUND",
                message="Campaign not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        placements = list(
            (
                await self.session.execute(
                    select(CampaignPlacement)
                    .where(CampaignPlacement.campaign_id == campaign_id)
                    .order_by(CampaignPlacement.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        pl_ids = [p.id for p in placements]
        logs = list(
            (
                await self.session.execute(
                    select(AuditLog)
                    .where(
                        or_(
                            and_(
                                AuditLog.entity_type == "sponsored_campaign",
                                AuditLog.entity_id == campaign_id,
                            ),
                            and_(
                                AuditLog.entity_type == "campaign_placement",
                                AuditLog.entity_id.in_(pl_ids) if pl_ids else text("false"),
                            ),
                        )
                    )
                    .order_by(AuditLog.created_at.desc())
                    .limit(100)
                )
            )
            .scalars()
            .all()
        )
        ev_rows = (
            await self.session.execute(
                select(AnalyticsEvent.event_type, func.count())
                .where(
                    AnalyticsEvent.business_id == camp.business_id,
                    or_(
                        AnalyticsEvent.campaign_id == camp.id,
                        AnalyticsEvent.occurred_at >= camp.starts_at,
                    ),
                )
                .group_by(AnalyticsEvent.event_type)
            )
        ).all()
        ev_map = {r[0]: int(r[1]) for r in ev_rows}
        return CampaignHistoryResponse(
            campaign_id=camp.id,
            title=camp.title,
            business_id=camp.business_id,
            town_id=camp.town_id,
            category_id=camp.category_id,
            subcategory_id=camp.subcategory_id,
            status=camp.status,
            starts_at=camp.starts_at,
            ends_at=camp.ends_at,
            impressions=camp.impressions + ev_map.get(AnalyticsEventType.SPONSORED_IMPRESSION, 0),
            clicks=camp.clicks + ev_map.get(AnalyticsEventType.SPONSORED_CLICK, 0),
            profile_views=ev_map.get(AnalyticsEventType.PROFILE_VIEW, 0),
            call_clicks=ev_map.get(AnalyticsEventType.CALL_CLICK, 0),
            whatsapp_clicks=ev_map.get(AnalyticsEventType.WHATSAPP_CLICK, 0),
            website_clicks=ev_map.get(AnalyticsEventType.WEBSITE_CLICK, 0),
            placements=[self._to_dto(p) for p in placements],
            audit_logs=[
                {
                    "id": str(log.id),
                    "action": log.action,
                    "actor_user_id": str(log.actor_user_id) if log.actor_user_id else None,
                    "before_state": log.before_state,
                    "after_state": log.after_state,
                    "reason": log.reason,
                    "created_at": log.created_at.isoformat(),
                }
                for log in logs
            ],
        )

    @staticmethod
    def _to_dto(pl: CampaignPlacement) -> PlacementRecordDTO:
        return PlacementRecordDTO(
            id=pl.id,
            campaign_id=pl.campaign_id,
            business_id=pl.business_id,
            town_id=pl.town_id,
            category_id=pl.category_id,
            subcategory_id=pl.subcategory_id,
            position=pl.position,
            starts_at=pl.starts_at,
            ends_at=pl.ends_at,
            status=pl.status,
            approved_by=pl.approved_by,
            created_at=pl.created_at,
            updated_at=pl.updated_at,
        )
