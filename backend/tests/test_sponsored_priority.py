import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.security import hash_password, rate_limiter
from app.main import create_app
from app.modules.catalog.models import Category
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessServiceProduct,
    BusinessStatus,
    CatalogItemType,
)
from app.modules.moderation.models import AuditLog
from app.modules.monetization.models import (
    Payment,
    PaymentStatus,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.modules.search.indexer import reindex_business
from app.modules.towns.models import Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL/PostGIS sponsored priority tests.",
)


@pytest.fixture
async def sponsored_client() -> AsyncIterator[AsyncClient]:
    assert TEST_DATABASE_URL is not None
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=None,
        auth_secret_key="test-sponsored-secret",
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    db_manager.init(settings)
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        await db_manager.close()


async def _login_role(client: AsyncClient, role: UserRoleType) -> tuple[UUID, str]:
    phone = f"+9166{uuid4().int % 100000000:08d}"
    pwd = "StrongPassword!1"
    async with db_manager.session_scope() as session:
        user = User(
            phone_e164=phone,
            password_hash=hash_password(pwd),
            phone_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role=role, town_id=None))
        uid = user.id
    r = await client.post("/api/v1/auth/login", json={"identifier": phone, "password": pwd})
    assert r.status_code == 200
    return uid, r.cookies.get("tp_csrf") or ""


async def _create_business_with_plan(
    *,
    town_id: UUID,
    name: str,
    category_ids: list[UUID],
    lat: float = 17.72,
    lng: float = 79.15,
    price_paise: int = 20000,
    paid: bool = True,
    plan_id: UUID | None = None,
) -> UUID:
    now = datetime.now(UTC)
    async with db_manager.session_scope() as session:
        biz = Business(
            town_id=town_id,
            slug=f"sp-{uuid4().hex[:8]}",
            name_en=name,
            short_description_en=f"{name} serving local residents",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(lng, lat),
            is_verified=True,
            verified_at=now,
        )
        session.add(biz)
        await session.flush()
        for idx, cid in enumerate(category_ids):
            session.add(
                BusinessCategory(business_id=biz.id, category_id=cid, is_primary=(idx == 0))
            )
        session.add(
            BusinessServiceProduct(
                business_id=biz.id,
                item_type=CatalogItemType.SERVICE,
                name_en="Signature Offering",
                price_paise=price_paise,
                is_available=True,
            )
        )
        if paid and plan_id is not None:
            sub = Subscription(
                town_id=town_id,
                business_id=biz.id,
                plan_id=plan_id,
                status=SubscriptionStatus.ACTIVE,
                starts_at=now - timedelta(days=1),
                ends_at=now + timedelta(days=29),
            )
            session.add(sub)
            await session.flush()
            session.add(
                Payment(
                    town_id=town_id,
                    subscription_id=sub.id,
                    amount_paise=99900,
                    provider="mock",
                    provider_payment_id=f"pay_{uuid4().hex[:12]}",
                    status=PaymentStatus.CAPTURED,
                    paid_at=now,
                )
            )
        await session.flush()
        await reindex_business(session, biz.id)
        return biz.id


