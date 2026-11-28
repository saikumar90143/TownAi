import json
import re
import time

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.modules.catalog.models import Category
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessServiceProduct,
    BusinessStatus,
)
from app.modules.search.ai_provider import IntentAIProvider, rag_rerank_and_summarize
from app.modules.search.ai_schemas import (
    AISearchRequest,
    AISearchResponseData,
    ExtractedSearchIntent,
)
from app.modules.search.language import detect_language
from app.modules.search.prompts import PROMPT_VERSION
from app.modules.search.schemas import SearchQueryParams
from app.modules.search.service import DiscoveryService
from app.modules.towns.models import Town

logger = get_logger(__name__)


class AISearchService:
    """Orchestrates multilingual AI intent extraction -> strict validation -> SQL discovery."""

    def __init__(self, session: AsyncSession, provider: IntentAIProvider) -> None:
        self.session = session
        self.provider = provider
        self.discovery = DiscoveryService(session)

    async def search(self, town_slug: str, req: AISearchRequest) -> AISearchResponseData:
        t0 = time.perf_counter()
        detected_lang = detect_language(req.query)

        active_categories = list(
            (
                await self.session.execute(
                    select(Category.slug)
                    .join(BusinessCategory, BusinessCategory.category_id == Category.id)
                    .join(Business, Business.id == BusinessCategory.business_id)
                    .join(Town, Town.id == Business.town_id)
                    .where(
                        Town.slug == town_slug,
                        Business.status == BusinessStatus.PUBLISHED,
                        Business.deleted_at.is_(None),
                        Category.is_active.is_(True),
                    )
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
        if not active_categories:
            active_categories = list(
                (
                    await self.session.execute(
                        select(Category.slug).where(Category.is_active.is_(True))
                    )
                )
                .scalars()
                .all()
            )
        active_cat_set = set(active_categories)

        fallback_used = False
        provider_name = "unknown"
        model_name = "unknown"
        prompt_version = PROMPT_VERSION
        prompt_tokens = 0
        completion_tokens = 0
        ai_latency_ms = 0.0

        try:
            provider_res = await self.provider.extract_intent(
                query=req.query,
                detected_language=detected_lang,
                active_category_slugs=active_categories,
            )
            provider_name = provider_res.provider_name
            model_name = provider_res.model_name
            prompt_version = provider_res.prompt_version
            prompt_tokens = provider_res.prompt_tokens
            completion_tokens = provider_res.completion_tokens
            ai_latency_ms = provider_res.latency_ms

            parsed = json.loads(provider_res.raw_json)
            if not isinstance(parsed, dict):
                raise ValueError("AI output must be a JSON object.")
            intent = ExtractedSearchIntent.model_validate(parsed)
        except (Exception, ValidationError) as exc:
            fallback_used = True
            logger.warning(
                "ai_search_fallback_triggered",
                provider=provider_name,
                error_type=exc.__class__.__name__,
                detected_language=detected_lang,
            )
            intent = ExtractedSearchIntent(
                keywords=req.query.strip()[:100],
                confidence=0.3,
            )

        # Never trust hallucinated category slugs — validate strictly against active DB categories
        validated_category = (
            intent.category_slug if intent.category_slug in active_cat_set else None
        )
        if intent.category_slug and validated_category is None:
            intent = intent.model_copy(update={"category_slug": None})

        # Determine safe sort mode (distance requires coordinates)
        effective_sort = intent.sort
        if effective_sort == "distance" and (req.lat is None or req.lng is None):
            effective_sort = "relevance"

        search_params = SearchQueryParams(
            q=intent.keywords,
            category=validated_category,
            landmark=intent.area_or_landmark,
            lat=req.lat,
            lng=req.lng,
            radius_m=req.radius_m if req.lat is not None and req.lng is not None else None,
            min_price_paise=(
                intent.min_price_rupees * 100 if intent.min_price_rupees is not None else None
            ),
            max_price_paise=(
                intent.max_price_rupees * 100 if intent.max_price_rupees is not None else None
            ),
            verified_only=intent.verified_only,
            open_now=intent.open_now,
            attributes=intent.attributes,
            sort=effective_sort,
            page=req.page,
            page_size=req.page_size,
        )

        # All actual business facts come strictly from PostgreSQL via DiscoveryService
        results = await self.discovery.search(town_slug, search_params)

        # Smart RAG retrieval relaxation if strict natural-language keywords matched 0 rows
        if not results.organic_results and (search_params.q or search_params.category):
            if search_params.q and search_params.category:
                relaxed = search_params.model_copy(update={"category": None})
                results = await self.discovery.search(town_slug, relaxed)
            if not results.organic_results and search_params.category:
                relaxed = search_params.model_copy(update={"q": None})
                results = await self.discovery.search(town_slug, relaxed)
            if not results.organic_results:
                stop_words = {
                    "low",
                    "cost",
                    "cheap",
                    "budget",
                    "affordable",
                    "best",
                    "top",
                    "good",
                    "near",
                    "me",
                    "in",
                    "for",
                    "under",
                    "below",
                    "with",
                    "find",
                    "show",
                    "open",
                    "now",
                    "the",
                    "a",
                    "an",
                    "is",
                    "are",
                    "where",
                    "can",
                    "get",
                    "price",
                }
                tokens = [
                    tok
                    for tok in re.findall(r"[a-zA-Z0-9\u0C00-\u0C7F]{3,}", req.query.lower())
                    if tok not in stop_words
                ]
                for tok in tokens[:3]:
                    relaxed = search_params.model_copy(update={"q": tok, "category": None})
                    results = await self.discovery.search(town_slug, relaxed)
                    if results.organic_results:
                        break
            # Semantic town-wide fallback: if keyword FTS still found 0 (e.g. synonyms like
            # "vegetarian rice", "homely lunch", "affordable meal"), retrieve published businesses
            # in the town so the semantic RAG LLM can match against their full menus & descriptions.
            if not results.organic_results:
                broad = search_params.model_copy(
                    update={"q": None, "category": None, "landmark": None, "page_size": 25}
                )
                results = await self.discovery.search(town_slug, broad)

        # True RAG step: semantic LLM reranking + concise summary grounded on retrieved DB rows
        ai_summary: str | None = None
        settings = get_settings()
        if results.organic_results and settings.ai_api_key:
            biz_ids = [b.id for b in results.organic_results[:20]]
            menu_rows = (
                await self.session.execute(
                    select(
                        BusinessServiceProduct.business_id,
                        BusinessServiceProduct.name_en,
                        BusinessServiceProduct.price_paise,
                    )
                    .where(
                        BusinessServiceProduct.business_id.in_(biz_ids),
                        BusinessServiceProduct.is_available.is_(True),
                    )
                    .order_by(BusinessServiceProduct.price_paise.asc().nullslast())
                )
            ).all()
            items_by_biz: dict[str, list[dict[str, object]]] = {}
            for b_id, item_name, price_paise in menu_rows:
                key = str(b_id)
                bucket = items_by_biz.setdefault(key, [])
                if len(bucket) < 35:
                    bucket.append(
                        {
                            "item": item_name,
                            "price_inr": round(price_paise / 100)
                            if price_paise is not None
                            else None,
                        }
                    )

            rag_candidates = [
                {
                    "id": str(b.id),
                    "name": b.name_en,
                    "description": b.short_description_en,
                    "price_range": b.price_range,
                    "is_verified": b.is_verified,
                    "menu_and_services": items_by_biz.get(str(b.id), []),
                }
                for b in results.organic_results[:20]
            ]
            ordered_ids, ai_summary = await rag_rerank_and_summarize(
                settings=settings,
                query=req.query,
                town_slug=town_slug,
                candidates=rag_candidates,
            )
            if ordered_ids:
                by_id = {str(b.id): b for b in results.organic_results}
                reordered = [by_id[bid] for bid in ordered_ids if bid in by_id]
                if reordered:
                    new_pagination = results.pagination.model_copy(
                        update={
                            "total_items": len(reordered) + len(results.sponsored_results),
                            "total_pages": 1,
                            "has_next": False,
                        }
                    )
                    results = results.model_copy(
                        update={
                            "organic_results": reordered,
                            "items": reordered,
                            "pagination": new_pagination,
                        }
                    )

        total_latency_ms = (time.perf_counter() - t0) * 1000.0

        # Privacy-conscious telemetry: logs latency & token usage WITHOUT raw user query text
        logger.info(
            "ai_search_completed",
            town_slug=town_slug,
            detected_language=detected_lang,
            provider=provider_name,
            model=model_name,
            prompt_version=prompt_version,
            fallback_used=fallback_used,
            needs_clarification=intent.needs_clarification,
            ai_latency_ms=round(ai_latency_ms, 2),
            total_latency_ms=round(total_latency_ms, 2),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            result_count=results.pagination.total_items,
        )

        return AISearchResponseData(
            detected_language=detected_lang,
            prompt_version=prompt_version,
            fallback_used=fallback_used,
            intent=intent,
            clarification_question=intent.clarification_question
            if intent.needs_clarification
            else None,
            ai_summary=ai_summary,
            results=results,
        )
