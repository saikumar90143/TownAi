"""Idempotent development seed script.

IMPORTANT: Seeds ONLY clearly marked FICTIONAL sample data across synthetic towns.
Do NOT run in production and do NOT add unverified real-world business data here.

Usage:
    cd backend
    python -m scripts.seed_dev
"""

import asyncio
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import db_manager
from app.modules.catalog.models import AttributeValueType, Category, CategoryAttribute
from app.modules.catalog.repository import CategoryRepository
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.identity.repository import UserRepository
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessMembership,
    BusinessServiceProduct,
    BusinessStatus,
    CatalogItemType,
    MembershipRole,
    Offer,
    OfferStatus,
)
from app.modules.listings.repository import BusinessRepository
from app.modules.monetization.models import SubscriptionPlan
from app.modules.search.indexer import reindex_business
from app.modules.towns.models import Area, Town
from app.modules.towns.repository import AreaRepository, TownRepository
from app.shared.repository import wkt_point


async def seed() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Refusing to run fictional development seed in production.")

    db_manager.init(settings)
    try:
        async with db_manager.session_scope() as session:
            town_repo = TownRepository(session)
            area_repo = AreaRepository(session)
            cat_repo = CategoryRepository(session)
            user_repo = UserRepository(session)
            biz_repo = BusinessRepository(session)

            # 1. Synthetic fictional towns (demonstrates multi-town isolation)
            town_alpha = await town_repo.get_by_slug("sample-town-alpha")
            if town_alpha is None:
                town_alpha = await town_repo.add(
                    Town(
                        slug="sample-town-alpha",
                        name_en="[FICTIONAL] Sample Town Alpha",
                        name_te="[నమూనా] పట్టణం ఆల్ఫా",
                        state_code="TS",
                        center_point=wkt_point(79.1520, 17.7265),
                    )
                )

            town_beta = await town_repo.get_by_slug("sample-town-beta")
            if town_beta is None:
                town_beta = await town_repo.add(
                    Town(
                        slug="sample-town-beta",
                        name_en="[FICTIONAL] Sample Town Beta",
                        name_te="[నమూనా] పట్టణం బీటా",
                        state_code="TS",
                        center_point=wkt_point(79.5941, 17.9689),
                    )
                )

            # 2. Fictional area
            central_area = await area_repo.get_by_slug(town_alpha.id, "central-market-sample")
            if central_area is None:
                central_area = await area_repo.add(
                    Area(
                        town_id=town_alpha.id,
                        slug="central-market-sample",
                        name_en="[FICTIONAL] Central Market Area",
                        name_te="[నమూనా] సెంట్రల్ మార్కెట్",
                        pincode="500001",
                        center_point=wkt_point(79.1530, 17.7270),
                    )
                )

            # 3. Generic categories & attributes
            healthcare = await cat_repo.get_by_slug("healthcare")
            if healthcare is None:
                healthcare = await cat_repo.add(
                    Category(
                        slug="healthcare",
                        name_en="Healthcare",
                        name_te="ఆరోగ్య సేవలు",
                        icon_name="heart-pulse",
                        sort_order=1,
                    )
                )
                session.add(
                    CategoryAttribute(
                        category_id=healthcare.id,
                        key="emergency_24x7",
                        label_en="24x7 Emergency",
                        label_te="24x7 అత్యవసర సేవ",
                        value_type=AttributeValueType.BOOLEAN,
                        is_filterable=True,
                        sort_order=1,
                    )
                )

            food = await cat_repo.get_by_slug("food-and-dining")
            if food is None:
                food = await cat_repo.add(
                    Category(
                        slug="food-and-dining",
                        name_en="Food & Dining",
                        name_te="భోజనం & రెస్టారెంట్లు",
                        icon_name="utensils",
                        sort_order=2,
                    )
                )

            # 4. Fictional dev user
            merchant_user = await user_repo.get_by_phone("+910000000001")
            if merchant_user is None:
                merchant_user = await user_repo.add(
                    User(
                        phone_e164="+910000000001",
                        full_name="[FICTIONAL] Sample Merchant",
                        preferred_locale="en",
                    )
                )
                session.add(
                    UserRole(
                        user_id=merchant_user.id,
                        role=UserRoleType.BUSINESS_OWNER,
                        town_id=town_alpha.id,
                    )
                )

            # 5. Fictional sample business with PostGIS point, hours, service & offer
            sample_biz = await biz_repo.get_by_slug(town_alpha.id, "fictional-sample-clinic")
            if sample_biz is None:
                sample_biz = await biz_repo.add(
                    Business(
                        town_id=town_alpha.id,
                        area_id=central_area.id,
                        slug="fictional-sample-clinic",
                        name_en="[FICTIONAL] Sample Community Clinic",
                        name_te="[నమూనా] కమ్యూనిటీ క్లినిక్",
                        short_description_en="Fictional sample listing for local development only.",
                        address_line_en="100 Sample Road, Fictional Town Alpha",
                        landmark_en="Near Fictional Clock Tower",
                        status=BusinessStatus.PUBLISHED,
                        primary_phone="+910000000101",
                        location=wkt_point(79.1535, 17.7272),
                        attributes={"emergency_24x7": True},
                        is_verified=True,
                        verified_at=datetime.now(UTC),
                    )
                )
                session.add_all(
                    [
                        BusinessCategory(
                            business_id=sample_biz.id,
                            category_id=healthcare.id,
                            is_primary=True,
                        ),
                        BusinessMembership(
                            business_id=sample_biz.id,
                            user_id=merchant_user.id,
                            role=MembershipRole.OWNER,
                        ),
                        BusinessHour(
                            business_id=sample_biz.id,
                            day_of_week=0,
                            open_time=time(9, 0),
                            close_time=time(21, 0),
                        ),
                        BusinessServiceProduct(
                            business_id=sample_biz.id,
                            item_type=CatalogItemType.SERVICE,
                            name_en="[FICTIONAL] General Consultation",
                            price_paise=20000,
                        ),
                        Offer(
                            town_id=town_alpha.id,
                            business_id=sample_biz.id,
                            title_en="[FICTIONAL] Sample Health Checkup Camp",
                            status=OfferStatus.ACTIVE,
                            starts_at=datetime.now(UTC),
                            ends_at=datetime.now(UTC) + timedelta(days=30),
                        ),
                    ]
                )
                await session.flush()
                await reindex_business(session, sample_biz.id)

            # 6. Configurable subscription plans (Free, Growth, Premium)
            for plan_def in (
                {
                    "code": "free",
                    "name_en": "Free",
                    "name_te": "ఉచితం",
                    "duration_days": 365,
                    "base_price_paise": 0,
                    "features": {
                        "max_photos": 5,
                        "max_active_offers": 1,
                        "sponsored_slots": 0,
                        "analytics_access": False,
                    },
                },
                {
                    "code": "growth",
                    "name_en": "Growth",
                    "name_te": "గ్రోత్",
                    "duration_days": 30,
                    "base_price_paise": 49900,
                    "features": {
                        "max_photos": 15,
                        "max_active_offers": 5,
                        "sponsored_slots": 1,
                        "analytics_access": True,
                    },
                },
                {
                    "code": "premium",
                    "name_en": "Premium",
                    "name_te": "ప్రీమియం",
                    "duration_days": 30,
                    "base_price_paise": 99900,
                    "features": {
                        "max_photos": 30,
                        "max_active_offers": 15,
                        "sponsored_slots": 3,
                        "analytics_access": True,
                    },
                },
            ):
                exists_plan = (
                    await session.execute(
                        select(SubscriptionPlan).where(SubscriptionPlan.code == plan_def["code"])
                    )
                ).scalar_one_or_none()
                if exists_plan is None:
                    session.add(SubscriptionPlan(**plan_def))

        print("Fictional development seed completed successfully.")
    finally:
        await db_manager.close()


if __name__ == "__main__":
    asyncio.run(seed())
