import csv
import io
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.admin.schemas import (
    AdminActivityResponse,
    AdminOverviewResponse,
    AdminPagination,
    AdminVerificationItem,
    AreaCreateRequest,
    BulkApproveResponse,
    CategoryCreateRequest,
    PaginatedAdminList,
    RoleAssignRequest,
    TownCreateRequest,
    UserStatusChangeRequest,
)
from app.modules.catalog.models import Category
from app.modules.engagement.models import AnalyticsEvent
from app.modules.identity.models import User, UserRole
from app.modules.listings.models import (
    Business,
    BusinessStatus,
    Offer,
    OfferStatus,
    VerificationRecord,
    VerificationStatus,
)
from app.modules.moderation.models import AuditLog, Report, ReportStatus, Review, ReviewStatus
from app.modules.monetization.models import (
    CampaignStatus,
    Payment,
    PaymentStatus,
    SponsoredCampaign,
    Subscription,
    SubscriptionStatus,
)
from app.modules.search.indexer import reindex_business
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point


class AdminPlatformService:
    """Backend service for all 15 admin & moderation modules with mandatory audit logging."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _audit(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: UUID,
        actor_user_id: UUID,
        town_id: UUID | None = None,
        after_state: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                town_id=town_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                after_state=after_state,
                reason=reason,
            )
        )
        await self.session.flush()

    async def get_overview(self) -> AdminOverviewResponse:
        pending_biz = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Business)
                    .where(
                        Business.status == BusinessStatus.PENDING_REVIEW,
                        Business.deleted_at.is_(None),
                    )
                )
            ).scalar_one()
        )
        published_biz = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Business)
                    .where(
                        Business.status == BusinessStatus.PUBLISHED, Business.deleted_at.is_(None)
                    )
                )
            ).scalar_one()
        )
        pending_ver = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(VerificationRecord)
                    .where(VerificationRecord.status == VerificationStatus.PENDING)
                )
            ).scalar_one()
        )
        pending_rev = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Review)
                    .where(Review.status == ReviewStatus.PENDING)
                )
            ).scalar_one()
        )
        open_rep = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Report)
                    .where(Report.status == ReportStatus.OPEN)
                )
            ).scalar_one()
        )
        draft_off = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(Offer).where(Offer.status == OfferStatus.DRAFT)
                )
            ).scalar_one()
        )
        active_subs = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Subscription)
                    .where(Subscription.status == SubscriptionStatus.ACTIVE)
                )
            ).scalar_one()
        )
        revenue = int(
            (
                await self.session.execute(
                    select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                        Payment.status == PaymentStatus.CAPTURED
                    )
                )
            ).scalar_one()
        )
        since_24h = datetime.now(UTC) - timedelta(hours=24)
        recent_actions = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(AuditLog)
                    .where(AuditLog.created_at >= since_24h)
                )
            ).scalar_one()
        )
        return AdminOverviewResponse(
            pending_businesses=pending_biz,
            published_businesses=published_biz,
            pending_verifications=pending_ver,
            pending_reviews=pending_rev,
            open_reports=open_rep,
            draft_offers=draft_off,
            active_subscriptions=active_subs,
            captured_revenue_paise=revenue,
            recent_admin_actions=recent_actions,
        )

    # --- Business Approvals & Safe Bulk Approve ---

    async def list_businesses(
        self, *, status_filter: BusinessStatus | None, q: str | None, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        conds: list[ColumnElement[bool]] = [Business.deleted_at.is_(None)]
        if status_filter is not None:
            conds.append(Business.status == status_filter)
        if q and q.strip():
            conds.append(Business.name_en.ilike(f"%{q.strip()}%"))

        total = int(
            (
                await self.session.execute(select(func.count()).select_from(Business).where(*conds))
            ).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(Business)
                    .where(*conds)
                    .order_by(Business.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(b.id),
                    "slug": b.slug,
                    "name_en": b.name_en,
                    "status": b.status.value,
                    "is_verified": b.is_verified,
                    "completeness_score": b.completeness_score,
                    "created_at": b.created_at.isoformat(),
                }
                for b in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def bulk_approve_businesses(
        self, *, business_ids: list[UUID], moderator_id: UUID, notes: str | None
    ) -> BulkApproveResponse:
        """Safe bulk operation: approves ONLY pending_review businesses, logging each decision."""
        approved: list[UUID] = []
        skipped: list[UUID] = []
        now = datetime.now(UTC)
        for bid in dict.fromkeys(business_ids):
            biz = await self.session.get(Business, bid)
            if (
                biz is None
                or biz.deleted_at is not None
                or biz.status != BusinessStatus.PENDING_REVIEW
            ):
                skipped.append(bid)
                continue
            biz.status = BusinessStatus.PUBLISHED
            biz.is_verified = True
            biz.verified_at = now
            from app.modules.listings.discoverability import DiscoverabilityService

            auto_approved_tags = await DiscoverabilityService(
                self.session
            ).approve_pending_tags_for_business(biz.id)
            await self.session.flush()
            await reindex_business(self.session, biz.id)
            await self._audit(
                action="admin.business.bulk_approve",
                entity_type="business",
                entity_id=biz.id,
                actor_user_id=moderator_id,
                town_id=biz.town_id,
                after_state={"status": "published", "auto_approved_tags": auto_approved_tags},
                reason=notes,
            )
            approved.append(bid)
        return BulkApproveResponse(approved_ids=approved, skipped_ids=skipped)

    # --- Verification Queue (Never exposes private proof_storage_key) ---

    async def list_verifications(
        self, *, status_filter: VerificationStatus | None, page: int, page_size: int
    ) -> PaginatedAdminList[AdminVerificationItem]:
        conds = []
        if status_filter is not None:
            conds.append(VerificationRecord.status == status_filter)
        total = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(VerificationRecord).where(*conds)
                )
            ).scalar_one()
        )
        rows = (
            await self.session.execute(
                select(VerificationRecord, Business.name_en)
                .join(Business, Business.id == VerificationRecord.business_id)
                .where(*conds)
                .order_by(VerificationRecord.created_at.desc())
                .limit(page_size)
                .offset((page - 1) * page_size)
            )
        ).all()
        items = [
            AdminVerificationItem(
                id=row[0].id,
                business_id=row[0].business_id,
                business_name_en=str(row[1]),
                verification_method=row[0].verification_method.value,
                status=row[0].status.value,
                has_evidence=bool(row[0].proof_storage_key),
                notes=row[0].notes,
                created_at=row[0].created_at,
            )
            for row in rows
        ]
        return PaginatedAdminList(
            items=items,
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    # --- Users & Roles (Admin / Super-Admin) ---

    async def list_users(
        self, *, q: str | None, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        conds = []
        if q and q.strip():
            pat = f"%{q.strip()}%"
            conds.append(
                or_(User.full_name.ilike(pat), User.phone_e164.ilike(pat), User.email.ilike(pat))
            )
        total = int(
            (
                await self.session.execute(select(func.count()).select_from(User).where(*conds))
            ).scalar_one()
        )
        users = list(
            (
                await self.session.execute(
                    select(User)
                    .where(*conds)
                    .order_by(User.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(u.id),
                    "full_name": u.full_name,
                    "phone_e164": u.phone_e164,
                    "email": u.email,
                    "is_active": u.is_active,
                    "created_at": u.created_at.isoformat(),
                }
                for u in users
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def set_user_status(
        self, *, user_id: UUID, actor_id: UUID, payload: UserStatusChangeRequest
    ) -> dict[str, Any]:
        if not payload.is_active and not payload.confirm:
            raise AppError(
                code="CONFIRMATION_REQUIRED",
                message="Destructive action requires confirm=true.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        user = await self.session.get(User, user_id)
        if user is None:
            raise AppError(
                code="NOT_FOUND", message="User not found.", status_code=status.HTTP_404_NOT_FOUND
            )
        user.is_active = payload.is_active
        await self.session.flush()
        await self._audit(
            action="admin.user.status_changed",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=actor_id,
            after_state={"is_active": user.is_active},
            reason=payload.reason,
        )
        return {"id": str(user.id), "is_active": user.is_active}

    async def list_roles(self, *, page: int, page_size: int) -> PaginatedAdminList[dict[str, Any]]:
        total = int(
            (await self.session.execute(select(func.count()).select_from(UserRole))).scalar_one()
        )
        rows = (
            await self.session.execute(
                select(UserRole, User.phone_e164, User.full_name)
                .join(User, User.id == UserRole.user_id)
                .order_by(UserRole.created_at.desc())
                .limit(page_size)
                .offset((page - 1) * page_size)
            )
        ).all()
        return PaginatedAdminList(
            items=[
                {
                    "id": str(r[0].id),
                    "user_id": str(r[0].user_id),
                    "phone_e164": r[1],
                    "full_name": r[2],
                    "role": r[0].role.value,
                    "town_id": str(r[0].town_id) if r[0].town_id else None,
                }
                for r in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def assign_role(self, *, actor_id: UUID, payload: RoleAssignRequest) -> dict[str, Any]:
        if not payload.confirm:
            raise AppError(
                code="CONFIRMATION_REQUIRED",
                message="Role assignment requires confirm=true.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        ur = UserRole(user_id=payload.user_id, role=payload.role, town_id=payload.town_id)
        self.session.add(ur)
        await self.session.flush()
        await self._audit(
            action="admin.role.assigned",
            entity_type="user_role",
            entity_id=ur.id,
            actor_user_id=actor_id,
            town_id=payload.town_id,
            after_state={"user_id": str(payload.user_id), "role": payload.role.value},
        )
        return {"id": str(ur.id), "role": ur.role.value}

    # --- Categories, Towns & Areas ---

    async def create_category(
        self, *, actor_id: UUID, payload: CategoryCreateRequest
    ) -> dict[str, Any]:
        cat = Category(
            slug=payload.slug.strip().lower(),
            name_en=payload.name_en.strip(),
            name_te=payload.name_te,
            parent_id=payload.parent_id,
            icon_name=payload.icon_name,
            sort_order=payload.sort_order,
        )
        self.session.add(cat)
        await self.session.flush()
        await self._audit(
            action="admin.category.created",
            entity_type="category",
            entity_id=cat.id,
            actor_user_id=actor_id,
            after_state={"slug": cat.slug},
        )
        return {"id": str(cat.id), "slug": cat.slug, "name_en": cat.name_en}

    async def create_town(self, *, actor_id: UUID, payload: TownCreateRequest) -> dict[str, Any]:
        town = Town(
            slug=payload.slug.strip().lower(),
            name_en=payload.name_en.strip(),
            name_te=payload.name_te,
            state_code=payload.state_code.upper(),
            center_point=wkt_point(payload.lng, payload.lat),
        )
        self.session.add(town)
        await self.session.flush()
        await self._audit(
            action="admin.town.created",
            entity_type="town",
            entity_id=town.id,
            actor_user_id=actor_id,
            town_id=town.id,
            after_state={"slug": town.slug},
        )
        return {"id": str(town.id), "slug": town.slug, "name_en": town.name_en}

    async def create_area(
        self, *, town_id: UUID, actor_id: UUID, payload: AreaCreateRequest
    ) -> dict[str, Any]:
        area = Area(
            town_id=town_id,
            slug=payload.slug.strip().lower(),
            name_en=payload.name_en.strip(),
            name_te=payload.name_te,
            pincode=payload.pincode,
        )
        self.session.add(area)
        await self.session.flush()
        await self._audit(
            action="admin.area.created",
            entity_type="area",
            entity_id=area.id,
            actor_user_id=actor_id,
            town_id=town_id,
            after_state={"slug": area.slug},
        )
        return {"id": str(area.id), "slug": area.slug, "name_en": area.name_en}

    # --- Queues: Reviews, Reports, Offers, Campaigns, Subscriptions, Payments ---

    async def list_reviews(
        self, *, status_filter: ReviewStatus | None, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        conds = [Review.status == status_filter] if status_filter else []
        total = int(
            (
                await self.session.execute(select(func.count()).select_from(Review).where(*conds))
            ).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(Review)
                    .where(*conds)
                    .order_by(Review.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(r.id),
                    "business_id": str(r.business_id),
                    "rating": r.rating,
                    "comment": r.comment,
                    "status": r.status.value,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def list_reports(
        self, *, status_filter: ReportStatus | None, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        conds = [Report.status == status_filter] if status_filter else []
        total = int(
            (
                await self.session.execute(select(func.count()).select_from(Report).where(*conds))
            ).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(Report)
                    .where(*conds)
                    .order_by(Report.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(r.id),
                    "target_type": r.target_type.value,
                    "target_id": str(r.target_id),
                    "reason_code": r.reason_code,
                    "description": r.description,
                    "status": r.status.value,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def list_offers(
        self, *, status_filter: OfferStatus | None, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        conds = [Offer.status == status_filter] if status_filter else []
        total = int(
            (
                await self.session.execute(select(func.count()).select_from(Offer).where(*conds))
            ).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(Offer)
                    .where(*conds)
                    .order_by(Offer.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(o.id),
                    "business_id": str(o.business_id),
                    "title_en": o.title_en,
                    "status": o.status.value,
                    "starts_at": o.starts_at.isoformat(),
                    "ends_at": o.ends_at.isoformat(),
                }
                for o in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def list_campaigns(
        self, *, status_filter: CampaignStatus | None, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        conds = [SponsoredCampaign.status == status_filter] if status_filter else []
        total = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(SponsoredCampaign).where(*conds)
                )
            ).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(SponsoredCampaign)
                    .where(*conds)
                    .order_by(SponsoredCampaign.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(c.id),
                    "business_id": str(c.business_id),
                    "title": c.title,
                    "placement_type": c.placement_type.value,
                    "status": c.status.value,
                    "impressions": c.impressions,
                    "clicks": c.clicks,
                }
                for c in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def list_subscriptions(
        self, *, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        total = int(
            (
                await self.session.execute(select(func.count()).select_from(Subscription))
            ).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(Subscription)
                    .order_by(Subscription.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(s.id),
                    "business_id": str(s.business_id),
                    "status": s.status.value,
                    "starts_at": s.starts_at.isoformat(),
                    "ends_at": s.ends_at.isoformat(),
                    "auto_renew": s.auto_renew,
                }
                for s in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def list_payments(
        self, *, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        total = int(
            (await self.session.execute(select(func.count()).select_from(Payment))).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(Payment)
                    .order_by(Payment.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(p.id),
                    "subscription_id": str(p.subscription_id),
                    "provider": p.provider,
                    "amount_paise": p.amount_paise,
                    "currency_code": p.currency_code,
                    "status": p.status.value,
                    "paid_at": p.paid_at.isoformat() if p.paid_at else None,
                }
                for p in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    # --- Analytics, Activity Monitoring, Audit Logs & Audited CSV Export ---

    async def get_analytics_and_activity(self) -> AdminActivityResponse:
        eng_rows = (
            await self.session.execute(
                select(AnalyticsEvent.event_type, func.count()).group_by(AnalyticsEvent.event_type)
            )
        ).all()
        act_rows = (
            await self.session.execute(
                select(AuditLog.action, func.count()).group_by(AuditLog.action)
            )
        ).all()
        actor_rows = (
            await self.session.execute(
                select(AuditLog.actor_user_id, func.count())
                .where(AuditLog.actor_user_id.is_not(None))
                .group_by(AuditLog.actor_user_id)
                .order_by(func.count().desc())
                .limit(10)
            )
        ).all()
        return AdminActivityResponse(
            engagement_totals={row[0].value: int(row[1]) for row in eng_rows},
            admin_actions_by_type={str(row[0]): int(row[1]) for row in act_rows},
            recent_actors=[
                {"actor_user_id": str(row[0]), "action_count": int(row[1])} for row in actor_rows
            ],
        )

    async def list_audit_logs(
        self, *, action: str | None, page: int, page_size: int
    ) -> PaginatedAdminList[dict[str, Any]]:
        conds = [AuditLog.action.ilike(f"%{action.strip()}%")] if action and action.strip() else []
        total = int(
            (
                await self.session.execute(select(func.count()).select_from(AuditLog).where(*conds))
            ).scalar_one()
        )
        rows = list(
            (
                await self.session.execute(
                    select(AuditLog)
                    .where(*conds)
                    .order_by(AuditLog.created_at.desc())
                    .limit(page_size)
                    .offset((page - 1) * page_size)
                )
            )
            .scalars()
            .all()
        )
        return PaginatedAdminList(
            items=[
                {
                    "id": str(a.id),
                    "action": a.action,
                    "entity_type": a.entity_type,
                    "entity_id": str(a.entity_id),
                    "actor_user_id": str(a.actor_user_id) if a.actor_user_id else None,
                    "reason": a.reason,
                    "created_at": a.created_at.isoformat(),
                }
                for a in rows
            ],
            pagination=AdminPagination(page=page, page_size=page_size, total_items=total),
        )

    async def export_audit_logs_csv(self, *, actor_id: UUID) -> str:
        """Export recent audit logs as CSV and audit the export itself."""
        await self._audit(
            action="admin.export.audit_logs",
            entity_type="audit_log",
            entity_id=actor_id,
            actor_user_id=actor_id,
        )
        rows = list(
            (
                await self.session.execute(
                    select(AuditLog).order_by(AuditLog.created_at.desc()).limit(500)
                )
            )
            .scalars()
            .all()
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["id", "created_at", "action", "entity_type", "entity_id", "actor_user_id", "reason"]
        )
        for a in rows:
            writer.writerow(
                [
                    str(a.id),
                    a.created_at.isoformat(),
                    a.action,
                    a.entity_type,
                    str(a.entity_id),
                    str(a.actor_user_id) if a.actor_user_id else "",
                    a.reason or "",
                ]
            )
        return buf.getvalue()
