import json
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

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
)
from app.modules.moderation.models import AuditLog
from app.modules.monetization.models import Subscription, SubscriptionPlan
from app.modules.monetization.provider import compute_hmac_signature
from app.modules.monetization.service import MonetizationService
from app.modules.towns.models import Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
WEBHOOK_SECRET = "test-webhook-hmac-secret"

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run Phase 9 PostGIS monetization tests.",
)


@pytest.fixture
async def billing_client() -> AsyncIterator[AsyncClient]:
    assert TEST_DATABASE_URL is not None
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=None,
        auth_secret_key="phase9-test-secret",
        payment_provider="mock",
        payment_webhook_secret=WEBHOOK_SECRET,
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


async def _seed_plans_and_business() -> tuple[str, UUID, str, str]:
    suffix = uuid4().hex[:8]
    free_code = f"free-{suffix}"
    growth_code = f"growth-{suffix}"
    premium_code = f"premium-{suffix}"

    async with db_manager.session_scope() as session:
        session.add_all(
            [
                SubscriptionPlan(
                    code=free_code,
                    name_en="Free",
                    duration_days=365,
                    base_price_paise=0,
                    features={"max_photos": 5, "max_active_offers": 1, "sponsored_slots": 0},
                ),
                SubscriptionPlan(
                    code=growth_code,
                    name_en="Growth",
                    duration_days=30,
                    base_price_paise=49900,
                    features={
                        "max_photos": 15,
                        "max_active_offers": 5,
                        "sponsored_slots": 1,
                        "analytics_access": True,
                    },
                ),
                SubscriptionPlan(
                    code=premium_code,
                    name_en="Premium",
                    duration_days=30,
                    base_price_paise=99900,
                    features={
                        "max_photos": 30,
                        "max_active_offers": 15,
                        "sponsored_slots": 3,
                        "analytics_access": True,
                    },
                ),
            ]
        )
        town = Town(
            slug=f"pay-town-{suffix}",
            name_en="Billing Town",
            state_code="TS",
            center_point=wkt_point(79.15, 17.72),
        )
        session.add(town)
        await session.flush()

        biz = Business(
            town_id=town.id,
            slug=f"pay-biz-{suffix}",
            name_en="Sample Billing Biz",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(79.151, 17.721),
        )
        session.add(biz)
        await session.flush()
        return town.slug, biz.id, growth_code, premium_code


async def _create_and_login(client: AsyncClient) -> tuple[User, str]:
    phone = f"+9182{uuid4().int % 100000000:08d}"
    pwd = "StrongPassword!1"
    async with db_manager.session_scope() as session:
        user = User(
            phone_e164=phone,
            password_hash=hash_password(pwd),
            phone_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role=UserRoleType.BUSINESS_OWNER, town_id=None))
    res = await client.post("/api/v1/auth/login", json={"identifier": phone, "password": pwd})
    assert res.status_code == 200
    csrf = client.cookies.get("tp_csrf")
    assert csrf is not None
    return user, csrf


