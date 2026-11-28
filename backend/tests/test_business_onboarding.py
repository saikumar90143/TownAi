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
from app.modules.catalog.models import Category
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL/PostGIS onboarding integration tests.",
)

# Minimal valid 1x1 PNG header + bytes for magic-byte upload tests
VALID_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
async def onboarding_client(tmp_path: Path) -> AsyncIterator[AsyncClient]:
    assert TEST_DATABASE_URL is not None
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=None,
        auth_secret_key="test-onboarding-secret",
        media_storage_dir=str(tmp_path / "uploads"),
        media_max_size_bytes=1024,  # 1 KB limit in test to verify 413 cleanly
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


async def _seed_ref_data() -> tuple[UUID, UUID, UUID]:
    suffix = uuid4().hex[:8]
    async with db_manager.session_scope() as session:
        town = Town(
            slug=f"onb-town-{suffix}",
            name_en="Onboarding Test Town",
            state_code="TS",
            center_point=wkt_point(79.15, 17.72),
        )
        session.add(town)
        await session.flush()

        area = Area(town_id=town.id, slug=f"area-{suffix}", name_en="Central Area")
        cat = Category(slug=f"cat-{suffix}", name_en="Healthcare")
        session.add_all([area, cat])
        await session.flush()
        return town.id, area.id, cat.id


async def _create_and_login(
    client: AsyncClient,
    *,
    verified: bool = True,
    roles: list[UserRoleType] | None = None,
) -> tuple[User, str]:
    phone = f"+9188{uuid4().int % 100000000:08d}"
    password = "StrongPassword!1"
    async with db_manager.session_scope() as session:
        user = User(
            phone_e164=phone,
            password_hash=hash_password(password),
            phone_verified_at=datetime.now(UTC) if verified else None,
        )
        session.add(user)
        await session.flush()
        for role in roles or [UserRoleType.CUSTOMER]:
            session.add(UserRole(user_id=user.id, role=role, town_id=None))

    res = await client.post(
        "/api/v1/auth/login",
        json={"identifier": phone, "password": password},
    )
    assert res.status_code == 200, res.text
    csrf = client.cookies.get("tp_csrf")
    assert csrf is not None
    return user, csrf


