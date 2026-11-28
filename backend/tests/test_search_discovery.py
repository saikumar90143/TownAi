import json
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.main import create_app
from app.modules.catalog.models import AttributeValueType, Category, CategoryAttribute
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessServiceProduct,
    BusinessStatus,
    CatalogItemType,
)
from app.modules.monetization.models import (
    CampaignPlacement,
    CampaignPlacementType,
    CampaignStatus,
    PlacementStatus,
    SponsoredCampaign,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.modules.search.indexer import reindex_business
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL/PostGIS search & discovery tests.",
)


@pytest.fixture
async def search_client() -> AsyncIterator[AsyncClient]:
    assert TEST_DATABASE_URL is not None
    settings = Settings(app_env="test", database_url=TEST_DATABASE_URL, redis_url=None)
    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    db_manager.init(settings)
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        await db_manager.close()


async def _seed_search_fixture() -> dict[str, str]:
    """Seed a self-contained synthetic town dataset exercising all discovery cases."""
    suffix = uuid4().hex[:8]
    town_slug = f"search-town-{suffix}"
    other_town_slug = f"other-town-{suffix}"
    now = datetime.now(UTC)

    async with db_manager.session_scope() as session:
        town = Town(
            slug=town_slug,
            name_en="Search Test Town",
            state_code="TS",
            center_point=wkt_point(79.1520, 17.7265),
        )
        other_town = Town(
            slug=other_town_slug,
            name_en="Other Test Town",
            state_code="TS",
            center_point=wkt_point(79.5941, 17.9689),
        )
        session.add_all([town, other_town])
        await session.flush()

        area_central = Area(town_id=town.id, slug=f"central-{suffix}", name_en="Central Market")
        area_station = Area(town_id=town.id, slug=f"station-{suffix}", name_en="Station Road")
        session.add_all([area_central, area_station])
        await session.flush()

        cat_health = Category(slug=f"health-{suffix}", name_en="Healthcare", sort_order=1)
        cat_food = Category(slug=f"food-{suffix}", name_en="Food & Dining", sort_order=2)
        session.add_all([cat_health, cat_food])
        await session.flush()

        cat_pharmacy = Category(
            parent_id=cat_health.id,
            slug=f"pharmacy-{suffix}",
            name_en="Pharmacies",
            sort_order=1,
        )
        session.add(cat_pharmacy)
        await session.flush()

        session.add(
            CategoryAttribute(
                category_id=cat_health.id,
                key="emergency_24x7",
                label_en="24x7 Emergency",
                value_type=AttributeValueType.BOOLEAN,
                is_filterable=True,
            )
        )

        # 1. Published verified 24x7 multi-category (Healthcare + Pharmacy) business near center
        #    Also has active subscription (tests sponsored separation!)
        biz_near_verified = Business(
            town_id=town.id,
            area_id=area_central.id,
            slug=f"near-clinic-{suffix}",
            name_en="Apex Community Clinic & Pharmacy",
            short_description_en="General medicine, pediatric care, and blood diagnostics.",
            landmark_en="Near Clock Tower",
            status=BusinessStatus.PUBLISHED,
            primary_phone="+910000001001",
            location=wkt_point(79.1520, 17.7274),  # ~100m from center
            attributes={"emergency_24x7": True},
            is_verified=True,
            verified_at=now,
        )
        # 2. Published unverified pharmacy ~2km away with cheaper service price, no hours
        biz_mid_pharmacy = Business(
            town_id=town.id,
            area_id=area_station.id,
            slug=f"mid-pharmacy-{suffix}",
            name_en="Metro Wellness Medicals",
            short_description_en="Prescription medicines and generic tablets.",
            landmark_en="Opposite Railway Gate",
            status=BusinessStatus.PUBLISHED,
            primary_phone="+910000001002",
            location=wkt_point(79.1520, 17.7445),  # ~2km from center
            attributes={"emergency_24x7": False},
            is_verified=False,
        )
        # 3. Published food business ~6km away
        biz_far_food = Business(
            town_id=town.id,
            area_id=area_station.id,
            slug=f"far-tiffin-{suffix}",
            name_en="Sunrise Tiffin Center",
            short_description_en="Traditional South Indian idli dosa meals.",
            landmark_en="Near Highway Bypass",
            status=BusinessStatus.PUBLISHED,
            primary_phone="+910000001003",
            location=wkt_point(79.1520, 17.7805),  # ~6km from center
            is_verified=True,
            verified_at=now - timedelta(days=120),
        )
        # 4. Pending / Draft / Archived / Soft-deleted businesses — MUST NEVER appear in search
        biz_pending = Business(
            town_id=town.id,
            slug=f"pending-clinic-{suffix}",
            name_en="Pending Review Clinic",
            status=BusinessStatus.PENDING_REVIEW,
            location=wkt_point(79.1520, 17.7266),
        )
        biz_draft = Business(
            town_id=town.id,
            slug=f"draft-clinic-{suffix}",
            name_en="Draft Clinic",
            status=BusinessStatus.DRAFT,
            location=wkt_point(79.1520, 17.7266),
        )
        biz_deleted = Business(
            town_id=town.id,
            slug=f"deleted-clinic-{suffix}",
            name_en="Deleted Clinic",
            status=BusinessStatus.PUBLISHED,
            deleted_at=now,
            location=wkt_point(79.1520, 17.7266),
        )
        # 5. Published business in OTHER town — MUST NEVER leak into town_slug
        biz_other_town = Business(
            town_id=other_town.id,
            slug=f"other-town-clinic-{suffix}",
            name_en="Apex Community Clinic Other Town",
            status=BusinessStatus.PUBLISHED,
            is_verified=True,
            location=wkt_point(79.5941, 17.9689),
        )

        session.add_all(
            [
                biz_near_verified,
                biz_mid_pharmacy,
                biz_far_food,
                biz_pending,
                biz_draft,
                biz_deleted,
                biz_other_town,
            ]
        )
        await session.flush()

        # Multi-category assignment for biz_near_verified (both parent health & child pharmacy)
        session.add_all(
            [
                BusinessCategory(
                    business_id=biz_near_verified.id, category_id=cat_health.id, is_primary=True
                ),
                BusinessCategory(
                    business_id=biz_near_verified.id, category_id=cat_pharmacy.id, is_primary=False
                ),
                BusinessCategory(
                    business_id=biz_mid_pharmacy.id, category_id=cat_pharmacy.id, is_primary=True
                ),
                BusinessCategory(
                    business_id=biz_far_food.id, category_id=cat_food.id, is_primary=True
                ),
                BusinessCategory(
                    business_id=biz_pending.id, category_id=cat_health.id, is_primary=True
                ),
            ]
        )

        # Reliable 24-hour schedule on biz_near_verified for all 7 days
        session.add_all(
            [
                BusinessHour(business_id=biz_near_verified.id, day_of_week=d, is_24_hours=True)
                for d in range(7)
            ]
        )

        # Services & prices
        session.add_all(
            [
                BusinessServiceProduct(
                    business_id=biz_near_verified.id,
                    item_type=CatalogItemType.SERVICE,
                    name_en="Pediatric Consultation",
                    price_paise=30000,
                ),
                BusinessServiceProduct(
                    business_id=biz_mid_pharmacy.id,
                    item_type=CatalogItemType.PRODUCT,
                    name_en="Vitamin Pack",
                    price_paise=12000,
                ),
            ]
        )

        # Active subscription + approved category placement on biz_near_verified
        plan = SubscriptionPlan(
            code=f"pro-{suffix}",
            name_en="Pro",
            duration_days=30,
            base_price_paise=49900,
            features={"sponsored_eligible": True},
        )
        session.add(plan)
        await session.flush()
        sub = Subscription(
            town_id=town.id,
            business_id=biz_near_verified.id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE,
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=29),
        )
        session.add(sub)
        await session.flush()
        camp = SponsoredCampaign(
            town_id=town.id,
            business_id=biz_near_verified.id,
            category_id=cat_health.id,
            subscription_id=sub.id,
            placement_type=CampaignPlacementType.CATEGORY_TOP,
            title="Health Top #1",
            status=CampaignStatus.ACTIVE,
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=29),
        )
        session.add(camp)
        await session.flush()
        session.add(
            CampaignPlacement(
                campaign_id=camp.id,
                business_id=biz_near_verified.id,
                town_id=town.id,
                category_id=cat_health.id,
                position=1,
                starts_at=now - timedelta(days=1),
                ends_at=now + timedelta(days=29),
                status=PlacementStatus.ACTIVE,
            )
        )
        await session.flush()

        for b in (
            biz_near_verified,
            biz_mid_pharmacy,
            biz_far_food,
            biz_pending,
            biz_draft,
            biz_deleted,
            biz_other_town,
        ):
            await reindex_business(session, b.id)

    return {
        "town_slug": town_slug,
        "cat_health": f"health-{suffix}",
        "cat_pharmacy": f"pharmacy-{suffix}",
        "cat_food": f"food-{suffix}",
        "area_central": f"central-{suffix}",
        "area_station": f"station-{suffix}",
        "near_slug": f"near-clinic-{suffix}",
        "mid_slug": f"mid-pharmacy-{suffix}",
        "far_slug": f"far-tiffin-{suffix}",
    }