@pytest.mark.asyncio
async def test_category_based_sponsored_priority_rules(sponsored_client: AsyncClient) -> None:
    suffix = uuid4().hex[:6]
    now = datetime.now(UTC)
    starts = (now - timedelta(hours=1)).isoformat()
    ends = (now + timedelta(days=10)).isoformat()

    async with db_manager.session_scope() as session:
        town = Town(
            slug=f"jgn-{suffix}",
            name_en="Jangaon Test",
            state_code="TS",
            center_point=wkt_point(79.15, 17.72),
        )
        session.add(town)
        await session.flush()

        cat_rest = Category(slug=f"restaurants-{suffix}", name_en="Restaurants")
        cat_cloth = Category(slug=f"clothing-{suffix}", name_en="Clothing")
        session.add_all([cat_rest, cat_cloth])
        await session.flush()

        sub_mens = Category(
            parent_id=cat_cloth.id, slug=f"mens-clothing-{suffix}", name_en="Men's Clothing"
        )
        plan_premium = SubscriptionPlan(
            code=f"premium_{suffix}",
            name_en="Premium",
            duration_days=30,
            base_price_paise=99900,
            features={"sponsored_eligible": True, "sponsored_priority_rank": 3},
            is_active=True,
        )
        session.add_all([sub_mens, plan_premium])
        await session.flush()
        town_id, rest_id, cloth_id, mens_id, plan_id = (
            town.id,
            cat_rest.id,
            cat_cloth.id,
            sub_mens.id,
            plan_premium.id,
        )

    # Create businesses: 2 paid restaurants, 1 unpaid restaurant, 1 paid & 1 organic mens clothing
    r_paid_1 = await _create_business_with_plan(
        town_id=town_id,
        name="Sponsored Restaurant A",
        category_ids=[rest_id],
        price_paise=30000,
        paid=True,
        plan_id=plan_id,
    )
    r_paid_2 = await _create_business_with_plan(
        town_id=town_id,
        name="Sponsored Restaurant B",
        category_ids=[rest_id],
        price_paise=80000,  # expensive (for budget hard-filter test)
        paid=True,
        plan_id=plan_id,
    )
    r_unpaid = await _create_business_with_plan(
        town_id=town_id,
        name="Unpaid Restaurant C",
        category_ids=[rest_id],
        price_paise=25000,
        paid=False,
    )
    c_mens_paid = await _create_business_with_plan(
        town_id=town_id,
        name="Sponsored Mens Wear",
        category_ids=[cloth_id, mens_id],
        paid=True,
        plan_id=plan_id,
    )
    c_mens_org = await _create_business_with_plan(
        town_id=town_id,
        name="Organic Mens Wear",
        category_ids=[cloth_id, mens_id],
        paid=False,
    )

    # 1. Unauthorized business owner cannot assign sponsored placement (403)
    _owner_id, owner_csrf = await _login_role(sponsored_client, UserRoleType.BUSINESS_OWNER)
    r_forbid = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "town_id": str(town_id),
            "category_id": str(rest_id),
            "business_id": str(r_paid_1),
            "position": 1,
            "title": "Unauthorized Attempt",
            "starts_at": starts,
            "ends_at": ends,
        },
    )
    assert r_forbid.status_code == 403

    # Login as Admin
    _admin_id, admin_csrf = await _login_role(sponsored_client, UserRoleType.ADMIN)
    headers = {"X-CSRF-Token": admin_csrf}

    # 2. Restaurant cannot occupy Clothing sponsored position (422 CATEGORY_MISMATCH)
    r_wrong_cat = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers=headers,
        json={
            "town_id": str(town_id),
            "category_id": str(cloth_id),
            "business_id": str(r_paid_1),
            "position": 1,
            "title": "Wrong Category",
            "starts_at": starts,
            "ends_at": ends,
        },
    )
    assert r_wrong_cat.status_code == 422
    assert r_wrong_cat.json()["error"]["code"] == "CATEGORY_MISMATCH"

    # 3. Unpaid business cannot be activated (402 PAYMENT_OR_PLAN_REQUIRED)
    r_unpaid_err = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers=headers,
        json={
            "town_id": str(town_id),
            "category_id": str(rest_id),
            "business_id": str(r_unpaid),
            "position": 1,
            "title": "Unpaid Attempt",
            "starts_at": starts,
            "ends_at": ends,
            "activate_immediately": True,
        },
    )
    assert r_unpaid_err.status_code == 402

    # 4. Assign Restaurant A to Position 1 and Restaurant B to Position 2
    p1 = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers=headers,
        json={
            "town_id": str(town_id),
            "category_id": str(rest_id),
            "business_id": str(r_paid_1),
            "position": 1,
            "title": "Top Restaurant Slot 1",
            "starts_at": starts,
            "ends_at": ends,
        },
    )
    assert p1.status_code == 201, p1.text
    pl1_id = p1.json()["data"]["id"]

    # 5. Overlapping slot conflict on Position 1 -> 409 CONFLICT
    p_conflict = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers=headers,
        json={
            "town_id": str(town_id),
            "category_id": str(rest_id),
            "business_id": str(r_paid_2),
            "position": 1,
            "title": "Slot 1 Conflict",
            "starts_at": starts,
            "ends_at": ends,
            "replace_existing": False,
        },
    )
    assert p_conflict.status_code == 409

    # 6. Duplicate business in same category scope -> 409 CONFLICT
    p_dup = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers=headers,
        json={
            "town_id": str(town_id),
            "category_id": str(rest_id),
            "business_id": str(r_paid_1),
            "position": 2,
            "title": "Duplicate Business Slot 2",
            "starts_at": starts,
            "ends_at": ends,
        },
    )
    assert p_dup.status_code == 409

    # Assign Restaurant B to Position 2
    p2 = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers=headers,
        json={
            "town_id": str(town_id),
            "category_id": str(rest_id),
            "business_id": str(r_paid_2),
            "position": 2,
            "title": "Top Restaurant Slot 2",
            "starts_at": starts,
            "ends_at": ends,
        },
    )
    assert p2.status_code == 201

    # 7. Search Restaurants: 2 sponsored (Pos 1, 2) + 1 organic (Unpaid C), no fake slots
    s_rest = await sponsored_client.get(
        f"/api/v1/towns/jgn-{suffix}/search", params={"category": f"restaurants-{suffix}"}
    )
    assert s_rest.status_code == 200
    data = s_rest.json()["data"]
    assert [x["id"] for x in data["sponsored_results"]] == [str(r_paid_1), str(r_paid_2)]
    assert [x["placement_position"] for x in data["sponsored_results"]] == [1, 2]
    assert all(x["sponsored_label"] == "Sponsored" for x in data["sponsored_results"])
    assert [x["id"] for x in data["organic_results"]] == [str(r_unpaid)]

    # 8. Budget hard filter cannot be bypassed by sponsored status (max_price_paise=40000)
    s_budget = await sponsored_client.get(
        f"/api/v1/towns/jgn-{suffix}/search",
        params={"category": f"restaurants-{suffix}", "max_price_paise": 40000},
    )
    assert [x["id"] for x in s_budget.json()["data"]["sponsored_results"]] == [str(r_paid_1)]

    # 9. Clothing search has ZERO restaurant sponsored results
    s_cloth = await sponsored_client.get(
        f"/api/v1/towns/jgn-{suffix}/search", params={"category": f"clothing-{suffix}"}
    )
    assert s_cloth.json()["data"]["sponsored_results"] == []

    # 10. Subcategory-specific sponsored placement for Men's Clothing
    p_mens = await sponsored_client.post(
        "/api/v1/admin/sponsored/placements",
        headers=headers,
        json={
            "town_id": str(town_id),
            "category_id": str(cloth_id),
            "subcategory_id": str(mens_id),
            "business_id": str(c_mens_paid),
            "position": 1,
            "title": "Mens Clothing #1",
            "starts_at": starts,
            "ends_at": ends,
        },
    )
    assert p_mens.status_code == 201
    s_mens = await sponsored_client.get(
        f"/api/v1/towns/jgn-{suffix}/search", params={"category": f"mens-clothing-{suffix}"}
    )
    assert [x["id"] for x in s_mens.json()["data"]["sponsored_results"]] == [str(c_mens_paid)]
    assert [x["id"] for x in s_mens.json()["data"]["organic_results"]] == [str(c_mens_org)]

    # 11. Pausing a placement removes it from sponsored search immediately
    r_pause = await sponsored_client.patch(
        f"/api/v1/admin/sponsored/placements/{pl1_id}",
        headers=headers,
        json={"status": "paused", "reason": "Merchant requested pause"},
    )
    assert r_pause.status_code == 200
    s_after_pause = await sponsored_client.get(
        f"/api/v1/towns/jgn-{suffix}/search", params={"category": f"restaurants-{suffix}"}
    )
    assert [x["id"] for x in s_after_pause.json()["data"]["sponsored_results"]] == [str(r_paid_2)]

    # 12. Verify audit logs recorded placement assignment & pause
    async with db_manager.session_scope() as session:
        logs = list(
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_type == "campaign_placement",
                        AuditLog.entity_id == UUID(pl1_id),
                    )
                )
            )
            .scalars()
            .all()
        )
        actions = {log.action for log in logs}
        assert "sponsored.placement_assigned" in actions
        assert "sponsored.placement_updated" in actions
