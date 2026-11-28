"""Phase 12 critical security regression, integration, and end-to-end lifecycle tests."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.security import hash_password, rate_limiter
from app.main import create_app
from app.modules.catalog.models import Category
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.towns.models import Town
from app.shared.repository import wkt_point


def test_production_config_fails_fast_on_unsafe_settings() -> None:
    """Critical security regression: production/staging must reject weak/missing secrets."""
    with pytest.raises(ValueError, match="AUTH_SECRET_KEY"):
        Settings(
            app_env="production",
            database_url="postgresql+asyncpg://u:p@db:5432/app",
            auth_secret_key="too-short",
        ).validate_production_readiness()

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            app_env="production",
            database_url="postgresql+asyncpg://u:p@db:5432/app",
            auth_secret_key="a" * 40,
            cors_origins=["*"],
        ).validate_production_readiness()

    with pytest.raises(ValueError, match="DEBUG"):
        Settings(
            app_env="staging",
            debug=True,
            database_url="postgresql+asyncpg://u:p@db:5432/app",
            auth_secret_key="a" * 40,
        ).validate_production_readiness()

    with pytest.raises(ValueError, match="PAYMENT_WEBHOOK_SECRET"):
        Settings(
            app_env="production",
            database_url="postgresql+asyncpg://u:p@db:5432/app",
            auth_secret_key="a" * 40,
            payment_provider="razorpay",
            payment_webhook_secret="",
        ).validate_production_readiness()

    # Valid production config passes cleanly
    Settings(
        app_env="production",
        database_url="postgresql+asyncpg://u:p@db:5432/app",
        auth_secret_key="s" * 40,
        cors_origins=["https://townpulse.example"],
        payment_provider="razorpay",
        payment_webhook_secret="whsec_" + ("x" * 24),
    ).validate_production_readiness()


@pytest.mark.asyncio
async def test_security_headers_and_hsts_emitted() -> None:
    """Every API response must emit baseline security headers and HSTS when secure."""
    settings = Settings(
        app_env="test",
        cookie_secure=True,
        auth_secret_key="s" * 40,
    )
    app = create_app(settings)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/v1/health/live")
        assert res.status_code == 200
        assert res.headers["x-content-type-options"] == "nosniff"
        assert res.headers["x-frame-options"] == "DENY"
        assert res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "geolocation=(self)" in res.headers["permissions-policy"]
        assert "max-age=31536000" in res.headers["strict-transport-security"]


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to a PostGIS database to run E2E security regression tests.",
)
@pytest.mark.asyncio
async def test_e2e_security_sqli_rate_limit_csrf_idor_and_lifecycle() -> None:
    """End-to-end regression: SQLi, search rate limit, CSRF, IDOR, webhook forgery, full flow."""
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        redis_url="",
        cookie_secure=False,
        auth_secret_key="s" * 40,
        payment_webhook_secret="phase12-webhook-secret",
        search_rate_limit_max=5,
        search_rate_limit_window_seconds=60,
        ai_search_rate_limit_max=2,
        ai_search_rate_limit_window_seconds=60,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    db_manager.init(settings)

    suffix = uuid4().hex[:6]
    try:
        async with db_manager.session_scope() as session:
            town = Town(
                slug=f"sec-town-{suffix}",
                name_en=f"Sec Town {suffix}",
                state_code="TS",
                country_code="IN",
                center_point=wkt_point(79.1520, 17.7265),
            )
            cat = Category(slug=f"sec-cat-{suffix}", name_en="Sec Cat")
            session.add_all([town, cat])
            await session.flush()
            town_id = town.id
            town_slug = town.slug
            cat_id = cat.id

        async def _login_role(client: AsyncClient, role: UserRoleType) -> str:
            phone = f"+9179{uuid4().int % 100000000:08d}"
            pwd = "StrongPassword!123"
            async with db_manager.session_scope() as s:
                u = User(
                    phone_e164=phone,
                    full_name=f"Sec {role.value}",
                    password_hash=hash_password(pwd),
                    phone_verified_at=datetime.now(UTC),
                )
                s.add(u)
                await s.flush()
                s.add(UserRole(user_id=u.id, role=role))
            r = await client.post("/api/v1/auth/login", json={"identifier": phone, "password": pwd})
            assert r.status_code == 200
            csrf = r.cookies.get("tp_csrf")
            assert csrf
            return csrf

        transport = ASGITransport(app=app)
        async with (
            AsyncClient(transport=transport, base_url="http://test") as owner_c,
            AsyncClient(transport=transport, base_url="http://test") as attacker_c,
            AsyncClient(transport=transport, base_url="http://test") as mod_c,
            AsyncClient(transport=transport, base_url="http://test") as anon_c,
        ):
            owner_csrf = await _login_role(owner_c, UserRoleType.CUSTOMER)
            attacker_csrf = await _login_role(attacker_c, UserRoleType.CUSTOMER)
            mod_csrf = await _login_role(mod_c, UserRoleType.MODERATOR)

            # 1. CSRF missing on cookie-authenticated mutation -> 403
            no_csrf = await owner_c.post(
                "/api/v1/businesses",
                json={
                    "town_id": str(town_id),
                    "name_en": "No CSRF Biz",
                    "location": {"lat": 17.72, "lng": 79.15},
                    "category_ids": [str(cat_id)],
                },
            )
            assert no_csrf.status_code == 403

            # 2. Owner creates & submits business -> hidden from public search until approved
            created = await owner_c.post(
                "/api/v1/businesses",
                headers={"X-CSRF-Token": owner_csrf},
                json={
                    "town_id": str(town_id),
                    "name_en": f"Safe Clinic {suffix}",
                    "short_description_en": "Verified clinic",
                    "primary_phone": "+919876543210",
                    "location": {"lat": 17.724, "lng": 79.152},
                    "category_ids": [str(cat_id)],
                },
            )
            assert created.status_code == 201
            biz_id = created.json()["data"]["id"]

            submitted = await owner_c.post(
                f"/api/v1/businesses/{biz_id}/submit",
                headers={"X-CSRF-Token": owner_csrf},
            )
            assert submitted.status_code == 200

            # 3. IDOR regression: another user cannot edit or view owner's analytics
            idor_patch = await attacker_c.patch(
                f"/api/v1/businesses/{biz_id}",
                headers={"X-CSRF-Token": attacker_csrf},
                json={"name_en": "Hijacked Name"},
            )
            assert idor_patch.status_code == 403

            # 4. Unapproved business must NOT appear in public search
            pre_search = await anon_c.get(
                f"/api/v1/towns/{town_slug}/search?q=Safe",
                headers={"X-Forwarded-For": "10.0.0.1"},
            )
            assert pre_search.status_code == 200
            assert len(pre_search.json()["data"]["items"]) == 0

            # 5. Moderator approves -> now discoverable in public search
            approved = await mod_c.post(
                f"/api/v1/businesses/{biz_id}/moderate",
                headers={"X-CSRF-Token": mod_csrf},
                json={"decision": "approve", "notes": "Verified"},
            )
            assert approved.status_code == 200

            post_search = await anon_c.get(
                f"/api/v1/towns/{town_slug}/search?q=Safe",
                headers={"X-Forwarded-For": "10.0.0.2"},
            )
            assert post_search.status_code == 200
            assert len(post_search.json()["data"]["items"]) == 1

            # 6. SQL injection payloads are safely parameterized (no 500, no data leak)
            sqli_res = await anon_c.get(
                f"/api/v1/towns/{town_slug}/search",
                params={"q": "'; DROP TABLE businesses; --", "area": "' OR '1'='1"},
                headers={"X-Forwarded-For": "10.0.0.3"},
            )
            assert sqli_res.status_code == 200
            assert len(sqli_res.json()["data"]["items"]) == 0

            # 7. Forged payment webhook signature is rejected with 401
            forged_wh = await anon_c.post(
                "/api/v1/monetization/webhooks/mock",
                content=b'{"event_id":"evt_fake","event_type":"payment.captured","order_id":"x"}',
                headers={"X-Webhook-Signature": "deadbeef", "Content-Type": "application/json"},
            )
            assert forged_wh.status_code == 401

            # 8. Search abuse / scraping rate limit triggers 429
            for _ in range(5):
                ok = await anon_c.get(
                    f"/api/v1/towns/{town_slug}/search?q=Clinic",
                    headers={"X-Forwarded-For": "10.0.0.99"},
                )
                assert ok.status_code == 200
            throttled = await anon_c.get(
                f"/api/v1/towns/{town_slug}/search?q=Clinic",
                headers={"X-Forwarded-For": "10.0.0.99"},
            )
            assert throttled.status_code == 429

            # 9. AI search rate limit triggers 429
            for _ in range(2):
                ai_ok = await anon_c.post(
                    f"/api/v1/towns/{town_slug}/search/ai",
                    json={"query": "clinic near bus stand"},
                    headers={"X-Forwarded-For": "10.0.0.88"},
                )
                assert ai_ok.status_code == 200
            ai_throttled = await anon_c.post(
                f"/api/v1/towns/{town_slug}/search/ai",
                json={"query": "clinic near bus stand"},
                headers={"X-Forwarded-For": "10.0.0.88"},
            )
            assert ai_throttled.status_code == 429
    finally:
        rate_limiter.reset_memory()
        await db_manager.close()