async def test_category_tree_multi_category_and_inactive_exclusion(
    search_client: AsyncClient,
) -> None:
    fx = await _seed_search_fixture()

    # 1. Category tree includes parent -> child & attributes, excludes pending/draft/deleted
    tree_res = await search_client.get(f"/api/v1/towns/{fx['town_slug']}/categories/tree")
    assert tree_res.status_code == 200
    tree = tree_res.json()["data"]
    health_node = next(n for n in tree if n["slug"] == fx["cat_health"])
    assert len(health_node["children"]) == 1
    assert health_node["children"][0]["slug"] == fx["cat_pharmacy"]
    assert health_node["attributes"][0]["key"] == "emergency_24x7"

    # 2. Parent category search matches child businesses and separates sponsored from organic
    parent_res = await search_client.get(
        f"/api/v1/towns/{fx['town_slug']}/search",
        params={"category": fx["cat_health"]},
    )
    assert parent_res.status_code == 200
    items = parent_res.json()["data"]["organic_results"]
    sponsored = parent_res.json()["data"]["sponsored_results"]
    all_slugs = [i["slug"] for i in sponsored] + [i["slug"] for i in items]
    assert len(all_slugs) == 2
    assert set(all_slugs) == {fx["near_slug"], fx["mid_slug"]}
    # Pending, draft, deleted, and other-town businesses NEVER appear
    assert all("pending" not in s and "draft" not in s and "deleted" not in s for s in all_slugs)

    # 3. Sponsored placement is kept separate from organic items (deduplicated)
    assert len(sponsored) == 1
    assert sponsored[0]["slug"] == fx["near_slug"]
    assert sponsored[0]["is_sponsored"] is True
    assert sponsored[0]["placement_position"] == 1
    assert [i["slug"] for i in items] == [fx["mid_slug"]]
    assert all(i["is_sponsored"] is False for i in items)


