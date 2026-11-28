"""Phase 11 tests: Analytics ingestion, funnel auth, Redis cache headers, and latency metrics."""

import hashlib
import hmac
import json
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.metrics import metrics_registry
from app.core.redis import redis_manager
from app.core.security import hash_password
from app.main import create_app
from app.modules.catalog.models import Category
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.listings.models import Business, BusinessStatus
from app.modules.monetization.models import SubscriptionPlan
from app.modules.towns.models import Town
from app.shared.repository import wkt_point

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to a PostGIS database to run analytics & performance tests.",
)


class _FakeAsyncRedis:
    """Minimal in-memory async Redis stub for deterministic cache HIT/MISS verification."""

    def __init__(self) -> None:
        self._store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self._store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self._store[key] = value
        return True

    async def aclose(self) -> None:
        self._store.clear()


async def _register_and_login(
    client: AsyncClient, *, phone: str, role: UserRoleType = UserRoleType.CUSTOMER
) -> tuple[str, str]:
    pwd = "StrongPassword!123"
    async with db_manager.session_scope() as session:
        user = User(
            phone_e164=phone,
            full_name=f"User {phone[-4:]}",
            password_hash=hash_password(pwd),
            phone_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role=role))
        user_id = str(user.id)
    login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": phone, "password": pwd},
    )
    assert login.status_code == 200
    csrf = login.cookies.get("tp_csrf")
    assert csrf
    return user_id, csrf


