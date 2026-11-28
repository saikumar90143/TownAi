import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.database import DatabaseManager
from app.modules.catalog.models import Category
from app.modules.catalog.repository import CategoryRepository
from app.modules.engagement.models import AnalyticsEvent, AnalyticsEventType
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.identity.repository import UserRepository
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessMembership,
    BusinessStatus,
    MembershipRole,
    Offer,
    OfferStatus,
)
from app.modules.listings.repository import BusinessRepository
from app.modules.moderation.models import AuditLog, Report, ReportTargetType, Review
from app.modules.monetization.models import (
    Payment,
    PaymentStatus,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.modules.towns.models import Area, Town
from app.modules.towns.repository import AreaRepository, TownRepository
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL/PostGIS integration tests.",
)


@pytest.fixture
async def live_db() -> AsyncIterator[DatabaseManager]:
    assert TEST_DATABASE_URL is not None
    mgr = DatabaseManager()
    mgr.init(Settings(app_env="test", database_url=TEST_DATABASE_URL))
    try:
        yield mgr
    finally:
        await mgr.close()


async def test_database_connection_and_postgis_health(live_db: DatabaseManager) -> None:
    health = await live_db.check_health()
    assert health["status"] == "ok"
    assert health["postgis"] != "missing"


async def test_foreign_key_and_unique_constraints(live_db: DatabaseManager) -> None:
    suffix = uuid4().hex[:8]
    async with live_db.session_scope() as session:
        town_repo = TownRepository(session)
        biz_repo = BusinessRepository(session)

        town_a = await town_repo.add(
            Town(
                slug=f"test-town-a-{suffix}",
                name_en="Test Town A",
                state_code="TS",
                center_point=wkt_point(79.1520, 17.7265),
            )
        )
        town_b = await town_repo.add(
            Town(
                slug=f"test-town-b-{suffix}",
                name_en="Test Town B",
                state_code="TS",
                center_point=wkt_point(79.5941, 17.9689),
            )
        )

        # Same business slug is allowed across different towns
        await biz_repo.add(
            Business(
                town_id=town_a.id,
                slug=f"shared-slug-{suffix}",
                name_en="Sample A",
                location=wkt_point(79.1521, 17.7266),
            )
        )
        await biz_repo.add(
            Business(
                town_id=town_b.id,
                slug=f"shared-slug-{suffix}",
                name_en="Sample B",
                location=wkt_point(79.5942, 17.9690),
            )
        )

        # Duplicate (town_id, slug) violates unique constraint
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                await biz_repo.add(
                    Business(
                        town_id=town_a.id,
                        slug=f"shared-slug-{suffix}",
                        name_en="Duplicate In Town A",
                        location=wkt_point(79.1522, 17.7267),
                    )
                )

        # Invalid foreign key violates FK constraint
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                await biz_repo.add(
                    Business(
                        town_id=uuid4(),
                        slug=f"orphan-{suffix}",
                        name_en="Orphan Business",
                        location=wkt_point(79.1523, 17.7268),
                    )
                )

        # Check constraint: user must have phone or email
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                session.add(User(full_name="No Contact"))
                await session.flush()


async def test_postgis_geography_and_repository_radius_search(live_db: DatabaseManager) -> None:
    suffix = uuid4().hex[:8]
    async with live_db.session_scope() as session:
        town_repo = TownRepository(session)
        biz_repo = BusinessRepository(session)

        town = await town_repo.add(
            Town(
                slug=f"geo-town-{suffix}",
                name_en="Geo Test Town",
                state_code="TS",
                center_point=wkt_point(79.1520, 17.7265),
            )
        )
        # ~110m north of center
        near_biz = await biz_repo.add(
            Business(
                town_id=town.id,
                slug=f"near-biz-{suffix}",
                name_en="Near Business",
                status=BusinessStatus.PUBLISHED,
                location=wkt_point(79.1520, 17.7275),
                is_verified=True,
            )
        )
        # ~5.5km north of center
        await biz_repo.add(
            Business(
                town_id=town.id,
                slug=f"far-biz-{suffix}",
                name_en="Far Business",
                status=BusinessStatus.PUBLISHED,
                location=wkt_point(79.1520, 17.7765),
            )
        )

        nearby = await biz_repo.find_within_radius(
            town.id, lng=79.1520, lat=17.7265, radius_meters=1000.0
        )
        assert len(nearby) == 1
        found_biz, distance_m = nearby[0]
        assert found_biz.id == near_biz.id
        assert 90.0 < distance_m < 140.0