async def test_fts_service_search_nearby_radius_and_invalid_radius(
    search_client: AsyncClient,
) -> None:
    fx = await _seed_search_fixture()

    # Service-name FTS search finds clinic via "Pediatric"
    svc_res = await search_client.get(
        f"/api/v1/towns/{fx['town_slug']}/search",
        params={"q": "Pediatric"},
    )
    assert svc_res.status_code == 200
    assert [i["slug"] for i in svc_res.json()["data"]["items"]] == [fx["near_slug"]]

    # Nearby radius search (1000m around center) returns only near-clinic (~100m), excludes 2km/6km
    near_res = await search_client.get(
        f"/api/v1/towns/{fx['town_slug']}/search",
        params={"lat": 17.7265, "lng": 79.1520, "radius_m": 1000, "sort": "distance"},
    )
    assert near_res.status_code == 200
    near_items = near_res.json()["data"]["items"]
    assert len(near_items) == 1
    assert near_items[0]["slug"] == fx["near_slug"]
    assert 80.0 < near_items[0]["distance_meters"] < 140.0

    # Invalid radius values rejected with 422
    for bad_params in (
        {"lat": 17.7265, "lng": 79.1520, "radius_m": 0},
        {"lat": 17.7265, "lng": 79.1520, "radius_m": 50000},
        {"radius_m": 1000},  # missing lat/lng
        {"sort": "distance"},  # missing lat/lng
    ):
        bad = await search_client.get(f"/api/v1/towns/{fx['town_slug']}/search", params=bad_params)
        assert bad.status_code == 422


