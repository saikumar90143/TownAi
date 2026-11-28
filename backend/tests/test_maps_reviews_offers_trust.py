import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.security import hash_password, rate_limiter
from app.main import create_app
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.listings.models import (
    Business,
    BusinessMembership,
    BusinessStatus,
    MembershipRole,
    Offer,
    OfferStatus,
)
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run Phase 8 PostGIS tests.",
)

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
async def p8_client(tmp_path: Path) -> AsyncIterator[AsyncClient]:
    assert TEST_DATABASE_URL is not None
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=None,
        auth_secret_key="phase8-test-secret",
        media_storage_dir=str(tmp_path / "uploads"),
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


async def _login_user(
    client: AsyncClient, *, roles: list[UserRoleType] | None = None
) -> tuple[User, str]:
    phone = f"+9181{uuid4().int % 100000000:08d}"
    pwd = "StrongPassword!1"
    async with db_manager.session_scope() as session:
        user = User(
            phone_e164=phone,
            password_hash=hash_password(pwd),
            phone_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        for r in roles or [UserRoleType.CUSTOMER]:
            session.add(UserRole(user_id=user.id, role=r, town_id=None))
    res = await client.post("/api/v1/auth/login", json={"identifier": phone, "password": pwd})
    assert res.status_code == 200
    csrf = client.cookies.get("tp_csrf")
    assert csrf is not None
    return user, csrf


async def _seed_town_and_businesses() -> tuple[str, UUID, UUID, UUID]:
    suffix = uuid4().hex[:8]
    town_slug = f"p8-town-{suffix}"
    async with db_manager.session_scope() as session:
        town = Town(
            slug=town_slug,
            name_en="Phase 8 Town",
            state_code="TS",
            center_point=wkt_point(79.1520, 17.7265),
        )
        session.add(town)
        await session.flush()
        area = Area(town_id=town.id, slug=f"area-{suffix}", name_en="Main Bazaar")
        session.add(area)
        await session.flush()

        biz_pub = Business(
            town_id=town.id,
            area_id=area.id,
            slug=f"pub-biz-{suffix}",
            name_en="Sample Green Pharmacy",
            primary_phone="+910000009001",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(79.1520, 17.7265),
            is_verified=False,
        )
        # Potential duplicate: same phone & ~50m away with similar name
        biz_dup = Business(
            town_id=town.id,
            area_id=area.id,
            slug=f"dup-biz-{suffix}",
            name_en="Sample Green Pharmacy Store",
            primary_phone="+910000009001",
            status=BusinessStatus.PENDING_REVIEW,
            location=wkt_point(79.1523, 17.7267),
            is_verified=False,
        )
        session.add_all([biz_pub, biz_dup])
        await session.flush()
        return town_slug, biz_pub.id, biz_dup.id, area.id


async def test_reviews_moderation_duplicate_and_permissions(p8_client: AsyncClient) -> None:
    town_slug, biz_id, _dup_id, _area_id = await _seed_town_and_businesses()

    # Owner cannot review own business (403)
    owner, owner_csrf = await _login_user(p8_client, roles=[UserRoleType.BUSINESS_OWNER])
    async with db_manager.session_scope() as session:
        session.add(
            BusinessMembership(business_id=biz_id, user_id=owner.id, role=MembershipRole.OWNER)
        )
    own_rev = await p8_client.post(
        f"/api/v1/towns/{town_slug}/businesses/{biz_id}/reviews",
        headers={"X-CSRF-Token": owner_csrf},
        json={"rating": 5, "comment": "Self review attempt"},
    )
    assert own_rev.status_code == 403

    # Customer 1 submits review -> starts PENDING (excluded from public avg)
    _cust1, cust1_csrf = await _login_user(p8_client)
    r1 = await p8_client.post(
        f"/api/v1/towns/{town_slug}/businesses/{biz_id}/reviews",
        headers={"X-CSRF-Token": cust1_csrf},
        json={"rating": 5, "comment": "Helpful staff"},
    )
    assert r1.status_code == 201
    rev1_id = r1.json()["data"]["id"]
    assert r1.json()["data"]["status"] == "pending"

    # Duplicate review by same user rejected (409)
    dup_rev = await p8_client.post(
        f"/api/v1/towns/{town_slug}/businesses/{biz_id}/reviews",
        headers={"X-CSRF-Token": cust1_csrf},
        json={"rating": 4},
    )
    assert dup_rev.status_code == 409

    # Before moderation, public review count is 0
    pub_before = await p8_client.get(f"/api/v1/towns/{town_slug}/businesses/{biz_id}/reviews")
    assert pub_before.json()["data"]["review_count"] == 0
    assert pub_before.json()["data"]["average_rating"] is None

    # Customer 2 submits a 3-star review; cannot edit Customer 1's review (403)
    _cust2, cust2_csrf = await _login_user(p8_client)
    r2 = await p8_client.post(
        f"/api/v1/towns/{town_slug}/businesses/{biz_id}/reviews",
        headers={"X-CSRF-Token": cust2_csrf},
        json={"rating": 3, "comment": "Decent"},
    )
    rev2_id = r2.json()["data"]["id"]
    assert (
        await p8_client.patch(
            f"/api/v1/towns/{town_slug}/reviews/{rev1_id}",
            headers={"X-CSRF-Token": cust2_csrf},
            json={"rating": 1},
        )
    ).status_code == 403

    # Non-moderator cannot moderate reviews (403)
    assert (
        await p8_client.post(
            f"/api/v1/moderation/reviews/{rev1_id}/decision",
            headers={"X-CSRF-Token": cust2_csrf},
            json={"decision": "publish"},
        )
    ).status_code == 403

    # Moderator approves both -> average rating is exactly (5 + 3) / 2 = 4.0
    _mod, mod_csrf = await _login_user(p8_client, roles=[UserRoleType.MODERATOR])
    assert (
        await p8_client.post(
            f"/api/v1/moderation/reviews/{rev1_id}/decision",
            headers={"X-CSRF-Token": mod_csrf},
            json={"decision": "publish"},
        )
    ).status_code == 200
    assert (
        await p8_client.post(
            f"/api/v1/moderation/reviews/{rev2_id}/decision",
            headers={"X-CSRF-Token": mod_csrf},
            json={"decision": "publish"},
        )
    ).status_code == 200

    pub_after = await p8_client.get(f"/api/v1/towns/{town_slug}/businesses/{biz_id}/reviews")
    assert pub_after.json()["data"]["review_count"] == 2
    assert pub_after.json()["data"]["average_rating"] == 4.0


async def test_offers_moderation_and_expired_exclusion(p8_client: AsyncClient) -> None:
    town_slug, biz_id, _dup_id, _area_id = await _seed_town_and_businesses()
    owner, owner_csrf = await _login_user(p8_client, roles=[UserRoleType.BUSINESS_OWNER])
    async with db_manager.session_scope() as session:
        session.add(
            BusinessMembership(business_id=biz_id, user_id=owner.id, role=MembershipRole.OWNER)
        )
        # Seed an already-expired active offer directly to verify expiry filter
        now = datetime.now(UTC)
        biz = await session.get(Business, biz_id)
        assert biz is not None
        session.add(
            Offer(
                town_id=biz.town_id,
                business_id=biz_id,
                title_en="Expired Offer",
                status=OfferStatus.ACTIVE,
                starts_at=now - timedelta(days=10),
                ends_at=now - timedelta(days=1),
            )
        )

    # Merchant creates offer -> starts as DRAFT (not publicly visible)
    now = datetime.now(UTC)
    created = await p8_client.post(
        f"/api/v1/businesses/{biz_id}/offers",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "title_en": "Active Festival Offer",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(days=5)).isoformat(),
        },
    )
    assert created.status_code == 201
    assert created.json()["data"]["status"] == "draft"
    offer_id = created.json()["data"]["id"]

    # Public offers excludes both draft and expired offers
    pub0 = await p8_client.get(f"/api/v1/towns/{town_slug}/offers")
    assert pub0.json()["data"] == []

    # Moderator approves -> now only the active non-expired offer is visible
    _mod, mod_csrf = await _login_user(p8_client, roles=[UserRoleType.MODERATOR])
    mod_res = await p8_client.post(
        f"/api/v1/moderation/offers/{offer_id}/decision",
        headers={"X-CSRF-Token": mod_csrf},
        json={"decision": "approve"},
    )
    assert mod_res.status_code == 200
    pub1 = await p8_client.get(f"/api/v1/towns/{town_slug}/offers")
    assert [o["title_en"] for o in pub1.json()["data"]] == ["Active Festival Offer"]


