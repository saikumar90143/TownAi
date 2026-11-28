import json
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.database import db_manager
from app.main import create_app
from app.modules.catalog.models import Category
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessServiceProduct,
    BusinessStatus,
    CatalogItemType,
)
from app.modules.search.ai_provider import AIProviderResult
from app.modules.search.ai_schemas import DetectedLanguage, ExtractedSearchIntent
from app.modules.search.indexer import reindex_business
from app.modules.search.language import detect_language
from app.modules.search.prompts import PROMPT_VERSION
from app.modules.search.router import get_intent_provider
from app.modules.towns.models import Town
from app.shared.repository import wkt_point

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


# --- Unit tests (run with or without PostgreSQL) ---


def test_language_detection_en_te_and_tenglish() -> None:
    assert detect_language("Best biryani under 200 rupees") == "en"
    assert detect_language("జనగామలో మంచి బట్టల షాపులు") == "te"
    assert detect_language("Jangaon lo manchi biryani ekkada?") == "te-Latn"


def test_strict_intent_schema_rejects_disallowed_fields_and_attributes() -> None:
    # Extra field (e.g., injected SQL) rejected
    with pytest.raises(ValidationError):
        ExtractedSearchIntent.model_validate({"keywords": "biryani", "raw_sql": "OR 1=1"})

    # Disallowed attribute key rejected
    with pytest.raises(ValidationError):
        ExtractedSearchIntent.model_validate(
            {"keywords": "salon", "attributes": {"drop_table": True}}
        )


# --- PostGIS integration tests ---


class _BrokenProvider:
    async def extract_intent(
        self,
        *,
        query: str,
        detected_language: DetectedLanguage,
        active_category_slugs: list[str],
    ) -> AIProviderResult:
        raise RuntimeError("Upstream LLM timeout")


class _MalformedProvider:
    def __init__(self, raw_json: str) -> None:
        self._raw = raw_json

    async def extract_intent(
        self,
        *,
        query: str,
        detected_language: DetectedLanguage,
        active_category_slugs: list[str],
    ) -> AIProviderResult:
        return AIProviderResult(
            raw_json=self._raw,
            provider_name="mock_bad",
            model_name="bad-v1",
            prompt_version=PROMPT_VERSION,
            prompt_tokens=10,
            completion_tokens=5,
            latency_ms=12.0,
        )


@pytest.fixture
async def ai_app() -> AsyncIterator[tuple[object, AsyncClient]]:
    if not TEST_DATABASE_URL:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL/PostGIS AI search tests.")
    settings = Settings(app_env="test", database_url=TEST_DATABASE_URL, redis_url=None)
    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    db_manager.init(settings)
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield app, client
    finally:
        await db_manager.close()


async def _seed_ai_town() -> str:
    suffix = uuid4().hex[:8]
    town_slug = f"ai-town-{suffix}"
    now = datetime.now(UTC)

    async with db_manager.session_scope() as session:
        town = Town(
            slug=town_slug,
            name_en="AI Test Town",
            state_code="TS",
            center_point=wkt_point(79.1520, 17.7265),
        )
        session.add(town)
        await session.flush()

        cat_food = Category(slug=f"food-{suffix}", name_en="Food & Restaurants")
        cat_home = Category(slug=f"home-services-{suffix}", name_en="Home Services")
        cat_beauty = Category(slug=f"beauty-{suffix}", name_en="Beauty & Salons")
        cat_shop = Category(slug=f"shopping-{suffix}", name_en="Shopping & Clothing")
        session.add_all([cat_food, cat_home, cat_beauty, cat_shop])
        await session.flush()

        biryani_budget = Business(
            town_id=town.id,
            slug=f"budget-biryani-{suffix}",
            name_en="Sample Spice Biryani House",
            short_description_en="Authentic Hyderabadi biryani and family dining.",
            landmark_en="Near Main Market",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(79.1521, 17.7266),
            attributes={"family_friendly": True, "parking": True},
            is_verified=True,
            verified_at=now,
        )
        biryani_premium = Business(
            town_id=town.id,
            slug=f"premium-biryani-{suffix}",
            name_en="Sample Royal Biryani Lounge",
            short_description_en="Premium biryani platter.",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(79.1525, 17.7268),
            attributes={"family_friendly": True, "parking": False},
            is_verified=True,
        )
        electrician = Business(
            town_id=town.id,
            slug=f"bus-stand-electrician-{suffix}",
            name_en="Sample Rapid Electrician Works",
            short_description_en="Home wiring and inverter repair.",
            landmark_en="Near Bus Stand",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(79.1530, 17.7270),
            is_verified=True,
        )
        ladies_salon = Business(
            town_id=town.id,
            slug=f"ladies-salon-{suffix}",
            name_en="Sample Elegance Ladies Salon",
            short_description_en="Hair styling and bridal studio.",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(79.1532, 17.7272),
            attributes={"ladies_only": True},
            is_verified=True,
        )
        clothing_shop = Business(
            town_id=town.id,
            slug=f"clothing-shop-{suffix}",
            name_en="Sample Silk & Clothing Emporium",
            name_te="నమూనా బట్టల షాపు",
            short_description_en="Traditional sarees and clothing shop.",
            status=BusinessStatus.PUBLISHED,
            location=wkt_point(79.1535, 17.7275),
            is_verified=True,
        )
        session.add_all([biryani_budget, biryani_premium, electrician, ladies_salon, clothing_shop])
        await session.flush()

        session.add_all(
            [
                BusinessCategory(
                    business_id=biryani_budget.id, category_id=cat_food.id, is_primary=True
                ),
                BusinessCategory(
                    business_id=biryani_premium.id, category_id=cat_food.id, is_primary=True
                ),
                BusinessCategory(
                    business_id=electrician.id, category_id=cat_home.id, is_primary=True
                ),
                BusinessCategory(
                    business_id=ladies_salon.id, category_id=cat_beauty.id, is_primary=True
                ),
                BusinessCategory(
                    business_id=clothing_shop.id, category_id=cat_shop.id, is_primary=True
                ),
                BusinessServiceProduct(
                    business_id=biryani_budget.id,
                    item_type=CatalogItemType.PRODUCT,
                    name_en="Chicken Biryani",
                    price_paise=18000,  # ₹180
                ),
                BusinessServiceProduct(
                    business_id=biryani_premium.id,
                    item_type=CatalogItemType.PRODUCT,
                    name_en="Royal Biryani Platter",
                    price_paise=45000,  # ₹450
                ),
                *[
                    BusinessHour(business_id=ladies_salon.id, day_of_week=d, is_24_hours=True)
                    for d in range(7)
                ],
            ]
        )
        await session.flush()

        for b in (biryani_budget, biryani_premium, electrician, ladies_salon, clothing_shop):
            await reindex_business(session, b.id)

    return town_slug


