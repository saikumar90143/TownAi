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
from app.modules.identity.models import AuthSession, OtpChallenge, User, UserRole, UserRoleType
from app.modules.listings.models import Business, BusinessMembership, MembershipRole
from app.modules.moderation.models import AuditLog
from app.modules.towns.models import Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL/PostGIS auth & RBAC integration tests.",
)


@pytest.fixture
async def auth_app_client() -> AsyncIterator[AsyncClient]:
    assert TEST_DATABASE_URL is not None
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=None,
        auth_secret_key="test-only-ephemeral-secret",
        otp_resend_cooldown_seconds=60,
        login_rate_limit_max=3,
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


async def _seed_user_with_password(
    *,
    phone: str,
    password: str,
    email: str | None = None,
    roles: list[tuple[UserRoleType, UUID | None]] | None = None,
) -> User:
    async with db_manager.session_scope() as session:
        user = User(
            phone_e164=phone,
            email=email,
            password_hash=hash_password(password),
            phone_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        for role, town_id in roles or [(UserRoleType.CUSTOMER, None)]:
            session.add(UserRole(user_id=user.id, role=role, town_id=town_id))
        return user


async def _login_client(client: AsyncClient, identifier: str, password: str) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )
    assert res.status_code == 200, res.text
    csrf_cookie = client.cookies.get("tp_csrf")
    assert csrf_cookie is not None
    return csrf_cookie


async def test_register_otp_verify_cookies_csrf_and_logout(auth_app_client: AsyncClient) -> None:
    phone = f"+9191{uuid4().int % 100000000:08d}"
    reg = await auth_app_client.post(
        "/api/v1/auth/register",
        json={
            "phone_e164": phone,
            "email": f"user-{uuid4().hex[:6]}@example.test",
            "password": "StrongPassword!1",
            "full_name": "Sample Resident",
        },
    )
    assert reg.status_code == 201
    otp_code = reg.json()["data"]["dev_otp_code"]
    assert otp_code is not None

    # Resend cooldown blocks immediate re-request
    resend = await auth_app_client.post("/api/v1/auth/otp/request", json={"phone_e164": phone})
    assert resend.status_code == 429

    verify = await auth_app_client.post(
        "/api/v1/auth/otp/verify",
        json={"phone_e164": phone, "code": otp_code},
    )
    assert verify.status_code == 200
    set_cookie_headers = verify.headers.get_list("set-cookie")
    session_cookie_hdr = next(h for h in set_cookie_headers if h.startswith("tp_session="))
    assert "HttpOnly" in session_cookie_hdr
    assert "SameSite=lax" in session_cookie_hdr

    # /me works with HttpOnly cookie
    me = await auth_app_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["phone_e164"] == phone
    assert "password_hash" not in me.json()["data"]

    # Logout without CSRF header fails with 403
    no_csrf = await auth_app_client.post("/api/v1/auth/logout")
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # Logout with valid CSRF header revokes session
    csrf = auth_app_client.cookies.get("tp_csrf")
    assert csrf is not None
    out = await auth_app_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert out.status_code == 200

    # Subsequent /me is rejected
    after_logout = await auth_app_client.get("/api/v1/auth/me")
    assert after_logout.status_code == 401


async def test_expired_otp_and_login_rate_limiting(auth_app_client: AsyncClient) -> None:
    phone = f"+9192{uuid4().int % 100000000:08d}"
    req = await auth_app_client.post("/api/v1/auth/otp/request", json={"phone_e164": phone})
    assert req.status_code == 202
    code = req.json()["data"]["dev_otp_code"]

    # Expire OTP challenge in DB
    async with db_manager.session_scope() as session:
        await session.execute(
            update(OtpChallenge)
            .where(OtpChallenge.phone_e164 == phone)
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=10))
        )

    expired_res = await auth_app_client.post(
        "/api/v1/auth/otp/verify",
        json={"phone_e164": phone, "code": code},
    )
    assert expired_res.status_code == 400
    assert expired_res.json()["error"]["code"] == "INVALID_OTP"

    # Generic login error + login rate limiting (limit=3 in fixture)
    target_id = f"nobody-{uuid4().hex[:6]}@example.test"
    for _ in range(3):
        r = await auth_app_client.post(
            "/api/v1/auth/login",
            json={"identifier": target_id, "password": "wrong"},
        )
        assert r.status_code == 401
        assert r.json()["error"]["message"] == "Invalid credentials."

    limited = await auth_app_client.post(
        "/api/v1/auth/login",
        json={"identifier": target_id, "password": "wrong"},
    )
    assert limited.status_code == 429


async def test_expired_session_is_rejected(auth_app_client: AsyncClient) -> None:
    phone = f"+9193{uuid4().int % 100000000:08d}"
    user = await _seed_user_with_password(phone=phone, password="Password123!")
    await _login_client(auth_app_client, phone, "Password123!")

    # Force session expiration in DB
    async with db_manager.session_scope() as session:
        await session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user.id)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=5))
        )

    res = await auth_app_client.get("/api/v1/auth/me")
    assert res.status_code == 401


