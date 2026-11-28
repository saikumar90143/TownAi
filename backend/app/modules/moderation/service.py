from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import status
from geoalchemy2.functions import ST_X, ST_Y, ST_Distance, ST_DWithin
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.identity.models import User
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessMembership,
    BusinessStatus,
    Offer,
    OfferStatus,
    VerificationMethod,
    VerificationRecord,
    VerificationStatus,
)
from app.modules.moderation.models import (
    AuditLog,
    Report,
    ReportStatus,
    Review,
    ReviewStatus,
)
from app.modules.moderation.schemas import (
    DuplicateCandidateResponse,
    MapPinResponse,
    PublicOfferResponse,
    PublicReviewsSummaryResponse,
    ReportCreateRequest,
    ReviewCreateRequest,
    ReviewResponse,
    ReviewUpdateRequest,
)
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point

REVIEW_EDIT_WINDOW_DAYS = 7


class TrustEngagementService:
    """Reviews, offers moderation/discovery, trust verification, reports, duplicates, and maps."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _resolve_town(self, town_slug: str) -> Town:
        town = (
            await self.session.execute(
                select(Town).where(Town.slug == town_slug, Town.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if town is None:
            raise AppError(
                code="NOT_FOUND",
                message=f"Town '{town_slug}' not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return town

    async def _audit(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: UUID,
        actor_user_id: UUID | None,
        town_id: UUID | None = None,
        after_state: dict[str, object] | None = None,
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

    # --- Reviews ---

    async def create_review(
        self,
        *,
        town_slug: str,
        business_id: UUID,
        author: User,
        payload: ReviewCreateRequest,
    ) -> Review:
        town = await self._resolve_town(town_slug)
        biz = await self.session.get(Business, business_id)
        if (
            biz is None
            or biz.town_id != town.id
            or biz.status != BusinessStatus.PUBLISHED
            or biz.deleted_at is not None
        ):
            raise AppError(
                code="NOT_FOUND",
                message="Published business not found in this town.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        # Prevent business owner/staff from reviewing their own business
        membership = (
            await self.session.execute(
                select(BusinessMembership).where(
                    BusinessMembership.business_id == biz.id,
                    BusinessMembership.user_id == author.id,
                    BusinessMembership.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if membership is not None:
            raise AppError(
                code="FORBIDDEN",
                message="Business members cannot review their own business.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        existing = (
            await self.session.execute(
                select(Review).where(
                    Review.business_id == biz.id, Review.author_user_id == author.id
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise AppError(
                code="CONFLICT",
                message="You have already submitted a review for this business.",
                status_code=status.HTTP_409_CONFLICT,
            )

        review = Review(
            town_id=town.id,
            business_id=biz.id,
            author_user_id=author.id,
            rating=payload.rating,
            comment=payload.comment.strip() if payload.comment else None,
            status=ReviewStatus.PENDING,
        )
        self.session.add(review)
        await self.session.flush()
        return review

    async def edit_review(
        self,
        *,
        town_slug: str,
        review_id: UUID,
        author_id: UUID,
        payload: ReviewUpdateRequest,
    ) -> Review:
        town = await self._resolve_town(town_slug)
        review = await self.session.get(Review, review_id)
        if review is None or review.town_id != town.id:
            raise AppError(
                code="NOT_FOUND",
                message="Review not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if review.author_user_id != author_id:
            raise AppError(
                code="FORBIDDEN",
                message="You can only edit your own review.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if datetime.now(UTC) - review.created_at > timedelta(days=REVIEW_EDIT_WINDOW_DAYS):
            raise AppError(
                code="EDIT_WINDOW_EXPIRED",
                message=f"Reviews can only be edited within {REVIEW_EDIT_WINDOW_DAYS} days.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if payload.rating is not None:
            review.rating = payload.rating
        if payload.comment is not None:
            review.comment = payload.comment.strip() or None

        # Edited reviews return to pending for re-moderation
        review.status = ReviewStatus.PENDING
        await self.session.flush()
        await self.session.refresh(review)
        return review

    async def moderate_review(
        self,
        *,
        review_id: UUID,
        moderator_id: UUID,
        decision: str,
        reason: str | None = None,
    ) -> Review:
        review = await self.session.get(Review, review_id)
        if review is None:
            raise AppError(
                code="NOT_FOUND",
                message="Review not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        status_map = {
            "publish": ReviewStatus.PUBLISHED,
            "hide": ReviewStatus.HIDDEN,
            "reject": ReviewStatus.REJECTED,
        }
        review.status = status_map[decision]
        await self.session.flush()
        await self.session.refresh(review)
        await self._audit(
            action=f"review.moderation.{decision}",
            entity_type="review",
            entity_id=review.id,
            actor_user_id=moderator_id,
            town_id=review.town_id,
            after_state={"status": review.status.value},
            reason=reason,
        )
        return review

    async def get_public_reviews(
        self, *, town_slug: str, business_id: UUID
    ) -> PublicReviewsSummaryResponse:
        town = await self._resolve_town(town_slug)
        agg = (
            await self.session.execute(
                select(func.avg(Review.rating), func.count(Review.id)).where(
                    Review.town_id == town.id,
                    Review.business_id == business_id,
                    Review.status == ReviewStatus.PUBLISHED,
                )
            )
        ).one()
        avg_val = round(float(agg[0]), 2) if agg[0] is not None else None
        count_val = int(agg[1] or 0)

        rows = list(
            (
                await self.session.execute(
                    select(Review)
                    .where(
                        Review.town_id == town.id,
                        Review.business_id == business_id,
                        Review.status == ReviewStatus.PUBLISHED,
                    )
                    .order_by(Review.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return PublicReviewsSummaryResponse(
            average_rating=avg_val,
            review_count=count_val,
            reviews=[
                ReviewResponse(
                    id=r.id,
                    business_id=r.business_id,
                    author_user_id=r.author_user_id,
                    rating=r.rating,
                    comment=r.comment,
                    status=r.status,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
                for r in rows
            ],
        )

    # --- Offers Moderation & Public Discovery ---

    async def moderate_offer(
        self,
        *,
        offer_id: UUID,
        moderator_id: UUID,
        decision: str,
        reason: str | None = None,
    ) -> Offer:
        offer = await self.session.get(Offer, offer_id)
        if offer is None:
            raise AppError(
                code="NOT_FOUND",
                message="Offer not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        offer.status = OfferStatus.ACTIVE if decision == "approve" else OfferStatus.PAUSED
        await self.session.flush()
        await self.session.refresh(offer)
        await self._audit(
            action=f"offer.moderation.{decision}",
            entity_type="offer",
            entity_id=offer.id,
            actor_user_id=moderator_id,
            town_id=offer.town_id,
            after_state={"status": offer.status.value},
            reason=reason,
        )
        return offer

    async def list_public_offers(self, town_slug: str) -> list[PublicOfferResponse]:
        town = await self._resolve_town(town_slug)
        now = datetime.now(UTC)
        rows = (
            await self.session.execute(
                select(Offer, Business)
                .join(Business, Business.id == Offer.business_id)
                .where(
                    Offer.town_id == town.id,
                    Offer.status == OfferStatus.ACTIVE,
                    Offer.starts_at <= now,
                    Offer.ends_at > now,
                    Business.status == BusinessStatus.PUBLISHED,
                    Business.deleted_at.is_(None),
                )
                .order_by(Offer.ends_at.asc())
            )
        ).all()
        return [
            PublicOfferResponse(
                id=o.id,
                business_id=b.id,
                business_slug=b.slug,
                business_name_en=b.name_en,
                business_name_te=b.name_te,
                title_en=o.title_en,
                title_te=o.title_te,
                description_en=o.description_en,
                description_te=o.description_te,
                status=o.status,
                starts_at=o.starts_at,
                ends_at=o.ends_at,
            )
            for o, b in rows
        ]

    # --- Trust Verification, Reports & Duplicate Detection ---

    async def submit_verification_evidence(
        self,
        *,
        business_id: UUID,
        actor_id: UUID,
        storage_key: str,
        notes: str | None = None,
    ) -> VerificationRecord:
        biz = await self.session.get(Business, business_id)
        if biz is None or biz.deleted_at is not None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        rec = VerificationRecord(
            town_id=biz.town_id,
            business_id=biz.id,
            submitted_by_user_id=actor_id,
            verification_method=VerificationMethod.DOCUMENT,
            status=VerificationStatus.PENDING,
            proof_storage_key=storage_key,
            notes=notes,
        )
        self.session.add(rec)
        await self.session.flush()
        return rec

    async def decide_verification(
        self,
        *,
        record_id: UUID,
        moderator_id: UUID,
        decision: str,
        notes: str | None = None,
    ) -> VerificationRecord:
        rec = await self.session.get(VerificationRecord, record_id)
        if rec is None:
            raise AppError(
                code="NOT_FOUND",
                message="Verification record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        biz = await self.session.get(Business, rec.business_id)
        if biz is None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        now = datetime.now(UTC)
        if decision == "approve":
            if not rec.proof_storage_key and not biz.primary_phone:
                raise AppError(
                    code="VERIFICATION_REQUIREMENTS_UNMET",
                    message="Evidence document or verified contact phone is required.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            rec.status = VerificationStatus.APPROVED
            biz.is_verified = True
            biz.verified_at = now
        else:
            rec.status = VerificationStatus.REJECTED

        rec.reviewed_by_user_id = moderator_id
        rec.reviewed_at = now
        rec.notes = notes or rec.notes
        await self.session.flush()
        await self.session.refresh(rec)
        await self._audit(
            action=f"verification.{decision}",
            entity_type="verification_record",
            entity_id=rec.id,
            actor_user_id=moderator_id,
            town_id=rec.town_id,
            after_state={"status": rec.status.value, "business_verified": biz.is_verified},
            reason=notes,
        )
        return rec

    async def create_report(
        self,
        *,
        town_slug: str,
        reporter_user_id: UUID | None,
        payload: ReportCreateRequest,
    ) -> Report:
        town = await self._resolve_town(town_slug)
        report = Report(
            town_id=town.id,
            target_type=payload.target_type,
            target_id=payload.target_id,
            business_id=payload.business_id,
            reporter_user_id=reporter_user_id,
            reason_code=payload.reason_code,
            description=payload.description.strip() if payload.description else None,
            status=ReportStatus.OPEN,
        )
        self.session.add(report)
        await self.session.flush()
        return report

    async def resolve_report(
        self,
        *,
        report_id: UUID,
        moderator_id: UUID,
        new_status: str,
        notes: str | None = None,
    ) -> Report:
        report = await self.session.get(Report, report_id)
        if report is None:
            raise AppError(
                code="NOT_FOUND",
                message="Report not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        report.status = (
            ReportStatus.RESOLVED if new_status == "resolved" else ReportStatus.DISMISSED
        )
        report.resolved_by_user_id = moderator_id
        report.resolved_at = datetime.now(UTC)
        await self.session.flush()
        await self._audit(
            action=f"report.{new_status}",
            entity_type="report",
            entity_id=report.id,
            actor_user_id=moderator_id,
            town_id=report.town_id,
            reason=notes,
        )
        return report

    async def find_duplicate_candidates(
        self, business_id: UUID
    ) -> list[DuplicateCandidateResponse]:
        """Detect potential duplicate businesses in the same town by phone or proximity+name."""
        target = await self.session.get(Business, business_id)
        if target is None or target.deleted_at is not None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        dist_col = ST_Distance(Business.location, target.location).label("dist")
        match_conditions = [
            and_(
                ST_DWithin(Business.location, target.location, 200.0),
                func.similarity(func.lower(Business.name_en), target.name_en.lower()) > 0.35,
            )
        ]
        if target.primary_phone:
            match_conditions.append(Business.primary_phone == target.primary_phone)

        rows = (
            await self.session.execute(
                select(Business, dist_col)
                .where(
                    Business.town_id == target.town_id,
                    Business.id != target.id,
                    Business.deleted_at.is_(None),
                    or_(*match_conditions),
                )
                .order_by(dist_col.asc())
                .limit(10)
            )
        ).all()

        candidates: list[DuplicateCandidateResponse] = []
        for row in rows:
            candidate: Business = row[0]
            dist = float(row[1]) if row[1] is not None else None
            reasons: list[str] = []
            if target.primary_phone and candidate.primary_phone == target.primary_phone:
                reasons.append("matching_phone")
            if dist is not None and dist <= 200.0:
                reasons.append("nearby_similar_name")
            candidates.append(
                DuplicateCandidateResponse(
                    business_id=candidate.id,
                    slug=candidate.slug,
                    name_en=candidate.name_en,
                    primary_phone=candidate.primary_phone,
                    match_reason=",".join(reasons) or "similarity",
                    distance_meters=round(dist, 1) if dist is not None else None,
                )
            )
        return candidates

    # --- Map-Based Discovery ---

    async def get_map_pins(
        self,
        *,
        town_slug: str,
        min_lat: float | None = None,
        max_lat: float | None = None,
        min_lng: float | None = None,
        max_lng: float | None = None,
        lat: float | None = None,
        lng: float | None = None,
        radius_m: float | None = None,
        area_slug: str | None = None,
        category_id: UUID | None = None,
        limit: int = 100,
    ) -> list[MapPinResponse]:
        town = await self._resolve_town(town_slug)

        bbox_vals = (min_lat, max_lat, min_lng, max_lng)
        if any(v is not None for v in bbox_vals):
            if not all(v is not None for v in bbox_vals):
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="All four bounding box parameters are required together.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            assert (
                min_lat is not None
                and max_lat is not None
                and min_lng is not None
                and max_lng is not None
            )
            if min_lat >= max_lat or min_lng >= max_lng:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="Invalid map bounding box: min must be less than max.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        geom_expr = func.ST_GeomFromWKB(func.ST_AsBinary(Business.location), 4326)
        lat_col = ST_Y(geom_expr).label("lat")
        lng_col = ST_X(geom_expr).label("lng")

        conds = [
            Business.town_id == town.id,
            Business.status == BusinessStatus.PUBLISHED,
            Business.deleted_at.is_(None),
        ]

        if (
            min_lat is not None
            and max_lat is not None
            and min_lng is not None
            and max_lng is not None
        ):
            envelope = func.ST_MakeEnvelope(min_lng, min_lat, max_lng, max_lat, 4326)
            conds.append(func.ST_Intersects(geom_expr, envelope))

        if lat is not None and lng is not None and radius_m is not None:
            origin = func.ST_GeogFromText(wkt_point(lng, lat))
            conds.append(ST_DWithin(Business.location, origin, radius_m))

        if area_slug:
            area = (
                await self.session.execute(
                    select(Area).where(Area.town_id == town.id, Area.slug == area_slug)
                )
            ).scalar_one_or_none()
            if area is None:
                return []
            conds.append(Business.area_id == area.id)

        stmt = select(Business, lat_col, lng_col).where(*conds)
        if category_id is not None:
            stmt = stmt.join(BusinessCategory, BusinessCategory.business_id == Business.id).where(
                BusinessCategory.category_id == category_id
            )
        rows = (await self.session.execute(stmt.limit(limit))).all()

        pins: list[MapPinResponse] = []
        for row in rows:
            b: Business = row[0]
            r_lat = float(row[1])
            r_lng = float(row[2])
            pins.append(
                MapPinResponse(
                    id=b.id,
                    slug=b.slug,
                    name_en=b.name_en,
                    name_te=b.name_te,
                    lat=r_lat,
                    lng=r_lng,
                    is_verified=b.is_verified,
                    landmark_en=b.landmark_en,
                    directions_url=(
                        f"https://www.google.com/maps/dir/?api=1&destination={r_lat},{r_lng}"
                    ),
                )
            )
        return pins