async def test_trust_verification_reports_duplicates_and_map_validation(
    p8_client: AsyncClient,
) -> None:
    town_slug, biz_id, dup_id, _area_id = await _seed_town_and_businesses()
    owner, owner_csrf = await _login_user(p8_client, roles=[UserRoleType.BUSINESS_OWNER])
    async with db_manager.session_scope() as session:
        session.add(
            BusinessMembership(business_id=biz_id, user_id=owner.id, role=MembershipRole.OWNER)
        )

    # 1. Evidence upload -> pending verification; badge remains False until moderator approves
    ev_res = await p8_client.post(
        f"/api/v1/businesses/{biz_id}/verification",
        headers={"X-CSRF-Token": owner_csrf},
        files={"file": ("shopboard.png", VALID_PNG, "image/png")},
        data={"notes": "Front board photo"},
    )
    assert ev_res.status_code == 201
    rec_id = ev_res.json()["data"]["id"]
    assert ev_res.json()["data"]["status"] == "pending"

    # 2. Incorrect-information report submission
    rep_res = await p8_client.post(
        f"/api/v1/towns/{town_slug}/reports",
        json={
            "target_type": "business",
            "target_id": str(biz_id),
            "business_id": str(biz_id),
            "reason_code": "wrong_phone",
            "description": "Number unreachable",
        },
    )
    assert rep_res.status_code == 201
    rep_id = rep_res.json()["data"]["id"]

    # 3. Moderator approves verification, resolves report, and checks duplicate listings
    _mod, mod_csrf = await _login_user(p8_client, roles=[UserRoleType.MODERATOR])
    ver_ok = await p8_client.post(
        f"/api/v1/moderation/verifications/{rec_id}/decision",
        headers={"X-CSRF-Token": mod_csrf},
        json={"decision": "approve"},
    )
    assert ver_ok.status_code == 200
    assert ver_ok.json()["data"]["status"] == "approved"

    res_ok = await p8_client.post(
        f"/api/v1/moderation/reports/{rep_id}/resolve",
        headers={"X-CSRF-Token": mod_csrf},
        json={"status": "resolved", "notes": "Updated contact"},
    )
    assert res_ok.status_code == 200

    dups = await p8_client.get(f"/api/v1/moderation/businesses/{biz_id}/duplicates")
    assert dups.status_code == 200
    dup_ids = [d["business_id"] for d in dups.json()["data"]]
    assert str(dup_id) in dup_ids

    # 4. Map pins: returns ONLY published verified business (excludes pending duplicate)
    pins_ok = await p8_client.get(
        f"/api/v1/towns/{town_slug}/map/businesses",
        params={"min_lat": 17.70, "max_lat": 17.75, "min_lng": 79.10, "max_lng": 79.20},
    )
    assert pins_ok.status_code == 200
    pins = pins_ok.json()["data"]
    assert len(pins) == 1
    assert pins[0]["id"] == str(biz_id)
    assert pins[0]["is_verified"] is True
    assert "google.com/maps/dir" in pins[0]["directions_url"]

    # Invalid map bounding box (min_lat >= max_lat) rejected with 422
    bad_bbox = await p8_client.get(
        f"/api/v1/towns/{town_slug}/map/businesses",
        params={"min_lat": 17.80, "max_lat": 17.70, "min_lng": 79.10, "max_lng": 79.20},
    )
    assert bad_bbox.status_code == 422
