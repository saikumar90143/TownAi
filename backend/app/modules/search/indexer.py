from uuid import UUID

from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Category, Tag, TagStatus
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessMedia,
    BusinessServiceArea,
    BusinessServiceProduct,
    BusinessTag,
    BusinessTagStatus,
)


async def reindex_business(session: AsyncSession, business_id: UUID) -> None:
    """Materialize weighted PostgreSQL tsvector, trigram search_text, and completeness_score."""
    biz = await session.get(Business, business_id)
    if biz is None:
        return

    cat_rows = (
        await session.execute(
            select(Category.name_en, Category.name_te)
            .join(BusinessCategory, BusinessCategory.category_id == Category.id)
            .where(BusinessCategory.business_id == business_id)
        )
    ).all()
    item_rows = (
        await session.execute(
            select(
                BusinessServiceProduct.name_en,
                BusinessServiceProduct.name_te,
                BusinessServiceProduct.description_en,
            ).where(
                BusinessServiceProduct.business_id == business_id,
                BusinessServiceProduct.is_available.is_(True),
            )
        )
    ).all()
    tag_rows = (
        await session.execute(
            select(Tag.name_en, Tag.name_te, Tag.transliterations)
            .join(BusinessTag, BusinessTag.tag_id == Tag.id)
            .where(
                BusinessTag.business_id == business_id,
                BusinessTag.status == BusinessTagStatus.APPROVED,
                Tag.status == TagStatus.APPROVED,
                Tag.is_active.is_(True),
            )
        )
    ).all()
    hours_count = (
        await session.execute(
            select(func.count())
            .select_from(BusinessHour)
            .where(BusinessHour.business_id == business_id)
        )
    ).scalar_one()
    media_count = (
        await session.execute(
            select(func.count())
            .select_from(BusinessMedia)
            .where(
                BusinessMedia.business_id == business_id,
                BusinessMedia.is_private.is_(False),
            )
        )
    ).scalar_one()
    service_area_count = (
        await session.execute(
            select(func.count())
            .select_from(BusinessServiceArea)
            .where(BusinessServiceArea.business_id == business_id)
        )
    ).scalar_one()

    weight_a = " ".join(p for p in (biz.name_en, biz.name_te) if p)
    cat_text = " ".join(p for row in cat_rows for p in row if p)
    svc_text = " ".join(p for row in item_rows for p in row if p)
    tag_parts: list[str] = []
    for name_en, name_te, translits in tag_rows:
        if name_en:
            tag_parts.append(name_en)
        if name_te:
            tag_parts.append(name_te)
        if isinstance(translits, list):
            tag_parts.extend(str(t) for t in translits if t)
    tag_text = " ".join(tag_parts)
    weight_b = " ".join(p for p in (cat_text, svc_text, tag_text) if p).strip()
    weight_c = " ".join(
        p
        for p in (
            biz.short_description_en,
            biz.short_description_te,
            biz.landmark_en,
            biz.landmark_te,
            biz.address_line_en,
        )
        if p
    )

    combined_text = " ".join(p for p in (weight_a, weight_b, weight_c) if p).strip().lower()

    has_location_coverage = (
        bool(biz.address_line_en and biz.location is not None)
        if biz.has_physical_premises
        else (service_area_count > 0 or biz.location is not None)
    )
    checks = [
        bool(biz.name_en and biz.short_description_en),
        bool(biz.name_te or biz.short_description_te),
        has_location_coverage,
        len(cat_rows) > 0,
        bool(biz.primary_phone or biz.whatsapp_phone),
        hours_count > 0,
        media_count > 0,
        len(item_rows) > 0 or len(tag_rows) > 0,
    ]
    biz.completeness_score = round((sum(checks) / len(checks)) * 100)
    biz.search_text = combined_text
    biz.search_vector = (
        func.setweight(func.to_tsvector("simple", weight_a), literal_column("'A'"))
        .op("||")(func.setweight(func.to_tsvector("simple", weight_b), literal_column("'B'")))
        .op("||")(func.setweight(func.to_tsvector("simple", weight_c), literal_column("'C'")))
    )
    await session.flush()