async def test_onboarding_lifecycle_ownership_and_publishing_states(
    onboarding_client: AsyncClient,
) -> None:
    town_id, area_id, cat_id = await _seed_ref_data()

    # 1. Owner registers business -> starts as DRAFT (never published)
    _owner, owner_csrf = await _create_and_login(onboarding_client, verified=True)
    create_res = await onboarding_client.post(
        "/api/v1/businesses",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "town_id": str(town_id),
            "area_id": str(area_id),
            "name_en": "Fictional Sample Pharmacy",
            "name_te": "నమూనా ఫార్మసీ",
            "short_description_en": "Fictional test business",
            "address_line_en": "10 Sample St",
            "location": {"lat": 17.7265, "lng": 79.1520},
            "category_ids": [str(cat_id)],
            "website_url": "https://example.test",
            "social_links": {"instagram": "https://instagram.com/example"},
        },
    )
    assert create_res.status_code == 201, create_res.text
    biz = create_res.json()["data"]
    biz_id = biz["id"]
    assert biz["status"] == "draft"
    assert biz["is_verified"] is False
    initial_score = biz["completeness"]["score"]

    # 2. Add hours, service, offer, and staff invitation -> completeness increases
    hours_res = await onboarding_client.put(
        f"/api/v1/businesses/{biz_id}/hours",
        headers={"X-CSRF-Token": owner_csrf},
        json={"hours": [{"day_of_week": 0, "open_time": "09:00:00", "close_time": "21:00:00"}]},
    )
    assert hours_res.status_code == 200

    svc_res = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/catalog-items",
        headers={"X-CSRF-Token": owner_csrf},
        json={"item_type": "service", "name_en": "BP Check (Demo)", "price_paise": 5000},
    )
    assert svc_res.status_code == 201

    now = datetime.now(UTC)
    offer_res = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/offers",
        headers={"X-CSRF-Token": owner_csrf},
        json={
            "title_en": "Demo 10% Off",
            "starts_at": now.isoformat(),
            "ends_at": (now + timedelta(days=10)).isoformat(),
        },
    )
    assert offer_res.status_code == 201

    invite_res = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/team/invitations",
        headers={"X-CSRF-Token": owner_csrf},
        json={"invited_phone_e164": "+919999999901", "role": "staff"},
    )
    assert invite_res.status_code == 201

    refreshed = await onboarding_client.get(f"/api/v1/businesses/{biz_id}")
    assert refreshed.json()["data"]["completeness"]["score"] > initial_score

    # 3. Owner submits for review -> status becomes pending_review (still NOT published)
    submit_res = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/submit",
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert submit_res.status_code == 200
    assert submit_res.json()["data"]["status"] == "pending_review"
    assert submit_res.json()["data"]["is_verified"] is False

    # 4. Owner CANNOT self-approve/publish (403)
    self_approve = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/moderate",
        headers={"X-CSRF-Token": owner_csrf},
        json={"decision": "approve"},
    )
    assert self_approve.status_code == 403

    # 5. Unrelated user CANNOT read or mutate this business (IDOR prevented)
    _other, other_csrf = await _create_and_login(onboarding_client, verified=True)
    assert (await onboarding_client.get(f"/api/v1/businesses/{biz_id}")).status_code == 403
    assert (
        await onboarding_client.patch(
            f"/api/v1/businesses/{biz_id}",
            headers={"X-CSRF-Token": other_csrf},
            json={"name_en": "Hijacked Name"},
        )
    ).status_code == 403

    # 6. Authorized moderator approves -> published + verified
    _mod, mod_csrf = await _create_and_login(
        onboarding_client, verified=True, roles=[UserRoleType.MODERATOR]
    )
    approve_res = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/moderate",
        headers={"X-CSRF-Token": mod_csrf},
        json={"decision": "approve", "notes": "Verified sample listing"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["data"]["status"] == "published"
    assert approve_res.json()["data"]["is_verified"] is True


async def test_secure_media_uploads_and_validation(onboarding_client: AsyncClient) -> None:
    town_id, _area_id, cat_id = await _seed_ref_data()
    _owner, csrf = await _create_and_login(onboarding_client, verified=False)

    # Validation: reject javascript: URL
    bad_url = await onboarding_client.post(
        "/api/v1/businesses",
        headers={"X-CSRF-Token": csrf},
        json={
            "town_id": str(town_id),
            "name_en": "Bad URL Biz",
            "location": {"lat": 17.72, "lng": 79.15},
            "category_ids": [str(cat_id)],
            "website_url": "javascript:alert(1)",
        },
    )
    assert bad_url.status_code == 422

    # Create valid draft business
    created = await onboarding_client.post(
        "/api/v1/businesses",
        headers={"X-CSRF-Token": csrf},
        json={
            "town_id": str(town_id),
            "name_en": "Upload Test Biz",
            "location": {"lat": 17.72, "lng": 79.15},
            "category_ids": [str(cat_id)],
        },
    )
    biz_id = created.json()["data"]["id"]

    # Unverified phone cannot submit for review
    unverified_submit = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/submit",
        headers={"X-CSRF-Token": csrf},
    )
    assert unverified_submit.status_code == 400
    assert unverified_submit.json()["error"]["code"] == "PHONE_NOT_VERIFIED"

    # Valid PNG upload succeeds (201)
    ok_upload = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/media",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("shop.png", VALID_PNG_BYTES, "image/png")},
    )
    assert ok_upload.status_code == 201
    assert ok_upload.json()["data"]["mime_type"] == "image/png"

    # Spoofed MIME (plain text claiming to be PNG) rejected (400)
    spoofed = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/media",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("evil.png", b"<script>alert(1)</script>", "image/png")},
    )
    assert spoofed.status_code == 400
    assert spoofed.json()["error"]["code"] == "INVALID_FILE_CONTENT"

    # Disallowed MIME type rejected (400)
    bad_mime = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/media",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("shell.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_mime.status_code == 400
    assert bad_mime.json()["error"]["code"] == "INVALID_FILE_TYPE"

    # Oversized PNG (> 1 KB test limit) rejected (413)
    oversized = await onboarding_client.post(
        f"/api/v1/businesses/{biz_id}/media",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("huge.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 2048, "image/png")},
    )
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "FILE_TOO_LARGE"
