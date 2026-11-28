import asyncio
import json
import re
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.modules.search.ai_schemas import DetectedLanguage
from app.modules.search.prompts import PROMPT_VERSION, build_intent_system_prompt


@dataclass
class AIProviderResult:
    raw_json: str
    provider_name: str
    model_name: str
    prompt_version: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float


class IntentAIProvider(Protocol):
    async def extract_intent(
        self,
        *,
        query: str,
        detected_language: DetectedLanguage,
        active_category_slugs: list[str],
    ) -> AIProviderResult: ...


_PRICE_UNDER_RE = re.compile(
    r"(?:under|below|less\s+than|within|max|<=?)\s*(?:rs\.?|₹|inr)?\s*(\d{2,6})\s*(?:rupees|rs|inr)?",
    re.IGNORECASE,
)
_LANDMARK_RE = re.compile(
    r"(?:near|beside|opposite|at|around)\s+(?:the\s+)?"
    r"([a-z0-9][a-z0-9\s]{1,38}?)(?=\s+(?:open|under|with|in)\b|[.?!,]|$)",
    re.IGNORECASE,
)
_KEYWORD_SYNONYMS: dict[str, tuple[str, str | None]] = {
    "biryani": ("biryani", "restaurants"),
    "restaurant": ("restaurant", "restaurants"),
    "mess": ("mess", "restaurants"),
    "meals": ("meals", "restaurants"),
    "tiffin": ("tiffin", "restaurants"),
    "dosa": ("dosa", "restaurants"),
    "electrician": ("electrician", "home-services"),
    "plumber": ("plumber", "home-services"),
    "salon": ("salon", "salons-beauty"),
    "clinic": ("clinic", "healthcare"),
    "hospital": ("hospital", "healthcare"),
    "pharmacy": ("pharmacy", "healthcare"),
    "mandula": ("pharmacy", "healthcare"),
    "davakhana": ("clinic", "healthcare"),
    "బట్టల": ("clothing", "clothing-retail"),
    "షాపులు": ("shop", "clothing-retail"),
    "బిర్యానీ": ("biryani", "restaurants"),
    "ఆసుపత్రి": ("hospital", "healthcare"),
}


class HeuristicIntentProvider:
    """Zero-cost deterministic multilingual intent extractor used locally and as safe fallback."""

    async def extract_intent(
        self,
        *,
        query: str,
        detected_language: DetectedLanguage,
        active_category_slugs: list[str],
    ) -> AIProviderResult:
        t0 = time.perf_counter()
        lower = query.lower()

        max_price: int | None = None
        price_match = _PRICE_UNDER_RE.search(lower)
        if price_match:
            max_price = int(price_match.group(1))

        area_or_landmark: str | None = None
        lm_match = _LANDMARK_RE.search(query)
        if lm_match:
            area_or_landmark = lm_match.group(1).strip()

        open_now = any(phrase in lower for phrase in ("open now", "24x7", "24 hours", "తెరిచి"))
        verified_only = any(phrase in lower for phrase in ("verified", "trusted", "ధృవీకరించిన"))

        attributes: dict[str, bool] = {}
        if "parking" in lower:
            attributes["parking"] = True
        if "family" in lower:
            attributes["family_friendly"] = True
        if "ladies" in lower or "women" in lower:
            attributes["ladies_only"] = True
        if "24x7" in lower or "emergency" in lower:
            attributes["emergency_24x7"] = True

        matched_keywords: list[str] = []
        matched_cat_hint: str | None = None
        for token, (canonical_kw, cat_hint) in _KEYWORD_SYNONYMS.items():
            if token in lower or token in query:
                if canonical_kw not in matched_keywords:
                    matched_keywords.append(canonical_kw)
                if matched_cat_hint is None and cat_hint:
                    matched_cat_hint = cat_hint

        category_slug: str | None = None
        if matched_cat_hint:
            for slug in active_category_slugs:
                if matched_cat_hint in slug:
                    category_slug = slug
                    break

        keywords = " ".join(matched_keywords) if matched_keywords else None
        needs_clarification = False
        clarification_question: str | None = None

        vague_only = keywords is None and category_slug is None and area_or_landmark is None
        if vague_only:
            needs_clarification = True
            clarification_question = (
                "మీరు ఏ రకమైన వ్యాపారం లేదా సేవ కోసం వెతుకుతున్నారు? (ఉదా: రెస్టారెంట్, క్లినిక్)"
                if detected_language == "te"
                else (
                    "What type of business or service are you looking for? "
                    "(e.g., restaurant, clinic, electrician)"
                )
            )

        payload: dict[str, Any] = {
            "keywords": keywords,
            "category_slug": category_slug,
            "area_or_landmark": area_or_landmark,
            "min_price_rupees": None,
            "max_price_rupees": max_price,
            "open_now": open_now,
            "verified_only": verified_only,
            "attributes": attributes,
            "sort": "relevance",
            "needs_clarification": needs_clarification,
            "clarification_question": clarification_question,
            "confidence": 0.45 if needs_clarification else 0.85,
        }
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return AIProviderResult(
            raw_json=json.dumps(payload),
            provider_name="heuristic",
            model_name="deterministic-v1",
            prompt_version=PROMPT_VERSION,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=latency_ms,
        )


