import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import status
from geoalchemy2.functions import ST_X, ST_Y
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.catalog.models import Category
from app.modules.engagement.models import AnalyticsEvent, AnalyticsEventType
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.listings.discoverability import DiscoverabilityService
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessInvitation,
    BusinessMedia,
    BusinessMembership,
    BusinessServiceArea,
    BusinessServiceProduct,
    BusinessStatus,
    CatalogItemType,
    InvitationStatus,
    MediaStatus,
    MediaType,
    MembershipRole,
    Offer,
    OfferStatus,
    VerificationMethod,
    VerificationRecord,
    VerificationStatus,
)
from app.modules.listings.schemas import (
    BusinessCreateRequest,
    BusinessDiscoverabilityUpdateRequest,
    BusinessDraftCreateRequest,
    BusinessHourInput,
    BusinessHourResponse,
    BusinessIdentityUpdateRequest,
    BusinessLocationUpdateRequest,
    BusinessPresenceUpdateRequest,
    BusinessResponse,
    BusinessTagResponse,
    BusinessUpdateRequest,
    CatalogItemCreateRequest,
    CatalogItemResponse,
    CategoryAttributeResponse,
    CompletenessItem,
    CompletenessReport,
    EngagementSummaryResponse,
    LocationPoint,
    MediaResponse,
    MediaUpdateRequest,
    OfferCreateRequest,
    OnboardingStateResponse,
    ServiceAreaResponse,
    StaffInvitationResponse,
    StaffInviteRequest,
    SubscriptionSummaryResponse,
    TeamMemberResponse,
    TeamOverviewResponse,
)
from app.modules.maps.service import MapService
from app.modules.moderation.models import AuditLog
from app.modules.monetization.models import Subscription, SubscriptionPlan
from app.modules.search.indexer import reindex_business
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point

SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def _slugify(name: str) -> str:
    base = SLUG_CLEAN_RE.sub("-", name.lower()).strip("-")[:80] or "business"
    return f"{base}-{uuid4().hex[:6]}"