async def test_checkout_webhook_idempotency_entitlements_and_campaigns(
    billing_client: AsyncClient,
) -> None:
    _town_slug, biz_id, growth_code, _premium_code = await _seed_plans_and_business()

    # 1. Plans list returns configurable DB plans
    plans_res = await billing_client.get("/api/v1/monetization/plans")
    assert plans_res.status_code == 200
    assert any(p["code"] == growth_code for p in plans_res.json()["data"])

    # 2. Unrelated user CANNOT initiate checkout (ownership validated -> 403)
    _stranger, stranger_csrf = await _create_and_login(billing_client)
    unauth_checkout = await billing_client.post(
        f"/api/v1/businesses/{biz_id}/subscriptions/checkout",
        headers={"X-CSRF-Token": stranger_csrf},
        json={"plan_code": growth_code},
    )
    assert unauth_checkout.status_code == 403

    # 3. Owner initiates checkout -> subscription stays PENDING (no client-side success trust!)
    owner, owner_csrf = await _create_and_login(billing_client)
    async with db_manager.session_scope() as session:
        session.add(
            BusinessMembership(business_id=biz_id, user_id=owner.id, role=MembershipRole.OWNER)
        )

    checkout = await billing_client.post(
        f"/api/v1/businesses/{biz_id}/subscriptions/checkout",
        headers={"X-CSRF-Token": owner_csrf},
        json={"plan_code": growth_code, "auto_renew": True},
    )
    assert checkout.status_code == 201
    co_data = checkout.json()["data"]
    assert co_data["subscription_status"] == "pending"
    order_id = co_data["provider_order_id"]
    sub_id = co_data["subscription_id"]

    # Before webhook, entitlements remain FREE (cannot create sponsored campaign -> 403)
    now = datetime.now(UTC)
    pre_camp = await billing_client.post(
        f"/api/v1/businesses/{biz_id}/campaigns",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "title": "Blocked Before Payment",
            "starts_at": now.isoformat(),
            "ends_at": (now + timedelta(days=7)).isoformat(),
        },
    )
    assert pre_camp.status_code == 403
    assert pre_camp.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"

    # 4. Tampered webhook signature rejected (401)
    evt_payload = json.dumps(
        {"event_id": f"evt_{uuid4().hex}", "event_type": "payment.captured", "order_id": order_id}
    ).encode("utf-8")
    bad_sig = await billing_client.post(
        "/api/v1/monetization/webhooks/mock",
        content=evt_payload,
        headers={"X-Webhook-Signature": "forged-signature"},
    )
    assert bad_sig.status_code == 401

    # 5. Valid signed payment.captured webhook activates subscription & marks invoice PAID
    valid_sig = compute_hmac_signature(evt_payload, WEBHOOK_SECRET)
    wh1 = await billing_client.post(
        "/api/v1/monetization/webhooks/mock",
        content=evt_payload,
        headers={"X-Webhook-Signature": valid_sig},
    )
    assert wh1.status_code == 200
    assert wh1.json()["data"]["duplicate"] is False
    assert wh1.json()["data"]["processed"] is True

    # 6. Duplicate webhook with same event_id is idempotently ignored
    wh2 = await billing_client.post(
        "/api/v1/monetization/webhooks/mock",
        content=evt_payload,
        headers={"X-Webhook-Signature": valid_sig},
    )
    assert wh2.status_code == 200
    assert wh2.json()["data"]["duplicate"] is True
    assert wh2.json()["data"]["processed"] is False

    # Invoice is PAID & entitlements upgraded to Growth
    invoices = await billing_client.get(f"/api/v1/businesses/{biz_id}/invoices")
    assert invoices.json()["data"][0]["status"] == "paid"

    ent = await billing_client.get(f"/api/v1/businesses/{biz_id}/entitlements")
    assert ent.json()["data"]["plan_code"] == growth_code
    assert ent.json()["data"]["sponsored_slots"] == 1

    # 7. Sponsored campaign creation + analytics (impressions, clicks, CTR)
    camp_res = await billing_client.post(
        f"/api/v1/businesses/{biz_id}/campaigns",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "title": "Featured Growth Campaign",
            "starts_at": now.isoformat(),
            "ends_at": (now + timedelta(days=7)).isoformat(),
        },
    )
    assert camp_res.status_code == 201
    camp_id = camp_res.json()["data"]["id"]

    await billing_client.post(
        f"/api/v1/campaigns/{camp_id}/events", json={"event_type": "impression"}
    )
    await billing_client.post(
        f"/api/v1/campaigns/{camp_id}/events", json={"event_type": "impression"}
    )
    ev = await billing_client.post(
        f"/api/v1/campaigns/{camp_id}/events", json={"event_type": "click"}
    )
    assert ev.json()["data"]["impressions"] == 2
    assert ev.json()["data"]["clicks"] == 1
    assert ev.json()["data"]["ctr_percent"] == 50.0

    # 8. Cancellation records audit log
    cancel = await billing_client.post(
        f"/api/v1/businesses/{biz_id}/subscriptions/{sub_id}/cancel",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert cancel.status_code == 200
    assert cancel.json()["data"]["status"] == "cancelled"

    async with db_manager.session_scope() as session:
        audits = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_id == UUID(sub_id),
                        AuditLog.action.in_(["subscription.activated", "subscription.cancelled"]),
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(audits) == 2


async def test_failed_payment_and_expired_subscription_lose_entitlements(
    billing_client: AsyncClient,
) -> None:
    _town_slug, biz_id, growth_code, premium_code = await _seed_plans_and_business()
    owner, owner_csrf = await _create_and_login(billing_client)
    async with db_manager.session_scope() as session:
        session.add(
            BusinessMembership(business_id=biz_id, user_id=owner.id, role=MembershipRole.OWNER)
        )

    # 1. Failed payment marks subscription PAST_DUE and grants zero paid entitlements
    co1 = await billing_client.post(
        f"/api/v1/businesses/{biz_id}/subscriptions/checkout",
        headers={"X-CSRF-Token": owner_csrf},
        json={"plan_code": growth_code},
    )
    order1 = co1.json()["data"]["provider_order_id"]
    fail_body = json.dumps(
        {"event_id": f"evt_fail_{uuid4().hex}", "event_type": "payment.failed", "order_id": order1}
    ).encode("utf-8")
    fail_wh = await billing_client.post(
        "/api/v1/monetization/webhooks/mock",
        content=fail_body,
        headers={"X-Webhook-Signature": compute_hmac_signature(fail_body, WEBHOOK_SECRET)},
    )
    assert fail_wh.status_code == 200

    ent_after_fail = await billing_client.get(f"/api/v1/businesses/{biz_id}/entitlements")
    assert ent_after_fail.json()["data"]["plan_code"] == "free"
    assert ent_after_fail.json()["data"]["sponsored_slots"] == 0

    # 2. Activated Premium subscription that expires loses entitlements immediately
    co2 = await billing_client.post(
        f"/api/v1/businesses/{biz_id}/subscriptions/checkout",
        headers={"X-CSRF-Token": owner_csrf},
        json={"plan_code": premium_code},
    )
    sub2_id = UUID(co2.json()["data"]["subscription_id"])
    order2 = co2.json()["data"]["provider_order_id"]
    cap_body = json.dumps(
        {"event_id": f"evt_cap_{uuid4().hex}", "event_type": "payment.captured", "order_id": order2}
    ).encode("utf-8")
    await billing_client.post(
        "/api/v1/monetization/webhooks/mock",
        content=cap_body,
        headers={"X-Webhook-Signature": compute_hmac_signature(cap_body, WEBHOOK_SECRET)},
    )

    # Expire the subscription in DB & run expiry sweep
    async with db_manager.session_scope() as session:
        await session.execute(
            update(Subscription)
            .where(Subscription.id == sub2_id)
            .values(
                starts_at=datetime.now(UTC) - timedelta(days=31),
                ends_at=datetime.now(UTC) - timedelta(hours=1),
            )
        )
    async with db_manager.session_scope() as session:
        expired_count = await MonetizationService(session, None).expire_overdue_subscriptions()  # type: ignore[arg-type]
        assert expired_count >= 1

    ent_expired = await billing_client.get(f"/api/v1/businesses/{biz_id}/entitlements")
    assert ent_expired.json()["data"]["plan_code"] == "free"
    assert ent_expired.json()["data"]["sponsored_slots"] == 0