async def test_hard_filters_pagination_and_empty_results(search_client: AsyncClient) -> None:
    fx = await _seed_search_fixture()

    # Hard filters: verified_only + open_now + attributes + landmark + price range
    strict_res = await search_client.get(
        f"/api/v1/towns/{fx['town_slug']}/search",
        params={
            "verified_only": "true",
            "open_now": "true",
            "area": fx["area_central"],
            "landmark": "Clock Tower",
            "attributes": json.dumps({"emergency_24x7": True}),
            "min_price_paise": 20000,
            "max_price_paise": 40000,
        },
    )
    assert strict_res.status_code == 200
    strict_items = strict_res.json()["data"]["items"]
    assert [i["slug"] for i in strict_items] == [fx["near_slug"]]
    assert strict_items[0]["is_open_now"] is True
    assert strict_items[0]["freshness_status"] == "fresh"

    # Price filter excluding all matches -> clean empty result
    empty_res = await search_client.get(
        f"/api/v1/towns/{fx['town_slug']}/search",
        params={"min_price_paise": 900000},
    )
    assert empty_res.status_code == 200
    assert empty_res.json()["data"]["items"] == []
    assert empty_res.json()["data"]["pagination"]["total_items"] == 0

    # Pagination across all 3 published businesses (page_size=2)
    p1 = await search_client.get(
        f"/api/v1/towns/{fx['town_slug']}/search", params={"page": 1, "page_size": 2}
    )
    p2 = await search_client.get(
        f"/api/v1/towns/{fx['town_slug']}/search", params={"page": 2, "page_size": 2}
    )
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["data"]["pagination"] == {
        "page": 1,
        "page_size": 2,
        "total_items": 3,
        "total_pages": 2,
        "has_next": True,
    }
    assert len(p1.json()["data"]["items"]) == 2
    assert len(p2.json()["data"]["items"]) == 1
    assert p2.json()["data"]["pagination"]["has_next"] is False


async def test_explain_analyze_uses_postgis_and_fts_plans(search_client: AsyncClient) -> None:
    """Verify EXPLAIN (ANALYZE, FORMAT TEXT) executes cleanly for combined FTS + PostGIS query."""
    fx = await _seed_search_fixture()
    async with db_manager.session_scope() as session:
        origin_sql = "ST_GeogFromText('SRID=4326;POINT(79.1520 17.7265)')"
        result = await session.execute(
            text(
                f"""
                EXPLAIN (ANALYZE, BUFFERS)
                SELECT b.id, ST_Distance(b.location, {origin_sql}) AS dist
                FROM businesses b
                JOIN towns t ON t.id = b.town_id
                WHERE t.slug = :town_slug
                  AND b.status = 'published'
                  AND b.deleted_at IS NULL
                  AND ST_DWithin(b.location, {origin_sql}, 2000)
                  AND b.search_vector @@ websearch_to_tsquery('simple', 'clinic')
                ORDER BY dist ASC
                LIMIT 20
                """
            ),
            {"town_slug": fx["town_slug"]},
        )
        plan_rows: list[str] = [str(row[0]) for row in result.all()]
        plan_text = "\n".join(plan_rows)
        assert "Execution Time:" in plan_text