class BusinessService:
    """Domain service for merchant onboarding, business management, and moderation states."""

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

    async def _extract_location(self, business_id: UUID) -> LocationPoint | None:
        row = (
            await self.session.execute(
                select(
                    ST_Y(func.ST_GeomFromWKB(func.ST_AsBinary(Business.location))),
                    ST_X(func.ST_GeomFromWKB(func.ST_AsBinary(Business.location))),
                ).where(Business.id == business_id)
            )
        ).first()
        if row is None or row[0] is None or row[1] is None:
            return None
        return LocationPoint(lat=float(row[0]), lng=float(row[1]))

    async def compute_completeness(self, business: Business) -> CompletenessReport:
        cat_count = (
            await self.session.execute(
                select(func.count())
                .select_from(BusinessCategory)
                .where(BusinessCategory.business_id == business.id)
            )
        ).scalar_one()
        hours_count = (
            await self.session.execute(
                select(func.count())
                .select_from(BusinessHour)
                .where(BusinessHour.business_id == business.id)
            )
        ).scalar_one()
        media_count = (
            await self.session.execute(
                select(func.count())
                .select_from(BusinessMedia)
                .where(BusinessMedia.business_id == business.id)
            )
        ).scalar_one()
        items_count = (
            await self.session.execute(
                select(func.count())
                .select_from(BusinessServiceProduct)
                .where(BusinessServiceProduct.business_id == business.id)
            )
        ).scalar_one()

        checks = [
            CompletenessItem(
                key="basic_info",
                label="Business name & description",
                completed=bool(business.name_en and business.short_description_en),
            ),
            CompletenessItem(
                key="bilingual",
                label="Telugu name or description",
                completed=bool(business.name_te or business.short_description_te),
            ),
            CompletenessItem(
                key="location",
                label="Address, landmark & map pin",
                completed=bool(business.address_line_en and business.location is not None),
            ),
            CompletenessItem(
                key="categories",
                label="At least one category",
                completed=cat_count > 0,
            ),
            CompletenessItem(
                key="contact",
                label="Phone or WhatsApp contact",
                completed=bool(business.primary_phone or business.whatsapp_phone),
            ),
            CompletenessItem(
                key="hours",
                label="Opening hours configured",
                completed=hours_count > 0,
            ),
            CompletenessItem(
                key="media",
                label="Business photos uploaded",
                completed=media_count > 0,
            ),
            CompletenessItem(
                key="catalog",
                label="Products or services added",
                completed=items_count > 0,
            ),
        ]
        completed_count = sum(1 for item in checks if item.completed)
        score = round((completed_count / len(checks)) * 100)
        return CompletenessReport(score=score, items=checks)

    async def to_response(self, business: Business) -> BusinessResponse:
        cat_rows = (
            await self.session.execute(
                select(BusinessCategory.category_id, BusinessCategory.is_primary)
                .where(BusinessCategory.business_id == business.id)
                .order_by(BusinessCategory.is_primary.desc())
            )
        ).all()
        cat_ids = [row[0] for row in cat_rows]
        primary_cat_id = next(
            (row[0] for row in cat_rows if row[1]), cat_ids[0] if cat_ids else None
        )
        secondary_cat_ids = [cid for cid in cat_ids if cid != primary_cat_id]
        loc = await self._extract_location(business.id)
        completeness = await self.compute_completeness(business)
        return BusinessResponse(
            id=business.id,
            town_id=business.town_id,
            area_id=business.area_id,
            slug=business.slug,
            name_en=business.name_en,
            name_te=business.name_te,
            short_description_en=business.short_description_en,
            short_description_te=business.short_description_te,
            address_line_en=business.address_line_en,
            address_line_te=business.address_line_te,
            landmark_en=business.landmark_en,
            landmark_te=business.landmark_te,
            status=business.status,
            primary_phone=business.primary_phone,
            secondary_phone=business.secondary_phone,
            whatsapp_phone=business.whatsapp_phone,
            email=business.email,
            website_url=business.website_url,
            social_links=business.social_links or {},
            onboarding_step=business.onboarding_step,
            has_physical_premises=business.has_physical_premises,
            price_range=business.price_range,
            payment_methods=list(business.payment_methods or []),
            attributes=dict(business.attributes or {}),
            location=loc,
            category_ids=cat_ids,
            primary_category_id=primary_cat_id,
            secondary_category_ids=secondary_cat_ids,
            is_verified=business.is_verified,
            verified_at=business.verified_at,
            completeness=completeness,
            created_at=business.created_at,
            updated_at=business.updated_at,
        )

    async def _validate_town_area_categories(
        self,
        *,
        town_id: UUID,
        area_id: UUID | None,
        category_ids: list[UUID] | None,
    ) -> None:
        town = await self.session.get(Town, town_id)
        if town is None or not town.is_active:
            raise AppError(
                code="NOT_FOUND",
                message="Selected town not found or inactive.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if area_id is not None:
            area = await self.session.get(Area, area_id)
            if area is None or area.town_id != town_id:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="Selected area does not belong to the chosen town.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        if category_ids is not None:
            unique_ids = list(dict.fromkeys(category_ids))
            found = (
                await self.session.execute(
                    select(func.count())
                    .select_from(Category)
                    .where(Category.id.in_(unique_ids), Category.is_active.is_(True))
                )
            ).scalar_one()
            if found != len(unique_ids):
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="One or more selected categories are invalid.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

    async def create_business(
        self, *, owner: User, payload: BusinessCreateRequest
    ) -> BusinessResponse:
        await self._validate_town_area_categories(
            town_id=payload.town_id,
            area_id=payload.area_id,
            category_ids=payload.category_ids,
        )

        # New business ALWAYS starts as DRAFT — never published without moderator approval
        business = Business(
            town_id=payload.town_id,
            area_id=payload.area_id,
            slug=_slugify(payload.name_en),
            name_en=payload.name_en.strip(),
            name_te=payload.name_te.strip() if payload.name_te else None,
            short_description_en=payload.short_description_en,
            short_description_te=payload.short_description_te,
            address_line_en=payload.address_line_en,
            address_line_te=payload.address_line_te,
            landmark_en=payload.landmark_en,
            landmark_te=payload.landmark_te,
            status=BusinessStatus.DRAFT,
            primary_phone=payload.primary_phone or owner.phone_e164,
            secondary_phone=payload.secondary_phone,
            whatsapp_phone=payload.whatsapp_phone,
            website_url=payload.website_url,
            social_links=payload.social_links,
            location=wkt_point(payload.location.lng, payload.location.lat),
            is_verified=False,
        )
        self.session.add(business)
        await self.session.flush()

        for idx, cat_id in enumerate(dict.fromkeys(payload.category_ids)):
            self.session.add(
                BusinessCategory(business_id=business.id, category_id=cat_id, is_primary=(idx == 0))
            )

        self.session.add(
            BusinessMembership(
                business_id=business.id,
                user_id=owner.id,
                role=MembershipRole.OWNER,
                is_active=True,
            )
        )
        existing_role = (
            await self.session.execute(
                select(UserRole).where(
                    UserRole.user_id == owner.id,
                    UserRole.role == UserRoleType.BUSINESS_OWNER,
                    UserRole.town_id.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing_role is None:
            self.session.add(
                UserRole(user_id=owner.id, role=UserRoleType.BUSINESS_OWNER, town_id=None)
            )

        await self.session.flush()
        await reindex_business(self.session, business.id)
        await self.session.refresh(business)
        await self._audit(
            action="business.created",
            entity_type="business",
            entity_id=business.id,
            actor_user_id=owner.id,
            town_id=business.town_id,
            after_state={"status": business.status.value},
        )
        return await self.to_response(business)

    async def list_user_businesses(self, user_id: UUID) -> list[BusinessResponse]:
        businesses = list(
            (
                await self.session.execute(
                    select(Business)
                    .join(BusinessMembership, BusinessMembership.business_id == Business.id)
                    .where(
                        BusinessMembership.user_id == user_id,
                        BusinessMembership.is_active.is_(True),
                        Business.deleted_at.is_(None),
                    )
                    .order_by(Business.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [await self.to_response(b) for b in businesses]

    async def get_business_or_404(self, business_id: UUID) -> Business:
        biz = await self.session.get(Business, business_id)
        if biz is None or biz.deleted_at is not None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return biz

    async def update_business(
        self, *, business_id: UUID, actor_user_id: UUID, payload: BusinessUpdateRequest
    ) -> BusinessResponse:
        biz = await self.get_business_or_404(business_id)
        await self._validate_town_area_categories(
            town_id=biz.town_id,
            area_id=payload.area_id,
            category_ids=payload.category_ids,
        )

        updates = payload.model_dump(exclude_unset=True)
        category_ids = updates.pop("category_ids", None)
        primary_category_id = updates.pop("primary_category_id", None)
        secondary_category_ids = updates.pop("secondary_category_ids", None)
        location = updates.pop("location", None)
        attributes = updates.pop("attributes", None)

        if primary_category_id is not None:
            merged_cats = [primary_category_id] + [
                cid for cid in (secondary_category_ids or []) if cid != primary_category_id
            ]
            if len(merged_cats) > 5:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="A business can have at most 5 categories in total.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            await self._validate_town_area_categories(
                town_id=biz.town_id, area_id=None, category_ids=merged_cats
            )
            category_ids = merged_cats

        for field, value in updates.items():
            if field == "price_range" and value is not None:
                setattr(biz, field, value.value if hasattr(value, "value") else str(value))
            else:
                setattr(biz, field, value)
        if location is not None:
            biz.location = wkt_point(location["lng"], location["lat"])

        if category_ids is not None:
            await self.session.execute(
                delete(BusinessCategory).where(BusinessCategory.business_id == biz.id)
            )
            for idx, cat_id in enumerate(dict.fromkeys(category_ids)):
                self.session.add(
                    BusinessCategory(business_id=biz.id, category_id=cat_id, is_primary=(idx == 0))
                )
            await self.session.flush()

        if attributes is not None:
            active_cat_ids = list(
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
            biz.attributes = await DiscoverabilityService(
                self.session
            ).validate_business_attributes(category_ids=active_cat_ids, attributes=attributes)

        await self.session.flush()
        await reindex_business(self.session, biz.id)
        await self.session.refresh(biz)
        await self._audit(
            action="business.updated",
            entity_type="business",
            entity_id=biz.id,
            actor_user_id=actor_user_id,
            town_id=biz.town_id,
            after_state={"updated_fields": sorted(updates.keys())},
        )
        return await self.to_response(biz)

    async def submit_for_review(self, *, business_id: UUID, actor: User) -> BusinessResponse:
        biz = await self.get_business_or_404(business_id)
        if actor.phone_verified_at is None:
            raise AppError(
                code="PHONE_NOT_VERIFIED",
                message="Verify your phone number via OTP before submitting for review.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if biz.status not in (BusinessStatus.DRAFT, BusinessStatus.SUSPENDED):
            raise AppError(
                code="INVALID_STATE",
                message=f"Business in status '{biz.status.value}' cannot be submitted.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if biz.has_physical_premises and biz.location is None:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Pin your business location on the map before submitting for review.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        biz.status = BusinessStatus.PENDING_REVIEW
        self.session.add(
            VerificationRecord(
                town_id=biz.town_id,
                business_id=biz.id,
                submitted_by_user_id=actor.id,
                verification_method=VerificationMethod.PHONE_OTP,
                status=VerificationStatus.PENDING,
            )
        )
        await self.session.flush()
        await self.session.refresh(biz)
        await self._audit(
            action="business.submitted_for_review",
            entity_type="business",
            entity_id=biz.id,
            actor_user_id=actor.id,
            town_id=biz.town_id,
            after_state={"status": biz.status.value},
        )
        return await self.to_response(biz)

    async def moderate_business(
        self,
        *,
        business_id: UUID,
        moderator_id: UUID,
        decision: str,
        notes: str | None = None,
    ) -> BusinessResponse:
        biz = await self.get_business_or_404(business_id)
        if biz.status != BusinessStatus.PENDING_REVIEW:
            raise AppError(
                code="INVALID_STATE",
                message="Only pending_review businesses can be moderated.",
                status_code=status.HTTP_409_CONFLICT,
            )
        now = datetime.now(UTC)
        auto_approved_tags = 0
        if decision == "approve":
            biz.status = BusinessStatus.PUBLISHED
            biz.is_verified = True
            biz.verified_at = now
            v_status = VerificationStatus.APPROVED
            auto_approved_tags = await DiscoverabilityService(
                self.session
            ).approve_pending_tags_for_business(biz.id)
        else:
            biz.status = BusinessStatus.DRAFT
            v_status = VerificationStatus.REJECTED

        self.session.add(
            VerificationRecord(
                town_id=biz.town_id,
                business_id=biz.id,
                reviewed_by_user_id=moderator_id,
                verification_method=VerificationMethod.CLAIM,
                status=v_status,
                notes=notes,
                reviewed_at=now,
            )
        )
        await self.session.flush()
        await reindex_business(self.session, biz.id)
        await self.session.refresh(biz)
        await self._audit(
            action=f"business.moderation.{decision}",
            entity_type="business",
            entity_id=biz.id,
            actor_user_id=moderator_id,
            town_id=biz.town_id,
            after_state={
                "status": biz.status.value,
                "is_verified": biz.is_verified,
                "auto_approved_tags": auto_approved_tags,
            },
            reason=notes,
        )
        return await self.to_response(biz)

    # --- Hours ---
    async def list_hours(self, business_id: UUID) -> list[BusinessHour]:
        return list(
            (
                await self.session.execute(
                    select(BusinessHour)
                    .where(BusinessHour.business_id == business_id)
                    .order_by(BusinessHour.day_of_week, BusinessHour.open_time)
                )
            )
            .scalars()
            .all()
        )

    async def replace_hours(
        self, *, business_id: UUID, hours: list[BusinessHourInput]
    ) -> list[BusinessHour]:
        await self.session.execute(
            delete(BusinessHour).where(BusinessHour.business_id == business_id)
        )
        created = [
            BusinessHour(
                business_id=business_id,
                day_of_week=h.day_of_week,
                open_time=h.open_time,
                close_time=h.close_time,
                is_closed=h.is_closed,
                is_24_hours=h.is_24_hours,
            )
            for h in hours
        ]
        self.session.add_all(created)
        await self.session.flush()
        await reindex_business(self.session, business_id)
        return created

    # --- Products & Services ---
    async def list_catalog_items(
        self, business_id: UUID, item_type: CatalogItemType | None = None
    ) -> list[BusinessServiceProduct]:
        stmt = select(BusinessServiceProduct).where(
            BusinessServiceProduct.business_id == business_id
        )
        if item_type is not None:
            stmt = stmt.where(BusinessServiceProduct.item_type == item_type)
        stmt = stmt.order_by(BusinessServiceProduct.sort_order, BusinessServiceProduct.created_at)
        return list((await self.session.execute(stmt)).scalars().all())

    async def create_catalog_item(
        self, *, business_id: UUID, payload: CatalogItemCreateRequest
    ) -> BusinessServiceProduct:
        item = BusinessServiceProduct(
            business_id=business_id,
            item_type=payload.item_type,
            name_en=payload.name_en.strip(),
            name_te=payload.name_te.strip() if payload.name_te else None,
            description_en=payload.description_en,
            description_te=payload.description_te,
            price_paise=payload.price_paise,
            is_available=payload.is_available,
            sort_order=payload.sort_order,
        )
        self.session.add(item)
        await self.session.flush()
        await reindex_business(self.session, business_id)
        return item

    async def bulk_create_catalog_items(
        self, *, business_id: UUID, payloads: list[CatalogItemCreateRequest]
    ) -> list[BusinessServiceProduct]:
        created: list[BusinessServiceProduct] = []
        for idx, payload in enumerate(payloads):
            item = BusinessServiceProduct(
                business_id=business_id,
                item_type=payload.item_type,
                name_en=payload.name_en.strip(),
                name_te=payload.name_te.strip() if payload.name_te else None,
                description_en=payload.description_en.strip() if payload.description_en else None,
                description_te=payload.description_te.strip() if payload.description_te else None,
                price_paise=payload.price_paise,
                is_available=payload.is_available,
                sort_order=payload.sort_order or idx,
            )
            self.session.add(item)
            created.append(item)
        if created:
            await self.session.flush()
            await reindex_business(self.session, business_id)
        return created

    async def delete_catalog_item(self, *, business_id: UUID, item_id: UUID) -> None:
        item = (
            await self.session.execute(
                select(BusinessServiceProduct).where(
                    BusinessServiceProduct.id == item_id,
                    BusinessServiceProduct.business_id == business_id,
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise AppError(
                code="NOT_FOUND",
                message="Catalog item not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        await self.session.delete(item)
        await self.session.flush()
        await reindex_business(self.session, business_id)

    # --- Media ---
    async def list_media(self, business_id: UUID) -> list[BusinessMedia]:
        return list(
            (
                await self.session.execute(
                    select(BusinessMedia)
                    .where(BusinessMedia.business_id == business_id)
                    .order_by(BusinessMedia.sort_order, BusinessMedia.created_at.desc())
                )
            )
            .scalars()
            .all()
        )

    async def record_media(
        self,
        *,
        business_id: UUID,
        storage_key: str,
        mime_type: str,
        size_bytes: int,
        media_type: MediaType = MediaType.PHOTO,
        is_cover: bool = False,
        width_px: int | None = None,
        height_px: int | None = None,
        storage_provider: str = "local",
        is_private: bool = False,
    ) -> BusinessMedia:
        if is_cover or media_type == MediaType.COVER:
            existing_covers = list(
                (
                    await self.session.execute(
                        select(BusinessMedia).where(
                            BusinessMedia.business_id == business_id,
                            BusinessMedia.is_cover.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for c in existing_covers:
                c.is_cover = False

        media = BusinessMedia(
            business_id=business_id,
            media_type=media_type,
            storage_key=storage_key,
            storage_provider=storage_provider,
            mime_type=mime_type,
            size_bytes=size_bytes,
            width_px=width_px,
            height_px=height_px,
            is_private=is_private or (media_type == MediaType.DOCUMENT),
            status=MediaStatus.READY,
            is_cover=is_cover or (media_type == MediaType.COVER),
        )
        self.session.add(media)
        await self.session.flush()
        await reindex_business(self.session, business_id)
        return media

    async def update_media(
        self, *, business_id: UUID, media_id: UUID, payload: MediaUpdateRequest
    ) -> BusinessMedia:
        media = (
            await self.session.execute(
                select(BusinessMedia).where(
                    BusinessMedia.id == media_id,
                    BusinessMedia.business_id == business_id,
                )
            )
        ).scalar_one_or_none()
        if media is None:
            raise AppError(
                code="NOT_FOUND",
                message="Media item not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if payload.is_cover:
            others = list(
                (
                    await self.session.execute(
                        select(BusinessMedia).where(
                            BusinessMedia.business_id == business_id,
                            BusinessMedia.id != media_id,
                            BusinessMedia.is_cover.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for other in others:
                other.is_cover = False
            media.is_cover = True
        elif payload.is_cover is False:
            media.is_cover = False
        if payload.media_type is not None:
            media.media_type = payload.media_type
            media.is_private = payload.media_type == MediaType.DOCUMENT
        if payload.sort_order is not None:
            media.sort_order = payload.sort_order
        await self.session.flush()
        await reindex_business(self.session, business_id)
        return media

    async def delete_media(self, *, business_id: UUID, media_id: UUID) -> None:
        media = (
            await self.session.execute(
                select(BusinessMedia).where(
                    BusinessMedia.id == media_id,
                    BusinessMedia.business_id == business_id,
                )
            )
        ).scalar_one_or_none()
        if media is None:
            raise AppError(
                code="NOT_FOUND",
                message="Media item not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        await self.session.delete(media)
        await self.session.flush()
        await reindex_business(self.session, business_id)

    # --- Offers ---
    async def list_offers(self, business_id: UUID) -> list[Offer]:
        return list(
            (
                await self.session.execute(
                    select(Offer)
                    .where(Offer.business_id == business_id)
                    .order_by(Offer.starts_at.desc())
                )
            )
            .scalars()
            .all()
        )

    async def create_offer(self, *, business_id: UUID, payload: OfferCreateRequest) -> Offer:
        biz = await self.get_business_or_404(business_id)
        # Offers start as DRAFT until approved by an authorized moderator/admin
        offer = Offer(
            town_id=biz.town_id,
            business_id=biz.id,
            title_en=payload.title_en.strip(),
            title_te=payload.title_te.strip() if payload.title_te else None,
            description_en=payload.description_en,
            description_te=payload.description_te,
            status=OfferStatus.DRAFT,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
        )
        self.session.add(offer)
        await self.session.flush()
        return offer

    # --- Team & Invitations ---
    async def get_team(self, business_id: UUID) -> TeamOverviewResponse:
        rows = (
            await self.session.execute(
                select(BusinessMembership, User)
                .join(User, User.id == BusinessMembership.user_id)
                .where(BusinessMembership.business_id == business_id)
                .order_by(BusinessMembership.created_at)
            )
        ).all()
        invites = list(
            (
                await self.session.execute(
                    select(BusinessInvitation)
                    .where(BusinessInvitation.business_id == business_id)
                    .order_by(BusinessInvitation.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return TeamOverviewResponse(
            members=[
                TeamMemberResponse(
                    membership_id=m.id,
                    user_id=u.id,
                    full_name=u.full_name,
                    phone_e164=u.phone_e164,
                    email=u.email,
                    role=m.role,
                    is_active=m.is_active,
                )
                for m, u in rows
            ],
            invitations=[
                StaffInvitationResponse(
                    id=inv.id,
                    invited_phone_e164=inv.invited_phone_e164,
                    invited_email=inv.invited_email,
                    role=inv.role,
                    status=inv.status,
                    expires_at=inv.expires_at,
                )
                for inv in invites
            ],
        )

    async def invite_staff(
        self, *, business_id: UUID, inviter_id: UUID, payload: StaffInviteRequest
    ) -> BusinessInvitation:
        inv = BusinessInvitation(
            business_id=business_id,
            invited_by_user_id=inviter_id,
            invited_phone_e164=payload.invited_phone_e164,
            invited_email=payload.invited_email.strip().lower() if payload.invited_email else None,
            role=payload.role,
            status=InvitationStatus.PENDING,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
        self.session.add(inv)
        await self.session.flush()
        await self._audit(
            action="business.staff_invited",
            entity_type="business_invitation",
            entity_id=inv.id,
            actor_user_id=inviter_id,
            after_state={"business_id": str(business_id), "role": payload.role.value},
        )
        return inv

    # --- Engagement & Subscription (Read-Only, No Payments Yet) ---
    async def get_engagement_summary(self, business_id: UUID) -> EngagementSummaryResponse:
        rows = (
            await self.session.execute(
                select(AnalyticsEvent.event_type, func.count())
                .where(AnalyticsEvent.business_id == business_id)
                .group_by(AnalyticsEvent.event_type)
            )
        ).all()
        counts = {row[0]: int(row[1]) for row in rows}
        return EngagementSummaryResponse(
            profile_views=counts.get(AnalyticsEventType.PROFILE_VIEW, 0),
            call_clicks=counts.get(AnalyticsEventType.CALL_CLICK, 0),
            whatsapp_clicks=counts.get(AnalyticsEventType.WHATSAPP_CLICK, 0),
            directions_clicks=counts.get(AnalyticsEventType.DIRECTIONS_CLICK, 0),
            share_clicks=counts.get(AnalyticsEventType.SHARE_CLICK, 0),
            offer_views=counts.get(AnalyticsEventType.OFFER_VIEW, 0),
        )

    async def get_subscription_summary(self, business_id: UUID) -> SubscriptionSummaryResponse:
        active_sub = (
            await self.session.execute(
                select(Subscription)
                .where(Subscription.business_id == business_id)
                .order_by(Subscription.ends_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        plans = list(
            (
                await self.session.execute(
                    select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True))
                )
            )
            .scalars()
            .all()
        )
        return SubscriptionSummaryResponse(
            current_tier="Free Listing" if active_sub is None else "Subscribed",
            status="active" if active_sub is None else active_sub.status.value,
            payment_integration_enabled=False,
            ends_at=active_sub.ends_at if active_sub else None,
            available_plans=[
                {
                    "code": p.code,
                    "name_en": p.name_en,
                    "name_te": p.name_te,
                    "duration_days": p.duration_days,
                    "base_price_paise": p.base_price_paise,
                    "features": p.features,
                }
                for p in plans
            ],
        )

    # --- 4-Step Business Onboarding Wizard ---

    async def create_draft(
        self, *, owner: User, payload: BusinessDraftCreateRequest
    ) -> OnboardingStateResponse:
        cat_ids = [payload.primary_category_id] + [
            cid for cid in payload.secondary_category_ids if cid != payload.primary_category_id
        ]
        if len(cat_ids) > 5:
            raise AppError(
                code="VALIDATION_ERROR",
                message="A business can have at most 5 categories in total.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        await self._validate_town_area_categories(
            town_id=payload.town_id, area_id=None, category_ids=cat_ids
        )

        business = Business(
            town_id=payload.town_id,
            slug=_slugify(payload.name_en),
            name_en=payload.name_en.strip(),
            name_te=payload.name_te.strip() if payload.name_te else None,
            short_description_en=payload.short_description_en.strip(),
            short_description_te=(
                payload.short_description_te.strip() if payload.short_description_te else None
            ),
            status=BusinessStatus.DRAFT,
            primary_phone=payload.primary_phone,
            email=payload.email,
            onboarding_step=2,
            has_physical_premises=True,
            is_verified=False,
        )
        self.session.add(business)
        await self.session.flush()

        for idx, cid in enumerate(dict.fromkeys(cat_ids)):
            self.session.add(
                BusinessCategory(business_id=business.id, category_id=cid, is_primary=(idx == 0))
            )
        self.session.add(
            BusinessMembership(
                business_id=business.id,
                user_id=owner.id,
                role=MembershipRole.OWNER,
                is_active=True,
            )
        )
        existing_role = (
            await self.session.execute(
                select(UserRole).where(
                    UserRole.user_id == owner.id,
                    UserRole.role == UserRoleType.BUSINESS_OWNER,
                    UserRole.town_id.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing_role is None:
            self.session.add(
                UserRole(user_id=owner.id, role=UserRoleType.BUSINESS_OWNER, town_id=None)
            )

        await self.session.flush()
        await reindex_business(self.session, business.id)
        await self._audit(
            action="business.draft_created",
            entity_type="business",
            entity_id=business.id,
            actor_user_id=owner.id,
            town_id=business.town_id,
            after_state={"status": business.status.value, "onboarding_step": 2},
        )
        return await self.get_onboarding_state(business.id)

    async def get_onboarding_state(self, business_id: UUID) -> OnboardingStateResponse:
        biz = await self.get_business_or_404(business_id)
        await self.session.refresh(biz)
        biz_resp = await self.to_response(biz)
        disc_svc = DiscoverabilityService(self.session)

        sa_rows = list(
            (
                await self.session.execute(
                    select(BusinessServiceArea)
                    .where(BusinessServiceArea.business_id == business_id)
                    .order_by(BusinessServiceArea.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        bt_rows = await disc_svc.list_business_tags(business_id)
        items = await self.list_catalog_items(business_id)
        hours = await self.list_hours(business_id)
        media = await self.list_media(business_id)
        attr_defs = await disc_svc.list_attributes_for_categories(biz_resp.category_ids)

        def _to_item_resp(i: BusinessServiceProduct) -> CatalogItemResponse:
            return CatalogItemResponse(
                id=i.id,
                item_type=i.item_type,
                name_en=i.name_en,
                name_te=i.name_te,
                description_en=i.description_en,
                description_te=i.description_te,
                price_paise=i.price_paise,
                currency_code=i.currency_code,
                is_available=i.is_available,
                sort_order=i.sort_order,
            )

        return OnboardingStateResponse(
            business=biz_resp,
            service_areas=[
                ServiceAreaResponse(
                    id=sa.id,
                    town_id=sa.town_id,
                    area_id=sa.area_id,
                    radius_km=float(sa.radius_km) if sa.radius_km is not None else None,
                    notes=sa.notes,
                )
                for sa in sa_rows
            ],
            tags=[
                BusinessTagResponse(
                    tag_id=tag.id,
                    slug=tag.slug,
                    name_en=tag.name_en,
                    name_te=tag.name_te,
                    transliterations=list(tag.transliterations or []),
                    status=bt.status,
                )
                for bt, tag in bt_rows
            ],
            services=[_to_item_resp(i) for i in items if i.item_type == CatalogItemType.SERVICE],
            specialties=[
                _to_item_resp(i) for i in items if i.item_type == CatalogItemType.SPECIALTY
            ],
            products=[_to_item_resp(i) for i in items if i.item_type == CatalogItemType.PRODUCT],
            hours=[
                BusinessHourResponse(
                    id=h.id,
                    day_of_week=h.day_of_week,
                    open_time=h.open_time,
                    close_time=h.close_time,
                    is_closed=h.is_closed,
                    is_24_hours=h.is_24_hours,
                )
                for h in hours
            ],
            media=[
                MediaResponse(
                    id=m.id,
                    media_type=m.media_type,
                    storage_key=m.storage_key,
                    storage_provider=m.storage_provider,
                    mime_type=m.mime_type,
                    size_bytes=m.size_bytes,
                    width_px=m.width_px,
                    height_px=m.height_px,
                    is_private=m.is_private,
                    status=m.status,
                    is_cover=m.is_cover,
                    sort_order=m.sort_order,
                )
                for m in media
            ],
            category_attributes=[
                CategoryAttributeResponse(
                    id=a.id,
                    category_id=a.category_id,
                    key=a.key,
                    label_en=a.label_en,
                    label_te=a.label_te,
                    value_type=a.value_type,
                    options=a.options,
                    is_filterable=a.is_filterable,
                    is_required=a.is_required,
                    validation_rules=dict(a.validation_rules or {}),
                    is_active=a.is_active,
                    sort_order=a.sort_order,
                )
                for a in attr_defs
            ],
        )

    async def update_identity(
        self,
        *,
        business_id: UUID,
        actor_user_id: UUID,
        payload: BusinessIdentityUpdateRequest,
    ) -> OnboardingStateResponse:
        biz = await self.get_business_or_404(business_id)
        cat_ids = [payload.primary_category_id] + [
            cid for cid in payload.secondary_category_ids if cid != payload.primary_category_id
        ]
        if len(cat_ids) > 5:
            raise AppError(
                code="VALIDATION_ERROR",
                message="A business can have at most 5 categories in total.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        await self._validate_town_area_categories(
            town_id=biz.town_id, area_id=None, category_ids=cat_ids
        )

        biz.name_en = payload.name_en.strip()
        biz.name_te = payload.name_te.strip() if payload.name_te else None
        biz.short_description_en = payload.short_description_en.strip()
        biz.short_description_te = (
            payload.short_description_te.strip() if payload.short_description_te else None
        )
        biz.primary_phone = payload.primary_phone
        biz.email = payload.email
        biz.onboarding_step = max(biz.onboarding_step, 2)

        await self.session.execute(
            delete(BusinessCategory).where(BusinessCategory.business_id == biz.id)
        )
        for idx, cid in enumerate(dict.fromkeys(cat_ids)):
            self.session.add(
                BusinessCategory(business_id=biz.id, category_id=cid, is_primary=(idx == 0))
            )

        await self.session.flush()
        await reindex_business(self.session, biz.id)
        await self._audit(
            action="business.identity_updated",
            entity_type="business",
            entity_id=biz.id,
            actor_user_id=actor_user_id,
            town_id=biz.town_id,
            after_state={"primary_category_id": str(payload.primary_category_id)},
        )
        return await self.get_onboarding_state(biz.id)

    async def update_location(
        self,
        *,
        business_id: UUID,
        actor_user_id: UUID,
        payload: BusinessLocationUpdateRequest,
    ) -> OnboardingStateResponse:
        biz = await self.get_business_or_404(business_id)
        target_town_id = payload.town_id or biz.town_id
        if target_town_id != biz.town_id and biz.status != BusinessStatus.DRAFT:
            raise AppError(
                code="FORBIDDEN",
                message="Cannot change town after business submission.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        await self._validate_town_area_categories(
            town_id=target_town_id, area_id=payload.area_id, category_ids=None
        )

        if payload.location is not None:
            validation = await MapService(self.session).validate_point_in_town(
                town_id=target_town_id, lat=payload.location.lat, lng=payload.location.lng
            )
            if not validation.valid:
                raise AppError(
                    code="LOCATION_OUT_OF_TOWN_BOUNDARY",
                    message=validation.message,
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        # Validate all service coverage areas belong to target_town_id
        for sa in payload.service_areas:
            if sa.area_id is not None:
                area = await self.session.get(Area, sa.area_id)
                if area is None or area.town_id != target_town_id:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message="All service coverage areas must belong to the selected town.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )

        biz.town_id = target_town_id
        biz.area_id = payload.area_id
        biz.address_line_en = payload.address_line_en.strip() if payload.address_line_en else None
        biz.address_line_te = payload.address_line_te.strip() if payload.address_line_te else None
        biz.landmark_en = payload.landmark_en.strip() if payload.landmark_en else None
        biz.landmark_te = payload.landmark_te.strip() if payload.landmark_te else None
        biz.has_physical_premises = payload.has_physical_premises
        if payload.location is not None:
            biz.location = wkt_point(payload.location.lng, payload.location.lat)
        elif not payload.has_physical_premises:
            biz.location = None
        biz.onboarding_step = max(biz.onboarding_step, 3)

        await self.session.execute(
            delete(BusinessServiceArea).where(BusinessServiceArea.business_id == biz.id)
        )
        seen_area_ids: set[UUID] = set()
        for sa in payload.service_areas:
            if sa.area_id is not None:
                if sa.area_id in seen_area_ids:
                    continue
                seen_area_ids.add(sa.area_id)
            self.session.add(
                BusinessServiceArea(
                    business_id=biz.id,
                    town_id=target_town_id,
                    area_id=sa.area_id,
                    radius_km=sa.radius_km,
                    notes=sa.notes.strip() if sa.notes else None,
                )
            )

        await self.session.flush()
        await reindex_business(self.session, biz.id)
        await self._audit(
            action="business.location_updated",
            entity_type="business",
            entity_id=biz.id,
            actor_user_id=actor_user_id,
            town_id=biz.town_id,
            after_state={
                "has_physical_premises": biz.has_physical_premises,
                "service_areas_count": len(payload.service_areas),
            },
        )
        return await self.get_onboarding_state(biz.id)

    async def update_discoverability(
        self,
        *,
        business_id: UUID,
        actor_user_id: UUID,
        payload: BusinessDiscoverabilityUpdateRequest,
    ) -> OnboardingStateResponse:
        biz = await self.get_business_or_404(business_id)
        disc_svc = DiscoverabilityService(self.session)

        await disc_svc.sync_business_tags(
            business=biz,
            actor_user_id=actor_user_id,
            tag_ids=payload.tag_ids,
            suggested_keywords=[s.model_dump() for s in payload.suggested_tags],
        )

        if payload.services is not None:
            await self.session.execute(
                delete(BusinessServiceProduct).where(
                    BusinessServiceProduct.business_id == biz.id,
                    BusinessServiceProduct.item_type == CatalogItemType.SERVICE,
                )
            )
            for idx, item in enumerate(payload.services):
                self.session.add(
                    BusinessServiceProduct(
                        business_id=biz.id,
                        item_type=CatalogItemType.SERVICE,
                        name_en=item.name_en.strip(),
                        name_te=item.name_te.strip() if item.name_te else None,
                        description_en=item.description_en,
                        price_paise=item.price_paise,
                        is_available=True,
                        sort_order=idx,
                    )
                )

        if payload.specialties is not None:
            await self.session.execute(
                delete(BusinessServiceProduct).where(
                    BusinessServiceProduct.business_id == biz.id,
                    BusinessServiceProduct.item_type == CatalogItemType.SPECIALTY,
                )
            )
            for idx, item in enumerate(payload.specialties):
                self.session.add(
                    BusinessServiceProduct(
                        business_id=biz.id,
                        item_type=CatalogItemType.SPECIALTY,
                        name_en=item.name_en.strip(),
                        name_te=item.name_te.strip() if item.name_te else None,
                        description_en=item.description_en,
                        price_paise=item.price_paise,
                        is_available=True,
                        sort_order=idx,
                    )
                )

        biz.onboarding_step = max(biz.onboarding_step, 4)
        await self.session.flush()
        await reindex_business(self.session, biz.id)
        await self._audit(
            action="business.discoverability_updated",
            entity_type="business",
            entity_id=biz.id,
            actor_user_id=actor_user_id,
            town_id=biz.town_id,
            after_state={
                "tags_count": len(payload.tag_ids) + len(payload.suggested_tags),
                "services_updated": payload.services is not None,
                "specialties_updated": payload.specialties is not None,
            },
        )
        return await self.get_onboarding_state(biz.id)

    async def update_presence(
        self,
        *,
        business_id: UUID,
        actor_user_id: UUID,
        payload: BusinessPresenceUpdateRequest,
    ) -> OnboardingStateResponse:
        biz = await self.get_business_or_404(business_id)
        cat_ids = list(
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
        validated_attrs = await DiscoverabilityService(self.session).validate_business_attributes(
            category_ids=cat_ids, attributes=payload.attributes
        )

        biz.whatsapp_phone = payload.whatsapp_phone
        biz.website_url = payload.website_url
        biz.social_links = payload.social_links
        biz.price_range = payload.price_range.value if payload.price_range else None
        biz.payment_methods = payload.payment_methods
        biz.attributes = validated_attrs
        biz.onboarding_step = 4

        await self.session.flush()
        await reindex_business(self.session, biz.id)
        await self._audit(
            action="business.presence_updated",
            entity_type="business",
            entity_id=biz.id,
            actor_user_id=actor_user_id,
            town_id=biz.town_id,
            after_state={
                "price_range": biz.price_range,
                "attributes_keys": sorted(validated_attrs.keys()),
            },
        )
        return await self.get_onboarding_state(biz.id)
