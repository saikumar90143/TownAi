from datetime import UTC, datetime
from math import ceil
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import status
from geoalchemy2.functions import ST_Distance, ST_DWithin
from sqlalchemy import ColumnElement, and_, case, exists, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.catalog.models import Category, CategoryAttribute, Tag, TagStatus
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessMedia,
    BusinessServiceArea,
    BusinessServiceProduct,
    BusinessStatus,
    BusinessTag,
    BusinessTagStatus,
    Offer,
    OfferStatus,
)
from app.modules.monetization.models import (
    SENTINEL_SUBCATEGORY_UUID,
    CampaignPlacement,
    CampaignStatus,
    PlacementStatus,
    SponsoredCampaign,
)
from app.modules.search.language import detect_language
from app.modules.search.schemas import (
    CategoryAttributeDTO,
    CategoryTreeNode,
    PaginationMeta,
    SearchMetadata,
    SearchQueryParams,
    SearchResponseData,
    SearchResultItem,
    SearchSuggestionItem,
)
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point


def _freshness_status(
    updated_at: datetime, verified_at: datetime | None
) -> Literal["fresh", "aging", "stale"]:
    ref = max(updated_at, verified_at) if verified_at else updated_at
    age_days = (datetime.now(UTC) - ref).days
    if age_days <= 30:
        return "fresh"
    if age_days <= 90:
        return "aging"
    return "stale"