async def test_multilingual_ai_search_queries(ai_app: tuple[object, AsyncClient]) -> None:
    _app, client = ai_app
    town_slug = await _seed_ai_town()

    # 1. Budget + keyword: "Best biryani under 200 rupees."
    r1 = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "Best biryani under 200 rupees."},
    )
    assert r1.status_code == 200
    d1 = r1.json()["data"]
    assert d1["detected_language"] == "en"
    assert d1["intent"]["max_price_rupees"] == 200
    assert len(d1["results"]["items"]) == 1
    assert "budget-biryani" in d1["results"]["items"][0]["slug"]

    # 2. Service + landmark: "Find an electrician near the bus stand."
    r2 = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "Find an electrician near the bus stand."},
    )
    assert r2.status_code == 200
    d2 = r2.json()["data"]
    assert d2["intent"]["area_or_landmark"].lower() == "bus stand"
    assert len(d2["results"]["items"]) == 1
    assert "electrician" in d2["results"]["items"][0]["slug"]

    # 3. Attribute + open_now: "Ladies salon open now."
    r3 = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "Ladies salon open now."},
    )
    assert r3.status_code == 200
    d3 = r3.json()["data"]
    assert d3["intent"]["open_now"] is True
    assert d3["intent"]["attributes"]["ladies_only"] is True
    assert len(d3["results"]["items"]) == 1

    # 4. Family restaurant with parking
    r4 = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "Good family restaurant with parking."},
    )
    assert r4.status_code == 200
    d4 = r4.json()["data"]
    assert d4["intent"]["attributes"] == {"parking": True, "family_friendly": True}
    assert len(d4["results"]["items"]) == 1
    assert "budget-biryani" in d4["results"]["items"][0]["slug"]

    # 5. Telugu Unicode query: "జనగామలో మంచి బట్టల షాపులు."
    r5 = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "జనగామలో మంచి బట్టల షాపులు."},
    )
    assert r5.status_code == 200
    d5 = r5.json()["data"]
    assert d5["detected_language"] == "te"
    assert len(d5["results"]["items"]) == 1
    assert "clothing-shop" in d5["results"]["items"][0]["slug"]

    # 6. Tenglish query: "Jangaon lo manchi biryani ekkada?"
    r6 = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "Jangaon lo manchi biryani ekkada?"},
    )
    assert r6.status_code == 200
    d6 = r6.json()["data"]
    assert d6["detected_language"] == "te-Latn"
    assert len(d6["results"]["items"]) == 2


async def test_ambiguous_malformed_and_unavailable_ai_scenarios(
    ai_app: tuple[object, AsyncClient],
) -> None:
    app, client = ai_app
    town_slug = await _seed_ai_town()

    # 1. Ambiguous query asks for clarification
    ambig = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "best places"},
    )
    assert ambig.status_code == 200
    assert ambig.json()["data"]["intent"]["needs_clarification"] is True
    assert ambig.json()["data"]["clarification_question"] is not None

    # 2. Malformed AI JSON (disallowed extra key) -> gracefully falls back to keyword search
    bad_json = json.dumps({"keywords": "biryani", "sql_override": "DROP TABLE businesses"})
    app.dependency_overrides[get_intent_provider] = lambda: _MalformedProvider(bad_json)  # type: ignore[attr-defined]
    malformed = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "biryani"},
    )
    assert malformed.status_code == 200
    assert malformed.json()["data"]["fallback_used"] is True
    assert len(malformed.json()["data"]["results"]["items"]) == 2

    # 3. Unavailable AI provider -> gracefully falls back to keyword search with real DB results
    app.dependency_overrides[get_intent_provider] = lambda: _BrokenProvider()  # type: ignore[attr-defined]
    outage = await client.post(
        f"/api/v1/towns/{town_slug}/search/ai",
        json={"query": "electrician"},
    )
    assert outage.status_code == 200
    assert outage.json()["data"]["fallback_used"] is True
    assert len(outage.json()["data"]["results"]["items"]) == 1
    assert "electrician" in outage.json()["data"]["results"]["items"][0]["slug"]