class OpenAICompatibleIntentProvider:
    """Timeout + retry HTTP adapter for OpenAI/Gemini-compatible JSON chat endpoints."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def extract_intent(
        self,
        *,
        query: str,
        detected_language: DetectedLanguage,
        active_category_slugs: list[str],
    ) -> AIProviderResult:
        if not self.settings.ai_base_url or not self.settings.ai_api_key:
            raise RuntimeError("AI_BASE_URL and AI_API_KEY must be configured.")

        system_prompt = build_intent_system_prompt(active_category_slugs)
        url = f"{self.settings.ai_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.ai_api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.settings.ai_model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"[lang={detected_language}] {query}"},
            ],
        }

        last_exc: Exception | None = None
        for attempt in range(self.settings.ai_max_retries + 1):
            t0 = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=self.settings.ai_timeout_seconds) as client:
                    resp = await client.post(url, headers=headers, json=body)
                    resp.raise_for_status()
                    data = resp.json()
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                return AIProviderResult(
                    raw_json=str(content),
                    provider_name="openai_compat",
                    model_name=self.settings.ai_model,
                    prompt_version=PROMPT_VERSION,
                    prompt_tokens=int(usage.get("prompt_tokens", 0)),
                    completion_tokens=int(usage.get("completion_tokens", 0)),
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                )
            except (httpx.TimeoutException, httpx.HTTPError, KeyError, IndexError) as exc:
                last_exc = exc
                if attempt < self.settings.ai_max_retries:
                    await asyncio.sleep(0.15 * (2**attempt))

        raise RuntimeError("AI intent provider unavailable") from last_exc


class GeminiIntentProvider:
    """Gemini REST adapter for natural-language search intent extraction."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def extract_intent(
        self,
        *,
        query: str,
        detected_language: DetectedLanguage,
        active_category_slugs: list[str],
    ) -> AIProviderResult:
        if not self.settings.ai_api_key:
            raise RuntimeError("AI_API_KEY must be configured for Gemini provider.")

        system_prompt = build_intent_system_prompt(active_category_slugs)
        primary = self.settings.ai_model or "gemini-3.5-flash-lite"
        candidates = list(
            dict.fromkeys([primary, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"])
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": f"[lang={detected_language}] {query}"}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
        }
        timeout = max(self.settings.ai_timeout_seconds, 12.0)
        last_exc: Exception | None = None

        async with httpx.AsyncClient(timeout=timeout) as client:
            for model in candidates:
                t0 = time.perf_counter()
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent"
                )
                try:
                    resp = await client.post(
                        url, params={"key": self.settings.ai_api_key}, json=payload
                    )
                    if resp.status_code in (404, 429, 503):
                        last_exc = httpx.HTTPStatusError(
                            f"Gemini {model} returned {resp.status_code}",
                            request=resp.request,
                            response=resp,
                        )
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    content = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [{}])[0]
                        .get("text", "{}")
                    )
                    usage = data.get("usageMetadata", {})
                    return AIProviderResult(
                        raw_json=str(content),
                        provider_name="gemini",
                        model_name=model,
                        prompt_version=PROMPT_VERSION,
                        prompt_tokens=int(usage.get("promptTokenCount", 0)),
                        completion_tokens=int(usage.get("candidatesTokenCount", 0)),
                        latency_ms=(time.perf_counter() - t0) * 1000.0,
                    )
                except (httpx.TimeoutException, httpx.HTTPError, KeyError, IndexError) as exc:
                    last_exc = exc
                    continue

        raise RuntimeError("Gemini intent provider unavailable") from last_exc


