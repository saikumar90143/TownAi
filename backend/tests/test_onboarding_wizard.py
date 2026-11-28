import os
import struct
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.core.exceptions import AppError
from app.core.security import hash_password, rate_limiter
from app.main import create_app
from app.modules.catalog.models import (
    AttributeValueType,
    Category,
    CategoryAttribute,
    Tag,
    TagStatus,
)
from app.modules.identity.models import User, UserRole, UserRoleType
from app.modules.listings.discoverability import normalize_tag_key, validate_tag_phrase
from app.modules.listings.storage import S3CompatibleMediaStorage, parse_image_dimensions
from app.modules.towns.models import Area, Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


def _make_png(width: int, height: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + b"\x00" * 16


# --- Pure Unit Tests (run without DB) ---


def test_tag_normalization_and_stuffing_guard() -> None:
    assert normalize_tag_key("  Best   Family Restaurant! ") == "best family restaurant"
    assert validate_tag_phrase("Chicken Biryani") == "Chicken Biryani"

    with pytest.raises(AppError):
        validate_tag_phrase("best best best restaurant")
    with pytest.raises(AppError):
        validate_tag_phrase("a")
    with pytest.raises(AppError):
        validate_tag_phrase("visit https://spam.example.com")


def test_png_dimension_parser_and_s3_presign() -> None:
    png = _make_png(800, 600)
    assert parse_image_dimensions(png, "image/png") == (800, 600)

    s3 = S3CompatibleMediaStorage(
        provider_name="r2",
        bucket="townpulse-media",
        region="auto",
        endpoint_url="https://example.r2.cloudflarestorage.com",
        access_key_id="AKIA_TEST_KEY",
        secret_access_key="SECRET_TEST_KEY",
    )
    presigned = s3.create_presigned_upload(
        storage_key="businesses/123/photo.png",
        content_type="image/png",
        max_size_bytes=1024,
    )
    assert presigned.provider == "r2"
    assert presigned.method == "PUT"
    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in presigned.upload_url
    assert "X-Amz-Signature=" in presigned.upload_url


# --- PostgreSQL/PostGIS Integration Tests ---


@pytest.fixture
async def wizard_client(tmp_path: Path) -> AsyncIterator[AsyncClient]:
    if not TEST_DATABASE_URL:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL/PostGIS wizard tests.")
    rate_limiter.reset_memory()
    settings = Settings(
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=None,
        auth_secret_key="test-wizard-secret",
        media_storage_dir=str(tmp_path / "uploads"),
        media_max_size_bytes=1024 * 1024,
        media_max_width_px=2000,
        media_max_height_px=2000,
        map_default_town_radius_km=25.0,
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


async def _seed_wizard_ref() -> tuple[UUID, UUID, UUID, UUID, UUID]:
    suffix = uuid4().hex[:8]
    async with db_manager.session_scope() as session:
        town = Town(
            slug=f"wiz-town-{suffix}",
            name_en="Wizard Test Town",
            state_code="TS",
            center_point=wkt_point(79.15, 17.72),
        )
        session.add(town)
        await session.flush()

        area = Area(town_id=town.id, slug=f"wiz-area-{suffix}", name_en="Station Road")
        cat1 = Category(slug=f"wiz-rest-{suffix}", name_en="Restaurants")
        cat2 = Category(slug=f"wiz-cafe-{suffix}", name_en="Cafes")
        session.add_all([area, cat1, cat2])
        await session.flush()

        attr = CategoryAttribute(
            category_id=cat1.id,
            key="home_delivery",
            label_en="Home Delivery",
            value_type=AttributeValueType.BOOLEAN,
            is_filterable=True,
            is_active=True,
        )
        tag = Tag(
            slug=f"family-dining-{suffix}",
            name_en="Family Dining",
            name_te="కుటుంబ భోజనం",
            transliterations=["family restaurant"],
            normalized_key=f"family dining {suffix}",
            category_id=cat1.id,
            status=TagStatus.APPROVED,
            is_active=True,
        )
        session.add_all([attr, tag])
        await session.flush()
        return town.id, area.id, cat1.id, cat2.id, tag.id


async def _login_user(
    client: AsyncClient, *, roles: list[UserRoleType] | None = None
) -> tuple[User, str]:
    phone = f"+9177{uuid4().int % 100000000:08d}"
    password = "StrongPassword!1"
    async with db_manager.session_scope() as session:
        user = User(
            phone_e164=phone,
            password_hash=hash_password(password),
            phone_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        for role in roles or [UserRoleType.CUSTOMER]:
            session.add(UserRole(user_id=user.id, role=role, town_id=None))
    resp = await client.post("/api/v1/auth/login", json={"identifier": phone, "password": password})
    assert resp.status_code == 200
    csrf = resp.cookies.get("tp_csrf") or ""
    return user, csrf


@pytest.mark.asyncio
async def test_four_step_onboarding_wizard_flow(wizard_client: AsyncClient) -> None:
    town_id, area_id, cat1_id, cat2_id, approved_tag_id = await _seed_wizard_ref()
    _owner, csrf = await _login_user(wizard_client)
    headers = {"X-CSRF-Token": csrf}

    # Step 1: Create draft
    r1 = await wizard_client.post(
        "/api/v1/businesses/draft",
        headers=headers,
        json={
            "town_id": str(town_id),
            "name_en": "Spice Garden Test",
            "name_te": "స్పైస్ గార్డెన్",
            "short_description_en": "Fictional test restaurant serving family meals.",
            "primary_category_id": str(cat1_id),
            "secondary_category_ids": [str(cat2_id)],
            "primary_phone": "+919876543210",
            "email": "contact@spicegarden.example",
        },
    )
    assert r1.status_code == 201, r1.text
    biz_id = r1.json()["data"]["business"]["id"]
    assert r1.json()["data"]["business"]["primary_category_id"] == str(cat1_id)
    assert r1.json()["data"]["business"]["secondary_category_ids"] == [str(cat2_id)]
    assert r1.json()["data"]["business"]["onboarding_step"] == 2

    # Step 2: Reject out-of-town coordinates
    r2_bad = await wizard_client.patch(
        f"/api/v1/businesses/{biz_id}/location",
        headers=headers,
        json={
            "area_id": str(area_id),
            "address_line_en": "Far Away Street",
            "has_physical_premises": True,
            "location": {"lat": 28.6139, "lng": 77.2090},  # Delhi, far from town
        },
    )
    assert r2_bad.status_code == 422
    assert r2_bad.json()["error"]["code"] == "LOCATION_OUT_OF_TOWN_BOUNDARY"

    # Step 2: Valid in-town location + service coverage area
    r2_ok = await wizard_client.patch(
        f"/api/v1/businesses/{biz_id}/location",
        headers=headers,
        json={
            "area_id": str(area_id),
            "address_line_en": "12 Station Road",
            "landmark_en": "Near Bus Stand",
            "has_physical_premises": True,
            "location": {"lat": 17.721, "lng": 79.151},
            "service_areas": [{"area_id": str(area_id), "radius_km": 5.0}],
        },
    )
    assert r2_ok.status_code == 200, r2_ok.text
    assert len(r2_ok.json()["data"]["service_areas"]) == 1

    # Step 3: Discoverability (approved tag + new pending tag + service + specialty)
    r3 = await wizard_client.patch(
        f"/api/v1/businesses/{biz_id}/discoverability",
        headers=headers,
        json={
            "tag_ids": [str(approved_tag_id)],
            "suggested_tags": [
                {
                    "name_en": f"Dum Biryani {uuid4().hex[:4]}",
                    "name_te": "దమ్ బిర్యానీ",
                    "transliterations": ["chicken biryani"],
                }
            ],
            "services": [{"name_en": "Home Delivery", "price_paise": 0}],
            "specialties": [{"name_en": "Hyderabadi Biryani", "price_paise": 25000}],
        },
    )
    assert r3.status_code == 200, r3.text
    d3 = r3.json()["data"]
    assert len(d3["tags"]) == 2
    assert any(t["status"] == "pending" for t in d3["tags"])
    assert len(d3["services"]) == 1
    assert len(d3["specialties"]) == 1

    # Step 4: Presence with invalid attribute key -> 422
    r4_bad = await wizard_client.patch(
        f"/api/v1/businesses/{biz_id}/presence",
        headers=headers,
        json={"attributes": {"unknown_attr": True}},
    )
    assert r4_bad.status_code == 422

    # Step 4: Valid presence + dynamic attribute
    r4_ok = await wizard_client.patch(
        f"/api/v1/businesses/{biz_id}/presence",
        headers=headers,
        json={
            "whatsapp_phone": "+919876543210",
            "website_url": "https://spicegarden.example",
            "price_range": "moderate",
            "payment_methods": ["upi", "cash"],
            "attributes": {"home_delivery": True},
        },
    )
    assert r4_ok.status_code == 200, r4_ok.text
    assert r4_ok.json()["data"]["business"]["attributes"] == {"home_delivery": True}
    assert r4_ok.json()["data"]["business"]["price_range"] == "moderate"

    # Media upload with dimension check
    oversized_png = _make_png(3000, 3000)
    r_media_bad = await wizard_client.post(
        f"/api/v1/businesses/{biz_id}/media",
        headers=headers,
        files={"file": ("big.png", oversized_png, "image/png")},
    )
    assert r_media_bad.status_code == 400
    assert r_media_bad.json()["error"]["code"] == "IMAGE_DIMENSIONS_TOO_LARGE"

    ok_png = _make_png(600, 400)
    r_media_ok = await wizard_client.post(
        f"/api/v1/businesses/{biz_id}/media",
        headers=headers,
        files={"file": ("logo.png", ok_png, "image/png")},
        data={"media_type": "logo"},
    )
    assert r_media_ok.status_code == 201
    assert r_media_ok.json()["data"]["width_px"] == 600
    assert r_media_ok.json()["data"]["height_px"] == 400

    # Resume onboarding state
    r_resume = await wizard_client.get(f"/api/v1/businesses/{biz_id}/onboarding")
    assert r_resume.status_code == 200
    assert len(r_resume.json()["data"]["media"]) == 1
    assert len(r_resume.json()["data"]["category_attributes"]) >= 1

    # Submit for review
    r_sub = await wizard_client.post(f"/api/v1/businesses/{biz_id}/submit", headers=headers)
    assert r_sub.status_code == 200
    assert r_sub.json()["data"]["status"] == "pending_review"
