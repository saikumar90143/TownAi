import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.engagement.models import AnalyticsEvent, AnalyticsEventType
from app.modules.listings.models import Business
from app.modules.moderation.models import AuditLog
from app.modules.monetization.models import (
    CampaignStatus,
    Invoice,
    InvoiceStatus,
    Payment,
    PaymentStatus,
    SponsoredCampaign,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
    WebhookEvent,
)
from app.modules.monetization.provider import PaymentProvider
from app.modules.monetization.schemas import (
    CampaignCreateRequest,
    CampaignResponse,
    CheckoutResponse,
    EntitlementsResponse,
    InvoiceResponse,
    PlanComparisonItem,
    WebhookProcessResponse,
)

DEFAULT_FREE_FEATURES = {
    "max_photos": 5,
    "max_active_offers": 1,
    "sponsored_slots": 0,
    "analytics_access": False,
}


class MonetizationService:
    """Configurable plans, checkout, idempotent webhooks, entitlements, and sponsored campaigns."""

    def __init__(self, session: AsyncSession, provider: PaymentProvider) -> None:
        self.session = session
        self.provider = provider

    async def _audit(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: UUID,
        actor_user_id: UUID | None,
        town_id: UUID | None = None,
        after_state: dict[str, object] | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                town_id=town_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                after_state=after_state,
            )
        )
        await self.session.flush()

    async def list_plans(self) -> list[PlanComparisonItem]:
        plans = list(
            (
                await self.session.execute(
                    select(SubscriptionPlan)
                    .where(SubscriptionPlan.is_active.is_(True))
                    .order_by(SubscriptionPlan.base_price_paise.asc())
                )
            )
            .scalars()
            .all()
        )
        return [
            PlanComparisonItem(
                id=p.id,
                code=p.code,
                name_en=p.name_en,
                name_te=p.name_te,
                duration_days=p.duration_days,
                base_price_paise=p.base_price_paise,
                currency_code=p.currency_code,
                features=p.features or {},
            )
            for p in plans
        ]

    async def create_checkout(
        self,
        *,
        business_id: UUID,
        actor_user_id: UUID,
        plan_code: str,
        auto_renew: bool,
    ) -> CheckoutResponse:
        biz = await self.session.get(Business, business_id)
        if biz is None or biz.deleted_at is not None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        plan = (
            await self.session.execute(
                select(SubscriptionPlan).where(
                    SubscriptionPlan.code == plan_code, SubscriptionPlan.is_active.is_(True)
                )
            )
        ).scalar_one_or_none()
        if plan is None:
            raise AppError(
                code="NOT_FOUND",
                message=f"Plan '{plan_code}' not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        now = datetime.now(UTC)
        is_free = plan.base_price_paise == 0
        sub = Subscription(
            town_id=biz.town_id,
            business_id=biz.id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE if is_free else SubscriptionStatus.PENDING,
            starts_at=now,
            ends_at=now + timedelta(days=plan.duration_days),
            auto_renew=auto_renew,
        )
        self.session.add(sub)
        await self.session.flush()

        payment_id: UUID | None = None
        provider_order_id: str | None = None
        if not is_free:
            order = await self.provider.create_order(
                amount_paise=plan.base_price_paise,
                currency=plan.currency_code,
                receipt=f"sub_{sub.id.hex[:12]}",
            )
            provider_order_id = order.order_id
            payment = Payment(
                town_id=biz.town_id,
                subscription_id=sub.id,
                amount_paise=plan.base_price_paise,
                currency_code=plan.currency_code,
                provider=order.provider,
                provider_payment_id=order.order_id,
                status=PaymentStatus.PENDING,
            )
            self.session.add(payment)
            await self.session.flush()
            payment_id = payment.id

        inv_number = f"INV-{now.strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"
        invoice = Invoice(
            town_id=biz.town_id,
            business_id=biz.id,
            subscription_id=sub.id,
            payment_id=payment_id,
            invoice_number=inv_number,
            amount_paise=plan.base_price_paise,
            currency_code=plan.currency_code,
            status=InvoiceStatus.PAID if is_free else InvoiceStatus.ISSUED,
            issued_at=now,
            paid_at=now if is_free else None,
        )
        self.session.add(invoice)
        await self.session.flush()

        await self._audit(
            action="subscription.checkout_created",
            entity_type="subscription",
            entity_id=sub.id,
            actor_user_id=actor_user_id,
            town_id=biz.town_id,
            after_state={"plan_code": plan.code, "status": sub.status.value},
        )
        return CheckoutResponse(
            subscription_id=sub.id,
            payment_id=payment_id,
            invoice_id=invoice.id,
            invoice_number=invoice.invoice_number,
            provider=self.provider.name,
            provider_order_id=provider_order_id,
            amount_paise=plan.base_price_paise,
            currency_code=plan.currency_code,
            subscription_status=sub.status,
        )

    async def process_webhook(
        self, *, provider_name: str, raw_body: bytes, signature: str
    ) -> WebhookProcessResponse:
        if not self.provider.verify_webhook_signature(raw_body=raw_body, signature=signature):
            raise AppError(
                code="INVALID_SIGNATURE",
                message="Webhook signature verification failed.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AppError(
                code="BAD_REQUEST",
                message="Invalid webhook JSON payload.",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc

        event_id = str(payload.get("event_id", "")).strip()
        event_type = str(payload.get("event_type", "")).strip()
        order_id = str(payload.get("order_id", "")).strip()
        if not event_id or not event_type or not order_id:
            raise AppError(
                code="BAD_REQUEST",
                message="Webhook payload missing event_id, event_type, or order_id.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        # Idempotency guard: never process the same webhook event twice
        existing = (
            await self.session.execute(
                select(WebhookEvent).where(WebhookEvent.event_id == event_id)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return WebhookProcessResponse(event_id=event_id, duplicate=True, processed=False)

        now = datetime.now(UTC)
        event_row = WebhookEvent(
            provider=provider_name,
            event_id=event_id,
            event_type=event_type,
            signature_valid=True,
            payload_json=payload,
            processed_at=now,
        )
        self.session.add(event_row)
        await self.session.flush()

        payment = (
            await self.session.execute(
                select(Payment).where(Payment.provider_payment_id == order_id)
            )
        ).scalar_one_or_none()
        if payment is None:
            return WebhookProcessResponse(event_id=event_id, duplicate=False, processed=False)

        sub = await self.session.get(Subscription, payment.subscription_id)
        if sub is None:
            return WebhookProcessResponse(event_id=event_id, duplicate=False, processed=False)

        plan = await self.session.get(SubscriptionPlan, sub.plan_id)
        duration_days = plan.duration_days if plan else 30

        if event_type == "payment.captured":
            payment.status = PaymentStatus.CAPTURED
            payment.paid_at = now
            sub.status = SubscriptionStatus.ACTIVE
            # Extend cleanly on renewal or start from now
            base_start = sub.ends_at if sub.ends_at > now and sub.starts_at < now else now
            sub.ends_at = base_start + timedelta(days=duration_days)

            invoice = (
                await self.session.execute(select(Invoice).where(Invoice.payment_id == payment.id))
            ).scalar_one_or_none()
            if invoice is not None:
                invoice.status = InvoiceStatus.PAID
                invoice.paid_at = now

            await self._audit(
                action="subscription.activated",
                entity_type="subscription",
                entity_id=sub.id,
                actor_user_id=None,
                town_id=sub.town_id,
                after_state={"payment_status": "captured", "subscription_status": "active"},
            )
            self.session.add(
                AnalyticsEvent(
                    town_id=sub.town_id,
                    business_id=sub.business_id,
                    event_type=AnalyticsEventType.SUBSCRIPTION_CONVERSION,
                    locale="en",
                    metadata_json={
                        "plan_code": plan.code if plan else "unknown",
                        "amount_paise": payment.amount_paise,
                    },
                )
            )
        elif event_type == "payment.failed":
            payment.status = PaymentStatus.FAILED
            sub.status = SubscriptionStatus.PAST_DUE
            await self._audit(
                action="subscription.payment_failed",
                entity_type="subscription",
                entity_id=sub.id,
                actor_user_id=None,
                town_id=sub.town_id,
                after_state={"payment_status": "failed", "subscription_status": "past_due"},
            )

        await self.session.flush()
        return WebhookProcessResponse(event_id=event_id, duplicate=False, processed=True)

    async def cancel_subscription(
        self, *, business_id: UUID, subscription_id: UUID, actor_user_id: UUID
    ) -> Subscription:
        sub = (
            await self.session.execute(
                select(Subscription).where(
                    Subscription.id == subscription_id, Subscription.business_id == business_id
                )
            )
        ).scalar_one_or_none()
        if sub is None:
            raise AppError(
                code="NOT_FOUND",
                message="Subscription not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        sub.status = SubscriptionStatus.CANCELLED
        sub.auto_renew = False
        await self.session.flush()
        await self._audit(
            action="subscription.cancelled",
            entity_type="subscription",
            entity_id=sub.id,
            actor_user_id=actor_user_id,
            town_id=sub.town_id,
            after_state={"status": "cancelled"},
        )
        return sub

    async def expire_overdue_subscriptions(self) -> int:
        now = datetime.now(UTC)
        res = await self.session.execute(
            update(Subscription)
            .where(Subscription.status == SubscriptionStatus.ACTIVE, Subscription.ends_at <= now)
            .values(status=SubscriptionStatus.EXPIRED)
            .returning(Subscription.id)
        )
        return len(res.scalars().all())

    async def get_entitlements(self, business_id: UUID) -> EntitlementsResponse:
        now = datetime.now(UTC)
        row = (
            await self.session.execute(
                select(Subscription, SubscriptionPlan)
                .join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
                .where(
                    Subscription.business_id == business_id,
                    Subscription.status == SubscriptionStatus.ACTIVE,
                    Subscription.ends_at > now,
                )
                .order_by(SubscriptionPlan.base_price_paise.desc(), Subscription.ends_at.desc())
                .limit(1)
            )
        ).first()

        if row is None:
            return EntitlementsResponse(
                plan_code="free",
                subscription_status="free",
                ends_at=None,
                max_photos=int(DEFAULT_FREE_FEATURES["max_photos"]),
                max_active_offers=int(DEFAULT_FREE_FEATURES["max_active_offers"]),
                sponsored_slots=int(DEFAULT_FREE_FEATURES["sponsored_slots"]),
                analytics_access=bool(DEFAULT_FREE_FEATURES["analytics_access"]),
            )

        sub: Subscription = row[0]
        plan: SubscriptionPlan = row[1]
        feats = {**DEFAULT_FREE_FEATURES, **(plan.features or {})}
        return EntitlementsResponse(
            plan_code=plan.code,
            subscription_status=sub.status.value,
            ends_at=sub.ends_at,
            max_photos=int(feats["max_photos"]),
            max_active_offers=int(feats["max_active_offers"]),
            sponsored_slots=int(feats["sponsored_slots"]),
            analytics_access=bool(feats["analytics_access"]),
        )

    async def list_invoices(self, business_id: UUID) -> list[InvoiceResponse]:
        rows = list(
            (
                await self.session.execute(
                    select(Invoice)
                    .where(Invoice.business_id == business_id)
                    .order_by(Invoice.issued_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [
            InvoiceResponse(
                id=i.id,
                invoice_number=i.invoice_number,
                subscription_id=i.subscription_id,
                amount_paise=i.amount_paise,
                currency_code=i.currency_code,
                status=i.status,
                issued_at=i.issued_at,
                paid_at=i.paid_at,
            )
            for i in rows
        ]

    # --- Sponsored Campaigns ---

    async def create_campaign(
        self, *, business_id: UUID, actor_user_id: UUID, payload: CampaignCreateRequest
    ) -> CampaignResponse:
        biz = await self.session.get(Business, business_id)
        if biz is None or biz.deleted_at is not None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        entitlements = await self.get_entitlements(business_id)
        if entitlements.sponsored_slots <= 0:
            raise AppError(
                code="ENTITLEMENT_REQUIRED",
                message=(
                    "An active Growth or Premium subscription is required for sponsored campaigns."
                ),
                status_code=status.HTTP_403_FORBIDDEN,
            )

        now = datetime.now(UTC)
        active_count = (
            await self.session.execute(
                select(func.count())
                .select_from(SponsoredCampaign)
                .where(
                    SponsoredCampaign.business_id == business_id,
                    SponsoredCampaign.status == CampaignStatus.ACTIVE,
                    SponsoredCampaign.ends_at > now,
                )
            )
        ).scalar_one()
        if active_count >= entitlements.sponsored_slots:
            raise AppError(
                code="ENTITLEMENT_LIMIT_REACHED",
                message="Active sponsored campaign limit reached for your current plan.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        camp = SponsoredCampaign(
            town_id=biz.town_id,
            business_id=biz.id,
            category_id=payload.category_id,
            placement_type=payload.placement_type,
            title=payload.title.strip(),
            status=CampaignStatus.ACTIVE,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
        )
        self.session.add(camp)
        await self.session.flush()
        await self._audit(
            action="campaign.created",
            entity_type="sponsored_campaign",
            entity_id=camp.id,
            actor_user_id=actor_user_id,
            town_id=biz.town_id,
            after_state={"placement_type": camp.placement_type.value},
        )
        return self._to_campaign_response(camp)

    async def list_campaigns(self, business_id: UUID) -> list[CampaignResponse]:
        rows = list(
            (
                await self.session.execute(
                    select(SponsoredCampaign)
                    .where(SponsoredCampaign.business_id == business_id)
                    .order_by(SponsoredCampaign.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [self._to_campaign_response(c) for c in rows]

    async def record_campaign_event(self, campaign_id: UUID, event_type: str) -> CampaignResponse:
        camp = await self.session.get(SponsoredCampaign, campaign_id)
        if camp is None:
            raise AppError(
                code="NOT_FOUND",
                message="Campaign not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if event_type == "impression":
            camp.impressions += 1
        else:
            camp.clicks += 1
        await self.session.flush()
        return self._to_campaign_response(camp)

    @staticmethod
    def _to_campaign_response(c: SponsoredCampaign) -> CampaignResponse:
        ctr = round((c.clicks / c.impressions) * 100.0, 2) if c.impressions > 0 else 0.0
        return CampaignResponse(
            id=c.id,
            business_id=c.business_id,
            category_id=c.category_id,
            placement_type=c.placement_type,
            title=c.title,
            status=c.status,
            starts_at=c.starts_at,
            ends_at=c.ends_at,
            impressions=c.impressions,
            clicks=c.clicks,
            ctr_percent=ctr,
        )