async def rag_rerank_and_summarize(
    *,
    settings: Settings,
    query: str,
    town_slug: str,
    candidates: list[dict[str, Any]],
) -> tuple[list[str], str | None]:
    """True RAG step: rank ONLY retrieved PostgreSQL businesses and write a grounded summary.

    Never invents businesses or prices; falls back cleanly on timeout/error.
    """
    if not candidates or not settings.ai_api_key:
        return [], None

    rag_prompt = (
        f"You are TownPulse's semantic local search assistant for {town_slug}.\n"
        f"User query: {query!r}\n\n"
        "Here are the ONLY real businesses retrieved from the live database (with their actual "
        "menu/service items and INR prices):\n"
        f"{json.dumps(candidates, ensure_ascii=False)}\n\n"
        "Rules:\n"
        "1. Perform semantic matching across business names, descriptions, and EVERY menu/service "
        "item (e.g. 'veg biryani' matches 'Special Veg Biryani', 'Paneer Biryani', 'Kaju Biryani', "
        "'Mushroom Biryani', not a place that only has 'chicken biryani' and 'veg thaali').\n"
        "2. Return ONLY the business IDs that genuinely match the user's request in 'ordered_ids', "
        "ranked best-first. For 'low cost' / 'cheap' / 'budget' queries, rank lowest matching item "
        "prices first.\n"
        "3. Write a concise, helpful 1-2 sentence 'summary' citing ONLY exact business names and "
        "exact ₹ prices from the JSON above. Never invent businesses, dishes, or prices.\n"
        "4. Return ONLY valid JSON: "
        '{"ordered_ids": ["uuid1", ...], "summary": "concise grounded answer"}'
    )

    if settings.ai_provider == "gemini":
        primary = settings.ai_model or "gemini-3.5-flash-lite"
        models = list(dict.fromkeys([primary, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]))
        payload = {
            "contents": [{"parts": [{"text": rag_prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        async with httpx.AsyncClient(timeout=max(settings.ai_timeout_seconds, 15.0)) as client:
            for model in models:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent"
                )
                try:
                    resp = await client.post(url, params={"key": settings.ai_api_key}, json=payload)
                    if resp.status_code in (404, 429, 503):
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    text_out = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [{}])[0]
                        .get("text", "{}")
                    )
                    parsed = json.loads(text_out)
                    ids = [str(i) for i in parsed.get("ordered_ids", []) if isinstance(i, str)]
                    summary = parsed.get("summary")
                    return ids, str(summary).strip()[:400] if summary else None
                except Exception:
                    continue
    return [], None


def build_intent_provider(settings: Settings) -> IntentAIProvider:
    if settings.ai_provider == "gemini" and settings.ai_api_key:
        return GeminiIntentProvider(settings)
    if settings.ai_provider == "openai_compat" and settings.ai_api_key and settings.ai_base_url:
        return OpenAICompatibleIntentProvider(settings)
    return HeuristicIntentProvider()