async def test_business_dashboard_idor_and_staff_permissions(
    auth_app_client: AsyncClient,
) -> None:
    suffix = uuid4().hex[:8]
    async with db_manager.session_scope() as session:
        town = Town(
            slug=f"rbac-town-{suffix}",
            name_en="RBAC Town",
            state_code="TS",
            center_point=wkt_point(79.15, 17.72),
        )
        session.add(town)
        await session.flush()

        biz_a = Business(
            town_id=town.id,
            slug=f"biz-a-{suffix}",
            name_en="Business A",
            location=wkt_point(79.151, 17.721),
        )
        biz_b = Business(
            town_id=town.id,
            slug=f"biz-b-{suffix}",
            name_en="Business B",
            location=wkt_point(79.152, 17.722),
        )
        session.add_all([biz_a, biz_b])
        await session.flush()
        biz_a_id, biz_b_id = biz_a.id, biz_b.id

    # 1. Anonymous user cannot access business dashboard (401)
    anon_res = await auth_app_client.get(f"/api/v1/businesses/{biz_a_id}/dashboard")
    assert anon_res.status_code == 401

    # 2. Customer without membership cannot access business dashboard (403)
    customer_phone = f"+9194{uuid4().int % 100000000:08d}"
    await _seed_user_with_password(phone=customer_phone, password="Password123!")
    await _login_client(auth_app_client, customer_phone, "Password123!")
    cust_res = await auth_app_client.get(f"/api/v1/businesses/{biz_a_id}/dashboard")
    assert cust_res.status_code == 403

    # 3. Owner of Business A can edit Business A, CANNOT edit Business B (IDOR prevented)
    owner_phone = f"+9195{uuid4().int % 100000000:08d}"
    owner = await _seed_user_with_password(
        phone=owner_phone,
        password="Password123!",
        roles=[(UserRoleType.BUSINESS_OWNER, None)],
    )
    async with db_manager.session_scope() as session:
        session.add(
            BusinessMembership(business_id=biz_a_id, user_id=owner.id, role=MembershipRole.OWNER)
        )

    owner_csrf = await _login_client(auth_app_client, owner_phone, "Password123!")
    own_edit = await auth_app_client.patch(
        f"/api/v1/businesses/{biz_a_id}/settings",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert own_edit.status_code == 200

    idor_edit = await auth_app_client.patch(
        f"/api/v1/businesses/{biz_b_id}/settings",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert idor_edit.status_code == 403

    # 4. Staff of Business A can view Business A dashboard, CANNOT view Business B or edit settings
    staff_phone = f"+9196{uuid4().int % 100000000:08d}"
    staff = await _seed_user_with_password(
        phone=staff_phone,
        password="Password123!",
        roles=[(UserRoleType.BUSINESS_STAFF, None)],
    )
    async with db_manager.session_scope() as session:
        session.add(
            BusinessMembership(business_id=biz_a_id, user_id=staff.id, role=MembershipRole.STAFF)
        )

    staff_csrf = await _login_client(auth_app_client, staff_phone, "Password123!")
    staff_own_dash = await auth_app_client.get(f"/api/v1/businesses/{biz_a_id}/dashboard")
    assert staff_own_dash.status_code == 200

    staff_other_dash = await auth_app_client.get(f"/api/v1/businesses/{biz_b_id}/dashboard")
    assert staff_other_dash.status_code == 403

    staff_edit = await auth_app_client.patch(
        f"/api/v1/businesses/{biz_a_id}/settings",
        headers={"X-CSRF-Token": staff_csrf},
    )
    assert staff_edit.status_code == 403


async def test_moderator_cannot_perform_super_admin_operations(
    auth_app_client: AsyncClient,
) -> None:
    mod_phone = f"+9197{uuid4().int % 100000000:08d}"
    mod = await _seed_user_with_password(
        phone=mod_phone,
        password="Password123!",
        roles=[(UserRoleType.MODERATOR, None)],
    )
    mod_csrf = await _login_client(auth_app_client, mod_phone, "Password123!")

    mod_ok = await auth_app_client.post(
        "/api/v1/admin/moderation/ping",
        headers={"X-CSRF-Token": mod_csrf},
    )
    assert mod_ok.status_code == 200

    mod_denied = await auth_app_client.post(
        "/api/v1/admin/system/ping",
        headers={"X-CSRF-Token": mod_csrf},
    )
    assert mod_denied.status_code == 403

    # Verify audit log recorded the RBAC denial
    async with db_manager.session_scope() as session:
        logs = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.actor_user_id == mod.id,
                        AuditLog.action == "rbac.denied",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(logs) >= 1

    # Super-admin succeeds
    sa_phone = f"+9198{uuid4().int % 100000000:08d}"
    await _seed_user_with_password(
        phone=sa_phone,
        password="Password123!",
        roles=[(UserRoleType.SUPER_ADMIN, None)],
    )
    sa_csrf = await _login_client(auth_app_client, sa_phone, "Password123!")
    sa_ok = await auth_app_client.post(
        "/api/v1/admin/system/ping",
        headers={"X-CSRF-Token": sa_csrf},
    )
    assert sa_ok.status_code == 200
