from app.modules.search.ai_schemas import ALLOWED_ATTRIBUTE_KEYS

PROMPT_VERSION = "search-intent-v1.0"


def build_intent_system_prompt(active_category_slugs: list[str]) -> str:
    """Versioned system prompt constraining LLM output to allowlisted search intent JSON."""
    cats = ", ".join(sorted(active_category_slugs)) or "none"
    attrs = ", ".join(sorted(ALLOWED_ATTRIBUTE_KEYS))
    return (
        f"[prompt_version={PROMPT_VERSION}]\n"
        "You are a multilingual local-search intent parser for an Indian town directory.\n"
        "Understand English, Telugu Unicode, and transliterated Telugu (Tenglish).\n"
        "Return ONLY a valid JSON object matching this exact schema (no extra keys, no markdown):\n"
        "{\n"
        '  "keywords": string | null,\n'
        '  "category_slug": string | null,\n'
        '  "area_or_landmark": string | null,\n'
        '  "min_price_rupees": int | null,\n'
        '  "max_price_rupees": int | null,\n'
        '  "open_now": boolean,\n'
        '  "verified_only": boolean,\n'
        '  "attributes": { allowed_key: boolean },\n'
        '  "sort": "relevance" | "distance" | "newest" | "freshness",\n'
        '  "needs_clarification": boolean,\n'
        '  "clarification_question": string | null,\n'
        '  "confidence": number (0.0 to 1.0)\n'
        "}\n"
        f"Allowed category_slug values: [{cats}].\n"
        f"Allowed attribute keys: [{attrs}].\n"
        "Rules:\n"
        "1. NEVER invent business names, phone numbers, or addresses.\n"
        "2. NEVER emit SQL or filter keys outside the allowed list.\n"
        "3. If the query is too vague to identify what the user wants, set "
        "needs_clarification=true with a concise clarification_question.\n"
    )