async def test_transaction_rollback_leaves_no_partial_state(live_db: DatabaseManager) -> None:
    slug = f"rollback-town-{uuid4().hex[:8]}"
    with pytest.raises(RuntimeError, match="forced failure"):
        async with live_db.session_scope() as session:
            town_repo = TownRepository(session)
            await town_repo.add(
                Town(
                    slug=slug,
                    name_en="Should Rollback",
                    state_code="TS",
                    center_point=wkt_point(79.15, 17.72),
                )
            )
            raise RuntimeError("forced failure")

    async with live_db.session_scope() as session:
        assert await TownRepository(session).get_by_slug(slug) is None


async def test_full_domain_graph_persistence(live_db: DatabaseManager) -> None:
    """Verify all core domain tables persist cleanly with valid FKs and constraints."""
    suffix = uuid4().hex[:8]
    now = datetime.now(UTC)

    async with live_db.session_scope() as session:
        town = await TownRepository(session).add(
            Town(
                slug=f"graph-town-{suffix}",
                name_en="Graph Town",
                state_code="TS",
                center_point=wkt_point(79.15, 17.72),
            )
        )
        area = await AreaRepository(session).add(
            Area(town_id=town.id, slug=f"area-{suffix}", name_en="Central Area")
        )
        cat = await CategoryRepository(session).add(
            Category(slug=f"cat-{suffix}", name_en="Services")
        )
        user = await UserRepository(session).add(
            User(phone_e164=f"+9199{suffix[:8]}", full_name="Sample User")
        )
        session.add(UserRole(user_id=user.id, role=UserRoleType.BUSINESS_OWNER, town_id=town.id))

        biz = await BusinessRepository(session).add(
            Business(
                town_id=town.id,
                area_id=area.id,
                slug=f"biz-{suffix}",
                name_en="Sample Business",
                status=BusinessStatus.PUBLISHED,
                location=wkt_point(79.151, 17.721),
            )
        )
        session.add_all(
            [
                BusinessCategory(business_id=biz.id, category_id=cat.id, is_primary=True),
                BusinessMembership(business_id=biz.id, user_id=user.id, role=MembershipRole.OWNER),
                BusinessHour(
                    business_id=biz.id,
                    day_of_week=1,
                    open_time=time(9, 0),
                    close_time=time(18, 0),
                ),
                Offer(
                    town_id=town.id,
                    business_id=biz.id,
                    title_en="Sample Offer",
                    status=OfferStatus.ACTIVE,
                    starts_at=now,
                    ends_at=now + timedelta(days=7),
                ),
                Review(town_id=town.id, business_id=biz.id, author_user_id=user.id, rating=5),
                Report(
                    town_id=town.id,
                    target_type=ReportTargetType.BUSINESS,
                    target_id=biz.id,
                    business_id=biz.id,
                    reason_code="wrong_phone",
                ),
                AnalyticsEvent(
                    town_id=town.id,
                    business_id=biz.id,
                    event_type=AnalyticsEventType.CALL_CLICK,
                ),
                AuditLog(
                    town_id=town.id,
                    actor_user_id=user.id,
                    action="business.published",
                    entity_type="business",
                    entity_id=biz.id,
                ),
            ]
        )

        plan = SubscriptionPlan(
            code=f"plan-{suffix}",
            name_en="Pro Plan",
            duration_days=30,
            base_price_paise=49900,
        )
        session.add(plan)
        await session.flush()

        sub = Subscription(
            town_id=town.id,
            business_id=biz.id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE,
            starts_at=now,
            ends_at=now + timedelta(days=30),
        )
        session.add(sub)
        await session.flush()

        session.add(
            Payment(
                town_id=town.id,
                subscription_id=sub.id,
                amount_paise=49900,
                provider="manual_upi",
                status=PaymentStatus.CAPTURED,
                paid_at=now,
            )
        )
        await session.flush()

        events = (
            (
                await session.execute(
                    select(AnalyticsEvent).where(AnalyticsEvent.business_id == biz.id)
                )
            )
            .scalars()
            .all()
        )
        assert len(events) == 1
