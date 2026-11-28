import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.security import hash_password, rate_limiter
from app.main import create_app
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.listings.models import (
    Business,
    BusinessStatus,
    VerificationMethod,
    VerificationRecord,
    VerificationStatus,
)
from app.modules.moderation.models import AuditLog
from app.modules.towns.models import Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run Phase 10 PostGIS admin platform tests.",
)


@pytest.fixture
async def admin_client() -> AsyncIterator[AsyncClient]:
    assert TEST_DATABASE_URL is not None
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=None,
        auth_secret_key="phase10-test-secret",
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


async def _login_as(client: AsyncClient, role: UserRoleType) -> tuple[User, str]:
    phone = f"+9183{uuid4().int % 100000000:08d}"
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
    res = await client.post("/api/v1/auth/login", json={"identifier": phone, "password": pwd})
    assert res.status_code == 200
    csrf = client.cookies.get("tp_csrf")
    assert csrf is not None
    return user, csrf


async def test_admin_rbac_boundaries_and_private_evidence_redaction(
    admin_client: AsyncClient,
) -> None:
    suffix = uuid4().hex[:8]
    async with db_manager.session_scope() as session:
        town = Town(
            slug=f"adm-town-{suffix}",
            name_en="Admin Town",
            state_code="TS",
            center_point=wkt_point(79.15, 17.72),
        )
        session.add(town)
        await session.flush()

        pending_biz = Business(
            town_id=town.id,
            slug=f"pend-{suffix}",
            name_en="Pending Biz",
            status=BusinessStatus.PENDING_REVIEW,
            location=wkt_point(79.151, 17.721),
        )
        draft_biz = Business(
            town_id=town.id,
            slug=f"draft-{suffix}",
            name_en="Draft Biz",
            status=BusinessStatus.DRAFT,
            location=wkt_point(79.152, 17.722),
        )
        session.add_all([pending_biz, draft_biz])
        await session.flush()

        session.add(
            VerificationRecord(
                town_id=town.id,
                business_id=pending_biz.id,
                verification_method=VerificationMethod.DOCUMENT,
                status=VerificationStatus.PENDING,
                proof_storage_key="private/secret/id_card_12345.png",
            )
        )
        await session.flush()
        pending_id, draft_id = pending_biz.id, draft_biz.id

    # 1. Customer is blocked from admin console (403)
    customer, _cust_csrf = await _login_as(admin_client, UserRoleType.CUSTOMER)
    assert (await admin_client.get("/api/v1/admin/overview")).status_code == 403

    # 2. Moderator CAN view overview, verifications (redacted!), and safe bulk-approve
    _mod, mod_csrf = await _login_as(admin_client, UserRoleType.MODERATOR)
    assert (await admin_client.get("/api/v1/admin/overview")).status_code == 200

    ver_res = await admin_client.get("/api/v1/admin/verifications")
    assert ver_res.status_code == 200
    ver_body = ver_res.text
    assert "private/secret/id_card_12345.png" not in ver_body
    assert "proof_storage_key" not in ver_body
    assert any(i["has_evidence"] is True for i in ver_res.json()["data"]["items"])

    bulk = await admin_client.post(
        "/api/v1/admin/businesses/bulk-approve",
        headers={"X-CSRF-Token": mod_csrf},
        json={"business_ids": [str(pending_id), str(draft_id)], "notes": "Batch reviewed"},
    )
    assert bulk.status_code == 200
    assert bulk.json()["data"]["approved_ids"] == [str(pending_id)]
    assert bulk.json()["data"]["skipped_ids"] == [str(draft_id)]

    # Moderator CANNOT access admin-only or super-admin-only modules (403)
    for forbidden_path in (
        "/api/v1/admin/users",
        "/api/v1/admin/roles",
        "/api/v1/admin/payments",
        "/api/v1/admin/audit-logs",
        "/api/v1/admin/exports/audit-logs",
    ):
        assert (await admin_client.get(forbidden_path)).status_code == 403

    # 3. Admin CAN manage users (with confirmation!), create towns/categories, export CSV
    admin_user, admin_csrf = await _login_as(admin_client, UserRoleType.ADMIN)
    assert (await admin_client.get("/api/v1/admin/users")).status_code == 200
    assert (await admin_client.get("/api/v1/admin/analytics")).status_code == 200

    # Suspending a user without confirm=true is rejected (400)
    no_confirm = await admin_client.post(
        f"/api/v1/admin/users/{customer.id}/status",
        headers={"X-CSRF-Token": admin_csrf},
        json={"is_active": False, "confirm": False, "reason": "Spam account"},
    )
    assert no_confirm.status_code == 400
    assert no_confirm.json()["error"]["code"] == "CONFIRMATION_REQUIRED"

    with_confirm = await admin_client.post(
        f"/api/v1/admin/users/{customer.id}/status",
        headers={"X-CSRF-Token": admin_csrf},
        json={"is_active": False, "confirm": True, "reason": "Confirmed spam account"},
    )
    assert with_confirm.status_code == 200
    assert with_confirm.json()["data"]["is_active"] is False

    # Audited CSV export
    export_res = await admin_client.get("/api/v1/admin/exports/audit-logs")
    assert export_res.status_code == 200
    assert "text/csv" in export_res.headers["content-type"]
    assert "admin.export.audit_logs" in export_res.text

    # Admin CANNOT manage roles (super_admin only -> 403)
    assert (await admin_client.get("/api/v1/admin/roles")).status_code == 403

    # 4. Super Admin CAN list and assign roles (with confirmation)
    _sa, sa_csrf = await _login_as(admin_client, UserRoleType.SUPER_ADMIN)
    assert (await admin_client.get("/api/v1/admin/roles")).status_code == 200

    assign_res = await admin_client.post(
        "/api/v1/admin/roles",
        headers={"X-CSRF-Token": sa_csrf},
        json={"user_id": str(customer.id), "role": "moderator", "confirm": True},
    )
    assert assign_res.status_code == 201

    async with db_manager.session_scope() as session:
        export_audits = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.actor_user_id == admin_user.id,
                        AuditLog.action == "admin.export.audit_logs",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(export_audits) >= 1