class DiscoveryService:
    """SQL-first local discovery, category tree, PostGIS radius, and FTS ranking engine."""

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

    async def get_category_tree(self, town_slug: str) -> list[CategoryTreeNode]:
        town = await self._resolve_town(town_slug)

        categories = list(
            (
                await self.session.execute(
                    select(Category)
                    .where(Category.is_active.is_(True))
                    .order_by(Category.sort_order, Category.name_en)
                )
            )
            .scalars()
            .all()
        )
        attrs = list(
            (
                await self.session.execute(
                    select(CategoryAttribute).order_by(CategoryAttribute.sort_order)
                )
            )
            .scalars()
            .all()
        )
        count_rows = (
            await self.session.execute(
                select(BusinessCategory.category_id, func.count(func.distinct(Business.id)))
                .join(Business, Business.id == BusinessCategory.business_id)
                .where(
                    Business.town_id == town.id,
                    Business.status == BusinessStatus.PUBLISHED,
                    Business.deleted_at.is_(None),
                )
                .group_by(BusinessCategory.category_id)
            )
        ).all()
        counts_by_cat: dict[UUID, int] = {row[0]: int(row[1]) for row in count_rows}

        attrs_by_cat: dict[UUID, list[CategoryAttributeDTO]] = {}
        for attr in attrs:
            attrs_by_cat.setdefault(attr.category_id, []).append(
                CategoryAttributeDTO(
                    key=attr.key,
                    label_en=attr.label_en,
                    label_te=attr.label_te,
                    value_type=attr.value_type.value,
                    options=attr.options,
                    is_filterable=attr.is_filterable,
                )
            )

        nodes: dict[UUID, CategoryTreeNode] = {
            c.id: CategoryTreeNode(
                id=c.id,
                slug=c.slug,
                name_en=c.name_en,
                name_te=c.name_te,
                icon_name=c.icon_name,
                business_count=counts_by_cat.get(c.id, 0),
                attributes=attrs_by_cat.get(c.id, []),
                children=[],
            )
            for c in categories
        }

        roots: list[CategoryTreeNode] = []
        for c in categories:
            node = nodes[c.id]
            if c.parent_id and c.parent_id in nodes:
                nodes[c.parent_id].children.append(node)
                nodes[c.parent_id].business_count += node.business_count
            else:
                roots.append(node)
        return roots

    def _open_now_predicate(self, town_timezone: str) -> ColumnElement[bool]:
        """Reliable SQL check: only true when explicit hours exist for today in town timezone."""
        tz = ZoneInfo(town_timezone)
        local_now = datetime.now(tz)
        day_of_week = local_now.weekday()
        current_time = local_now.time().replace(tzinfo=None)

        return exists(
            select(literal(1)).where(
                BusinessHour.business_id == Business.id,
                BusinessHour.day_of_week == day_of_week,
                or_(
                    BusinessHour.is_24_hours.is_(True),
                    and_(
                        BusinessHour.is_closed.is_(False),
                        BusinessHour.open_time <= current_time,
                        BusinessHour.close_time >= current_time,
                    ),
                ),
            )
        )

    async def _build_hard_filters(
        self, town: Town, params: SearchQueryParams
    ) -> tuple[list[ColumnElement[bool]], list[UUID] | None, Any | None, UUID | None, UUID | None]:
        """Build all SQL WHERE hard filters enforced strictly before ranking."""
        filters: list[ColumnElement[bool]] = [
            Business.town_id == town.id,
            Business.status == BusinessStatus.PUBLISHED,
            Business.deleted_at.is_(None),
        ]
        matched_category_ids: list[UUID] | None = None
        resolved_category_id: UUID | None = None
        resolved_subcategory_id: UUID | None = None

        if params.category:
            cat = (
                await self.session.execute(
                    select(Category).where(
                        Category.slug == params.category, Category.is_active.is_(True)
                    )
                )
            ).scalar_one_or_none()
            if cat is None:
                filters.append(literal(False))
            else:
                if cat.parent_id is not None:
                    resolved_category_id = cat.parent_id
                    resolved_subcategory_id = cat.id
                else:
                    resolved_category_id = cat.id
                    resolved_subcategory_id = None

                child_ids = list(
                    (
                        await self.session.execute(
                            select(Category.id).where(
                                Category.parent_id == cat.id, Category.is_active.is_(True)
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                matched_category_ids = [cat.id, *child_ids]
                filters.append(
                    exists(
                        select(literal(1)).where(
                            BusinessCategory.business_id == Business.id,
                            BusinessCategory.category_id.in_(matched_category_ids),
                        )
                    )
                )
        elif params.q and params.q.strip():
            # Infer category scope for sponsored lookup when query explicitly mentions a category
            raw_lower = params.q.strip().lower()
            cats = list(
                (await self.session.execute(select(Category).where(Category.is_active.is_(True))))
                .scalars()
                .all()
            )
            for c in cats:
                c_terms = [c.slug.replace("-", " "), c.name_en.lower()]
                if c.name_te:
                    c_terms.append(c.name_te.lower())
                if any(term and term in raw_lower for term in c_terms):
                    if c.parent_id is not None:
                        resolved_category_id = c.parent_id
                        resolved_subcategory_id = c.id
                    else:
                        resolved_category_id = c.id
                        resolved_subcategory_id = None
                    break

        if params.area:
            area = (
                await self.session.execute(
                    select(Area).where(
                        Area.town_id == town.id,
                        Area.slug == params.area,
                        Area.is_active.is_(True),
                        Area.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if area is None:
                filters.append(literal(False))
            else:
                filters.append(
                    or_(
                        Business.area_id == area.id,
                        exists(
                            select(literal(1)).where(
                                BusinessServiceArea.business_id == Business.id,
                                BusinessServiceArea.area_id == area.id,
                            )
                        ),
                    )
                )

        if params.landmark and params.landmark.strip():
            pattern = f"%{params.landmark.strip()}%"
            filters.append(
                or_(
                    Business.landmark_en.ilike(pattern),
                    Business.landmark_te.ilike(pattern),
                )
            )

        if params.attributes:
            filters.append(Business.attributes.contains(params.attributes))

        if params.min_price_paise is not None or params.max_price_paise is not None:
            price_conds: list[ColumnElement[bool]] = [
                BusinessServiceProduct.business_id == Business.id,
                BusinessServiceProduct.is_available.is_(True),
                BusinessServiceProduct.price_paise.is_not(None),
            ]
            if params.min_price_paise is not None:
                price_conds.append(BusinessServiceProduct.price_paise >= params.min_price_paise)
            if params.max_price_paise is not None:
                price_conds.append(BusinessServiceProduct.price_paise <= params.max_price_paise)
            filters.append(exists(select(literal(1)).where(*price_conds)))

        if params.verified_only:
            filters.append(Business.is_verified.is_(True))

        if params.open_now:
            filters.append(self._open_now_predicate(town.timezone))

        origin = None
        if params.lat is not None and params.lng is not None:
            origin = func.ST_GeogFromText(wkt_point(params.lng, params.lat))
            if params.radius_m is not None:
                filters.append(ST_DWithin(Business.location, origin, params.radius_m))

        if params.q and params.q.strip():
            raw_q = params.q.strip().lower()
            ts_query = func.websearch_to_tsquery("simple", raw_q)
            filters.append(
                or_(
                    Business.search_vector.op("@@")(ts_query),
                    func.similarity(Business.search_text, raw_q) > 0.2,
                    Business.search_text.ilike(f"%{raw_q}%"),
                )
            )

        return filters, matched_category_ids, origin, resolved_category_id, resolved_subcategory_id

    async def _fetch_sponsored_placements(
        self,
        *,
        town_id: UUID,
        resolved_category_id: UUID | None,
        resolved_subcategory_id: UUID | None,
        hard_filters: list[ColumnElement[bool]],
        distance_col: ColumnElement[Any],
        open_now_col: ColumnElement[Any],
    ) -> list[tuple[Business, Any, Any, CampaignPlacement, SponsoredCampaign]]:
        """Retrieve up to 5 active, approved, paid category-scoped sponsored placements."""
        if resolved_category_id is None:
            return []

        now = datetime.now(UTC)

        async def _query_scope(
            sub_scope: UUID, *, require_parent_fallback_flag: bool = False
        ) -> list[tuple[Business, Any, Any, CampaignPlacement, SponsoredCampaign]]:
            conds: list[ColumnElement[bool]] = [
                *hard_filters,
                CampaignPlacement.town_id == town_id,
                CampaignPlacement.category_id == resolved_category_id,
                CampaignPlacement.scope_subcategory_id == sub_scope,
                CampaignPlacement.status == PlacementStatus.ACTIVE,
                CampaignPlacement.starts_at <= now,
                CampaignPlacement.ends_at > now,
                SponsoredCampaign.status == CampaignStatus.ACTIVE,
                SponsoredCampaign.starts_at <= now,
                SponsoredCampaign.ends_at > now,
            ]
            if require_parent_fallback_flag:
                conds.append(SponsoredCampaign.allow_parent_fallback.is_(True))

            stmt = (
                select(Business, distance_col, open_now_col, CampaignPlacement, SponsoredCampaign)
                .join(CampaignPlacement, CampaignPlacement.business_id == Business.id)
                .join(SponsoredCampaign, SponsoredCampaign.id == CampaignPlacement.campaign_id)
                .where(*conds)
                .order_by(CampaignPlacement.position.asc())
                .limit(5)
            )
            rows = (await self.session.execute(stmt)).all()
            return [(r[0], r[1], r[2], r[3], r[4]) for r in rows]

        if resolved_subcategory_id is not None:
            # 1. Subcategory placements take strict precedence
            sub_rows = await _query_scope(resolved_subcategory_id)
            seen_biz: set[UUID] = {r[0].id for r in sub_rows}
            combined = list(sub_rows)

            # 2. Optional parent-category fallback for matching opt-in campaigns
            if len(combined) < 5:
                parent_rows = await _query_scope(
                    SENTINEL_SUBCATEGORY_UUID, require_parent_fallback_flag=True
                )
                for row in parent_rows:
                    if row[0].id not in seen_biz and len(combined) < 5:
                        seen_biz.add(row[0].id)
                        combined.append(row)
            return combined[:5]

        return await _query_scope(SENTINEL_SUBCATEGORY_UUID)

    async def search(self, town_slug: str, params: SearchQueryParams) -> SearchResponseData:
        town = await self._resolve_town(town_slug)
        (
            hard_filters,
            matched_cat_ids,
            origin,
            resolved_cat_id,
            resolved_subcat_id,
        ) = await self._build_hard_filters(town, params)
        query_lang = detect_language(params.q or "") if params.q else "en"

        # 1. Exact total count over hard-filtered rows (no in-memory filtering)
        total_items = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(Business).where(*hard_filters)
                )
            ).scalar_one()
        )
        total_pages = ceil(total_items / params.page_size) if total_items > 0 else 0

        if total_items == 0:
            return SearchResponseData(
                sponsored_results=[],
                organic_results=[],
                sponsored=[],
                items=[],
                pagination=PaginationMeta(
                    page=params.page,
                    page_size=params.page_size,
                    total_items=0,
                    total_pages=0,
                    has_next=False,
                ),
                search_metadata=SearchMetadata(
                    town_slug=town_slug,
                    resolved_category_id=resolved_cat_id,
                    resolved_subcategory_id=resolved_subcat_id,
                    sponsored_count=0,
                    query_language=query_lang,
                ),
            )

        # 2. Organic ranking expression (SQL-computed)
        distance_col: ColumnElement[Any] = (
            ST_Distance(Business.location, origin).label("distance_meters")
            if origin is not None
            else literal(None).label("distance_meters")
        )

        text_score: ColumnElement[Any] = literal(0.0)
        if params.q and params.q.strip():
            raw_q = params.q.strip().lower()
            ts_query = func.websearch_to_tsquery("simple", raw_q)
            text_score = func.coalesce(func.ts_rank_cd(Business.search_vector, ts_query), 0.0) + (
                0.3 * func.coalesce(func.similarity(Business.search_text, raw_q), 0.0)
            )

        cat_score: ColumnElement[Any] = literal(0.0)
        if matched_cat_ids:
            cat_score = case(
                (
                    exists(
                        select(literal(1)).where(
                            BusinessCategory.business_id == Business.id,
                            BusinessCategory.category_id.in_(matched_cat_ids),
                            BusinessCategory.is_primary.is_(True),
                        )
                    ),
                    0.25,
                ),
                else_=0.0,
            )

        geo_score: ColumnElement[Any] = (
            1.0 / (1.0 + (ST_Distance(Business.location, origin) / 1000.0))
            if origin is not None
            else literal(0.0)
        )

        completeness_bonus = (Business.completeness_score / 100.0) * 0.20
        trust_bonus = case((Business.is_verified.is_(True), 0.15), else_=0.0)
        freshness_bonus = case(
            (Business.updated_at >= func.now() - func.make_interval(0, 0, 0, 30), 0.10),
            (Business.updated_at >= func.now() - func.make_interval(0, 0, 0, 90), 0.05),
            else_=0.0,
        )

        relevance_col = (
            text_score + cat_score + geo_score + completeness_bonus + trust_bonus + freshness_bonus
        ).label("relevance_score")

        has_hours = exists(select(literal(1)).where(BusinessHour.business_id == Business.id))
        open_now_col = case(
            (has_hours, self._open_now_predicate(town.timezone)),
            else_=literal(None),
        ).label("is_open_now")

        order_clauses: list[Any]
        if params.sort == "distance" and origin is not None:
            order_clauses = [distance_col.asc(), relevance_col.desc()]
        elif params.sort == "newest":
            order_clauses = [Business.created_at.desc(), Business.id.desc()]
        elif params.sort == "freshness":
            order_clauses = [Business.updated_at.desc(), Business.id.desc()]
        else:
            order_clauses = [relevance_col.desc(), Business.updated_at.desc()]

        offset = (params.page - 1) * params.page_size
        organic_stmt = (
            select(Business, distance_col, relevance_col, open_now_col)
            .where(*hard_filters)
            .order_by(*order_clauses)
            .limit(params.page_size)
            .offset(offset)
        )
        organic_rows = (await self.session.execute(organic_stmt)).all()

        # 3. Separate bounded category-scoped sponsored placement query (positions 1-5)
        sponsored_rows = await self._fetch_sponsored_placements(
            town_id=town.id,
            resolved_category_id=resolved_cat_id,
            resolved_subcategory_id=resolved_subcat_id,
            hard_filters=hard_filters,
            distance_col=distance_col,
            open_now_col=open_now_col,
        )
        sponsored_biz_ids = {r[0].id for r in sponsored_rows}

        # Batch-load logo & cover media URLs for returned businesses
        all_biz_ids = list({*(r[0].id for r in organic_rows), *sponsored_biz_ids})
        logo_by_biz: dict[UUID, str] = {}
        cover_by_biz: dict[UUID, str] = {}
        if all_biz_ids:
            media_rows = (
                await self.session.execute(
                    select(
                        BusinessMedia.business_id,
                        BusinessMedia.media_type,
                        BusinessMedia.storage_key,
                        BusinessMedia.is_cover,
                    )
                    .where(BusinessMedia.business_id.in_(all_biz_ids))
                    .order_by(BusinessMedia.is_cover.desc(), BusinessMedia.sort_order.asc())
                )
            ).all()
            for b_id, m_type, s_key, is_cov in media_rows:
                url = f"/uploads/{s_key}"
                if m_type.value == "logo" and b_id not in logo_by_biz:
                    logo_by_biz[b_id] = url
                elif (m_type.value == "cover" or is_cov) and b_id not in cover_by_biz:
                    cover_by_biz[b_id] = url

        def _map_row(
            biz: Business,
            dist: Any,
            rel: Any,
            is_open: bool | None,
            *,
            is_sponsored: bool,
            placement: CampaignPlacement | None = None,
            campaign: SponsoredCampaign | None = None,
        ) -> SearchResultItem:
            return SearchResultItem(
                id=biz.id,
                slug=biz.slug,
                name_en=biz.name_en,
                name_te=biz.name_te,
                short_description_en=biz.short_description_en,
                short_description_te=biz.short_description_te,
                landmark_en=biz.landmark_en,
                landmark_te=biz.landmark_te,
                area_id=biz.area_id,
                primary_phone=biz.primary_phone,
                whatsapp_phone=biz.whatsapp_phone,
                website_url=biz.website_url,
                price_range=biz.price_range,
                logo_url=logo_by_biz.get(biz.id),
                cover_url=cover_by_biz.get(biz.id),
                is_verified=biz.is_verified,
                is_open_now=is_open,
                completeness_score=biz.completeness_score,
                freshness_status=_freshness_status(biz.updated_at, biz.verified_at),
                distance_meters=round(float(dist), 1) if dist is not None else None,
                relevance_score=round(float(rel), 4) if rel is not None else None,
                is_sponsored=is_sponsored,
                sponsored_label="Sponsored" if is_sponsored else None,
                placement_position=placement.position if placement is not None else None,
                campaign_id=campaign.id if campaign is not None else None,
                placement_id=placement.id if placement is not None else None,
                updated_at=biz.updated_at,
            )

        sponsored_items = [
            _map_row(r[0], r[1], None, r[2], is_sponsored=True, placement=r[3], campaign=r[4])
            for r in sponsored_rows
        ]
        organic_items = [
            _map_row(r[0], r[1], r[2], r[3], is_sponsored=False)
            for r in organic_rows
            if r[0].id not in sponsored_biz_ids
        ]

        return SearchResponseData(
            sponsored_results=sponsored_items,
            organic_results=organic_items,
            sponsored=sponsored_items,
            items=organic_items,
            pagination=PaginationMeta(
                page=params.page,
                page_size=params.page_size,
                total_items=total_items,
                total_pages=total_pages,
                has_next=params.page < total_pages,
            ),
            search_metadata=SearchMetadata(
                town_slug=town_slug,
                resolved_category_id=resolved_cat_id,
                resolved_subcategory_id=resolved_subcat_id,
                sponsored_count=len(sponsored_items),
                query_language=query_lang,
            ),
        )

    async def get_suggestions(
        self, town_slug: str, q: str, limit: int = 8
    ) -> list[SearchSuggestionItem]:
        town = await self._resolve_town(town_slug)
        pattern = f"%{q.strip()}%"
        suggestions: list[SearchSuggestionItem] = []

        cats = list(
            (
                await self.session.execute(
                    select(Category)
                    .where(
                        Category.is_active.is_(True),
                        or_(Category.name_en.ilike(pattern), Category.name_te.ilike(pattern)),
                    )
                    .limit(3)
                )
            )
            .scalars()
            .all()
        )
        for c in cats:
            suggestions.append(
                SearchSuggestionItem(
                    type="category", label_en=c.name_en, label_te=c.name_te, slug=c.slug
                )
            )

        tags = list(
            (
                await self.session.execute(
                    select(Tag)
                    .where(
                        Tag.status == TagStatus.APPROVED,
                        Tag.is_active.is_(True),
                        or_(Tag.name_en.ilike(pattern), Tag.name_te.ilike(pattern)),
                    )
                    .limit(3)
                )
            )
            .scalars()
            .all()
        )
        for t in tags:
            suggestions.append(
                SearchSuggestionItem(
                    type="tag", label_en=t.name_en, label_te=t.name_te, slug=t.slug
                )
            )

        bizs = list(
            (
                await self.session.execute(
                    select(Business)
                    .where(
                        Business.town_id == town.id,
                        Business.status == BusinessStatus.PUBLISHED,
                        Business.deleted_at.is_(None),
                        or_(Business.name_en.ilike(pattern), Business.name_te.ilike(pattern)),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        for b in bizs:
            suggestions.append(
                SearchSuggestionItem(
                    type="business", label_en=b.name_en, label_te=b.name_te, slug=b.slug
                )
            )

        return suggestions[:limit]

    async def get_public_business_profile(
        self, town_slug: str, business_slug: str
    ) -> dict[str, Any]:
        town = await self._resolve_town(town_slug)
        biz = (
            await self.session.execute(
                select(Business).where(
                    Business.town_id == town.id,
                    Business.slug == business_slug,
                    Business.status == BusinessStatus.PUBLISHED,
                    Business.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if biz is None:
            raise AppError(
                code="NOT_FOUND",
                message="Business not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        cats = (
            await self.session.execute(
                select(
                    Category.id,
                    Category.slug,
                    Category.name_en,
                    Category.name_te,
                    BusinessCategory.is_primary,
                )
                .join(BusinessCategory, BusinessCategory.category_id == Category.id)
                .where(BusinessCategory.business_id == biz.id)
                .order_by(BusinessCategory.is_primary.desc())
            )
        ).all()
        items = list(
            (
                await self.session.execute(
                    select(BusinessServiceProduct)
                    .where(
                        BusinessServiceProduct.business_id == biz.id,
                        BusinessServiceProduct.is_available.is_(True),
                    )
                    .order_by(BusinessServiceProduct.sort_order)
                )
            )
            .scalars()
            .all()
        )
        hours = list(
            (
                await self.session.execute(
                    select(BusinessHour)
                    .where(BusinessHour.business_id == biz.id)
                    .order_by(BusinessHour.day_of_week)
                )
            )
            .scalars()
            .all()
        )
        media = list(
            (
                await self.session.execute(
                    select(BusinessMedia)
                    .where(
                        BusinessMedia.business_id == biz.id,
                        BusinessMedia.is_private.is_(False),
                    )
                    .order_by(BusinessMedia.is_cover.desc(), BusinessMedia.sort_order)
                )
            )
            .scalars()
            .all()
        )
        tags = (
            await self.session.execute(
                select(Tag.slug, Tag.name_en, Tag.name_te)
                .join(BusinessTag, BusinessTag.tag_id == Tag.id)
                .where(
                    BusinessTag.business_id == biz.id,
                    BusinessTag.status == BusinessTagStatus.APPROVED,
                    Tag.status == TagStatus.APPROVED,
                    Tag.is_active.is_(True),
                )
            )
        ).all()
        now = datetime.now(UTC)
        offers = list(
            (
                await self.session.execute(
                    select(Offer)
                    .where(
                        Offer.business_id == biz.id,
                        Offer.status == OfferStatus.ACTIVE,
                        Offer.starts_at <= now,
                        Offer.ends_at > now,
                    )
                    .order_by(Offer.ends_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return {
            "id": str(biz.id),
            "town_id": str(biz.town_id),
            "area_id": str(biz.area_id) if biz.area_id else None,
            "slug": biz.slug,
            "name_en": biz.name_en,
            "name_te": biz.name_te,
            "short_description_en": biz.short_description_en,
            "short_description_te": biz.short_description_te,
            "address_line_en": biz.address_line_en,
            "address_line_te": biz.address_line_te,
            "landmark_en": biz.landmark_en,
            "landmark_te": biz.landmark_te,
            "primary_phone": biz.primary_phone,
            "whatsapp_phone": biz.whatsapp_phone,
            "website_url": biz.website_url,
            "social_links": biz.social_links or {},
            "price_range": biz.price_range,
            "payment_methods": biz.payment_methods or [],
            "attributes": biz.attributes or {},
            "is_verified": biz.is_verified,
            "completeness_score": biz.completeness_score,
            "categories": [
                {
                    "id": str(r[0]),
                    "slug": r[1],
                    "name_en": r[2],
                    "name_te": r[3],
                    "is_primary": r[4],
                }
                for r in cats
            ],
            "catalog_items": [
                {
                    "id": str(i.id),
                    "item_type": i.item_type.value,
                    "name_en": i.name_en,
                    "name_te": i.name_te,
                    "description_en": i.description_en,
                    "price_paise": i.price_paise,
                }
                for i in items
            ],
            "hours": [
                {
                    "day_of_week": h.day_of_week,
                    "open_time": h.open_time.isoformat() if h.open_time else None,
                    "close_time": h.close_time.isoformat() if h.close_time else None,
                    "is_closed": h.is_closed,
                    "is_24_hours": h.is_24_hours,
                }
                for h in hours
            ],
            "media": [
                {
                    "id": str(m.id),
                    "media_type": m.media_type.value,
                    "storage_key": m.storage_key,
                    "is_cover": m.is_cover,
                }
                for m in media
            ],
            "tags": [{"slug": t[0], "name_en": t[1], "name_te": t[2]} for t in tags],
            "offers": [
                {
                    "id": str(o.id),
                    "title_en": o.title_en,
                    "title_te": o.title_te,
                    "description_en": o.description_en,
                    "ends_at": o.ends_at.isoformat(),
                }
                for o in offers
            ],
        }