@pytest.mark.asyncio
async def test_phase11_analytics_caching_and_performance_monitoring() -> None:
    metrics_registry.reset()
    settings = Settings(
        app_env="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        redis_url="",
        cookie_secure=False,
        otp_dev_echo=True,
        payment_webhook_secret="phase11-webhook-secret",
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    db_manager.init(settings)
    fake_redis = _FakeAsyncRedis()
    redis_manager._client = fake_redis  # type: ignore[assignment]

    suffix = uuid4().hex[:6]
    try:
        async with db_manager.session_scope() as session:
            town = Town(
                slug=f"perf-town-{suffix}",
                name_en=f"Perf Town {suffix}",
                state_code="TS",
                country_code="IN",
                center_point=wkt_point(79.1520, 17.7265),
            )
            cat = Category(slug=f"perf-cat-{suffix}", name_en="Perf Cat")
            plan = SubscriptionPlan(
                code=f"growth_{suffix}",
                name_en="Growth",
                duration_days=30,
                base_price_paise=99900,
                features={"max_photos": 20, "analytics_access": True},
            )
            session.add_all([town, cat, plan])
            await session.flush()
            town_id = town.id
            town_slug = town.slug
            cat_id = cat.id
            plan_code = plan.code

        transport = ASGITransport(app=app)
        async with (
            AsyncClient(transport=transport, base_url="http://test") as owner_client,
            AsyncClient(transport=transport, base_url="http://test") as other_client,
            AsyncClient(transport=transport, base_url="http://test") as admin_client,
        ):
            _, owner_csrf = await _register_and_login(
                owner_client, phone=f"+919100{uuid4().int % 1000000:06d}"
            )
            _, _other_csrf = await _register_and_login(
                other_client, phone=f"+919200{uuid4().int % 1000000:06d}"
            )
            _, _admin_csrf = await _register_and_login(
                admin_client,
                phone=f"+919300{uuid4().int % 1000000:06d}",
                role=UserRoleType.ADMIN,
            )

            # Create a business and publish it
            create_res = await owner_client.post(
                "/api/v1/businesses",
                headers={"X-CSRF-Token": owner_csrf},
                json={
                    "town_id": str(town_id),
                    "name_en": f"Perf Bistro {suffix}",
                    "short_description_en": "Fast local bistro",
                    "primary_phone": "+919876543210",
                    "location": {"lat": 17.724, "lng": 79.152},
                    "category_ids": [str(cat_id)],
                },
            )
            assert create_res.status_code == 201
            biz_id = create_res.json()["data"]["id"]

            async with db_manager.session_scope() as session:
                biz = await session.get(Business, biz_id)
                assert biz is not None
                biz.status = BusinessStatus.PUBLISHED

            # 1. Public analytics batch ingestion (all public engagement types)
            batch_res = await other_client.post(
                "/api/v1/analytics/events",
                json={
                    "events": [
                        {"business_id": biz_id, "event_type": "search_impression"},
                        {"business_id": biz_id, "event_type": "profile_view"},
                        {"business_id": biz_id, "event_type": "call_click"},
                        {"business_id": biz_id, "event_type": "whatsapp_click"},
                        {"business_id": biz_id, "event_type": "directions_click"},
                        {"business_id": biz_id, "event_type": "offer_view"},
                        {"business_id": biz_id, "event_type": "offer_click"},
                        # Unknown business must be dropped silently
                        {"business_id": str(uuid4()), "event_type": "profile_view"},
                    ]
                },
            )
            assert batch_res.status_code == 202
            assert batch_res.json()["data"] == {"accepted": 7, "dropped": 1}
            assert batch_res.headers["cache-control"] == "no-store"

            # Clients cannot spoof server-only subscription_conversion events
            spoof_res = await other_client.post(
                "/api/v1/analytics/events",
                json={"business_id": biz_id, "event_type": "subscription_conversion"},
            )
            assert spoof_res.status_code == 422

            # 2. Paid subscription webhook emits subscription_conversion automatically
            checkout = await owner_client.post(
                f"/api/v1/businesses/{biz_id}/subscriptions/checkout",
                headers={"X-CSRF-Token": owner_csrf},
                json={"plan_code": plan_code, "auto_renew": False},
            )
            assert checkout.status_code == 201
            order_id = checkout.json()["data"]["provider_order_id"]
            webhook_body = json.dumps(
                {
                    "event_id": f"evt_perf_{suffix}",
                    "event_type": "payment.captured",
                    "order_id": order_id,
                }
            ).encode("utf-8")
            sig = hmac.new(
                settings.payment_webhook_secret.encode("utf-8"), webhook_body, hashlib.sha256
            ).hexdigest()
            wh_res = await other_client.post(
                "/api/v1/monetization/webhooks/local_hmac",
                content=webhook_body,
                headers={"X-Webhook-Signature": sig, "Content-Type": "application/json"},
            )
            assert wh_res.status_code == 200

            # 3. Funnel summary enforces business ownership (no auth weakening)
            denied_summary = await other_client.get(
                f"/api/v1/analytics/businesses/{biz_id}/summary"
            )
            assert denied_summary.status_code == 403

            owner_summary = await owner_client.get(f"/api/v1/analytics/businesses/{biz_id}/summary")
            assert owner_summary.status_code == 200
            assert owner_summary.headers["cache-control"] == "no-store"
            funnel = owner_summary.json()["data"]
            assert funnel["search_impressions"] == 1
            assert funnel["profile_views"] == 1
            assert funnel["call_clicks"] == 1
            assert funnel["whatsapp_clicks"] == 1
            assert funnel["directions_clicks"] == 1
            assert funnel["offer_views"] == 1
            assert funnel["offer_clicks"] == 1
            assert funnel["subscription_conversions"] == 1
            assert funnel["total_events"] == 8

            # 4. Public read endpoints return CDN Cache-Control + Redis MISS -> HIT
            t1 = await other_client.get("/api/v1/towns")
            assert t1.status_code == 200
            assert t1.headers["x-cache"] == "MISS"
            assert "s-maxage=300" in t1.headers["cache-control"]
            assert "Server-Timing" in t1.headers
            assert "X-Response-Time-Ms" in t1.headers

            t2 = await other_client.get("/api/v1/towns")
            assert t2.status_code == 200
            assert t2.headers["x-cache"] == "HIT"

            s1 = await other_client.get(f"/api/v1/towns/{town_slug}/search?q=Bistro")
            assert s1.status_code == 200
            assert s1.headers["x-cache"] == "MISS"
            s2 = await other_client.get(f"/api/v1/towns/{town_slug}/search?q=Bistro")
            assert s2.status_code == 200
            assert s2.headers["x-cache"] == "HIT"

            # 5. Web Vitals RUM + admin-only performance monitoring endpoint
            wv = await other_client.post(
                "/api/v1/analytics/web-vitals",
                json={"metric": "LCP", "value": 1420.5, "path": "/en/jangaon"},
            )
            assert wv.status_code == 202

            perf_denied = await other_client.get("/api/v1/admin/performance")
            assert perf_denied.status_code == 403

            perf_ok = await admin_client.get("/api/v1/admin/performance")
            assert perf_ok.status_code == 200
            snap = perf_ok.json()["data"]
            assert snap["total_requests"] >= 5
            assert snap["api_p95_target_ms"] == 300.0
            lcp_row = next(v for v in snap["web_vitals"] if v["metric"] == "LCP")
            assert lcp_row["samples"] == 1
            assert lcp_row["p75"] == 1420.5
            assert lcp_row["within_target"] is True
    finally:
        redis_manager._client = None
        await db_manager.close()
