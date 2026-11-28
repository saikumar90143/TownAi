# Phase 7: AI Search & Multilingual Query Understanding Design

**Document Status:** Implemented (Phase 7)  
**Module:** `backend/app/modules/search/` (`ai_schemas.py`, `language.py`, `prompts.py`, `ai_provider.py`, `ai_service.py`)  
**Endpoint:** `POST /api/v1/towns/{town_slug}/search/ai`

---

## 1. Architecture & Trust Boundaries

```mermaid
flowchart LR
    Q["User Query<br/>(EN / తెలుగు / Tenglish)"] --> LD["Language Detection<br/>(en | te | te-Latn)"]
    LD --> AI["IntentAIProvider<br/>(Timeout 3s + 1 Retry<br/>Prompt v1.0)"]
    AI -->|Valid JSON| VAL["Strict Pydantic Schema<br/>(extra='forbid' +<br/>Allowlisted Attributes)"]
    AI -->|Timeout / Outage / Malformed| FB["Graceful Keyword Fallback<br/>(fallback_used=true)"]
    VAL --> CAT["DB Category Allowlist Check<br/>(Drops hallucinated slugs)"]
    FB --> SVC["DiscoveryService.search()<br/>(SQL Hard Filters + PostGIS + FTS)"]
    CAT --> SVC
    SVC --> RES["Verified DB Listings +<br/>Optional Clarification"]
```

**Core Safety Guarantees:**
1. **Zero Arbitrary SQL:** The LLM outputs JSON matching `ExtractedSearchIntent` (`ConfigDict(extra="forbid")`); all SQL queries are constructed solely by parameterized SQLAlchemy expressions inside `DiscoveryService`.
2. **Allowlisted Filters Only:** Attribute keys are restricted to `ALLOWED_ATTRIBUTE_KEYS` (`parking`, `family_friendly`, `ladies_only`, `emergency_24x7`, `home_delivery`, `ac`). Category slugs are validated against active PostgreSQL `categories` rows.
3. **Zero Fabricated Business Facts:** All returned businesses, prices, hours, and coordinates come strictly from PostgreSQL `published` listings.
4. **Prompt Versioning:** Every prompt is tagged with `PROMPT_VERSION = "search-intent-v1.0"` and logged with every search call for A/B quality tracking.

---

## 2. Cost & Token Economics (Indicative)

| Metric | Heuristic Provider (Local / Fallback) | External Flash LLM (`gemini-2.0-flash` / OpenAI-compat) |
| :--- | :--- | :--- |
| **Input tokens / query** | 0 | ~220–280 tokens (versioned system prompt + active category slugs + short user query) |
| **Output tokens / query** | 0 | ~60–90 tokens (compact JSON intent object) |
| **Estimated cost / 10,000 searches** | ₹0 | ~\$0.35–\$0.70 (~₹30–₹60) |
| **Cost Control** | Default when `AI_API_KEY` is unset | Cache identical `(town_slug, normalized_query)` intents in Redis (TTL 10 min) + `temperature=0.0` + `max_length=300` query cap |

---

## 3. Latency Budget & Timeout / Retry Policy

- **Target End-to-End p95:** `< 600 ms` (with external Flash LLM) / `< 80 ms` (with heuristic provider or cached intent).
- **Per-Request Timeout:** `AI_TIMEOUT_SECONDS = 3.0` (configurable via env).
- **Retry Policy:** `AI_MAX_RETRIES = 1` with short exponential backoff (`150 ms`) on transient `httpx.TimeoutException` / `5xx` errors only.
- **Database Execution:** `< 50 ms` via PostGIS GiST (`idx_businesses_location`) + GIN (`ix_businesses_search_vector_gin`, `ix_businesses_attributes_gin`).

---

## 4. Fallback & Clarification Behavior

| Failure / Edge Scenario | System Behavior |
| :--- | :--- |
| **AI provider timeout / 5xx / unreachable** | Catches error, logs `ai_search_fallback_triggered` (error type only), sets `fallback_used=true`, runs standard PostgreSQL FTS + trigram keyword search with `req.query`, returns HTTP `200` with real DB results. |
| **Malformed JSON / extra fields / disallowed attribute key** | Rejected by `ExtractedSearchIntent.model_validate(...)`, falls back cleanly to standard keyword search (`fallback_used=true`). |
| **Hallucinated `category_slug`** | Stripped to `None` after checking active DB categories; remaining filters and keywords still execute safely. |
| **Ambiguous query (e.g., *"best places"*)** | Sets `needs_clarification=true` and returns a localized `clarification_question` alongside default town results. |

---

## 5. Privacy-Safe Telemetry

`ai_search_completed` logs structured metrics (`town_slug`, `detected_language`, `provider`, `model`, `prompt_version`, `fallback_used`, `needs_clarification`, `ai_latency_ms`, `total_latency_ms`, `prompt_tokens`, `completion_tokens`, `result_count`) **without storing raw user query text or user PII**.
