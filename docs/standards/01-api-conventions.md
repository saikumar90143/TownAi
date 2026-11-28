# API Conventions & Design Standards

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Backend Framework:** FastAPI (OpenAPI 3.1 auto-generated at `/api/v1/openapi.json`)  
**Style:** RESTful JSON over HTTPS

---

## 1. Base URL, Versioning & Multi-Town Scoping

- **Base Path:** `/api/v1/...` (URI-based major versioning; breaking changes require `/api/v2/`).
- **Platform / Global Resources:**
  - `GET /api/v1/health/live` & `GET /api/v1/health/ready`
  - `GET /api/v1/towns` (list active towns)
  - `POST /api/v1/auth/otp/request`, `POST /api/v1/auth/otp/verify`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`
  - `GET /api/v1/me` (current user profile & roles)
- **Town-Scoped Resources (Mandatory `town_slug` path segment):**
  - `GET /api/v1/towns/{town_slug}` (town metadata & config)
  - `GET /api/v1/towns/{town_slug}/localities`
  - `GET /api/v1/towns/{town_slug}/categories` (category tree with active town counts)
  - `GET /api/v1/towns/{town_slug}/search` (bilingual + geospatial search)
  - `GET /api/v1/towns/{town_slug}/search/autocomplete`
  - `GET /api/v1/towns/{town_slug}/businesses/{business_slug}`
  - `POST /api/v1/towns/{town_slug}/businesses` (merchant/admin submit)
  - `PATCH /api/v1/towns/{town_slug}/businesses/{business_id}` (owner/admin edit)
  - `POST /api/v1/towns/{town_slug}/businesses/{business_id}/claims`
  - `POST /api/v1/towns/{town_slug}/businesses/{business_id}/reports`
  - `POST /api/v1/towns/{town_slug}/engagement/events`
- **Admin / Moderation Endpoints (Town-Scoped & Global):**
  - `GET /api/v1/towns/{town_slug}/moderation/queue`
  - `POST /api/v1/towns/{town_slug}/moderation/items/{item_id}/decision`
  - `POST /api/v1/admin/towns` (Super Admin only)

---

## 2. Localization (i18n) Contract

- **Locale Negotiation Priority:**
  1. Explicit query parameter: `?locale=te` or `?locale=en` (preferred for cacheable CDN/ISR URLs).
  2. `Accept-Language` HTTP header (`te`, `en`).
  3. Town's `default_locale` (fallback `en`).
- **Response Behavior:**
  - Public discovery endpoints return resolved localized strings (e.g., `"name": "..."`) plus `"resolved_locale": "te"` and `"fallback_used": false`.
  - Merchant and Admin write/edit endpoints accept and return explicit translation maps:
    ```json
    {
      "translations": {
        "en": { "name": "Example Clinic", "address_line": "Station Road" },
        "te": { "name": "ఉదాహరణ క్లినిక్", "address_line": "స్టేషన్ రోడ్" }
      }
    }
    ```

---

## 3. Naming, Formatting & Data Types

- **JSON Field Naming:** `snake_case` everywhere (consistent with Python/Pydantic/PostgreSQL).
- **Identifiers:** UUID strings (`"01935f..."`).
- **Timestamps:** ISO-8601 UTC with `Z` suffix (`"2026-11-24T16:40:00Z"`).
- **Phone Numbers:** E.164 format (`"+919876543210"`).
- **Coordinates:** `{ "lat": 17.7265, "lng": 79.1520 }` (WGS84 / EPSG:4326) in JSON; distance in integer `distance_meters`.
- **Currency:** Integer minor units (`amount_paise: 49900`, `currency: "INR"`).

---

## 4. Standard Response Envelopes

### 4.1 Single Resource Response (`200 OK` / `201 Created`)
```json
{
  "data": {
    "id": "01935f12-...",
    "slug": "example-business",
    "name": "Example Business",
    "resolved_locale": "en",
    "is_verified": true
  },
  "meta": {
    "request_id": "req_9f8a7b6c"
  }
}
```

### 4.2 Paginated Collection Response (`200 OK`)
Support **offset pagination** (`page`, `page_size`, default `20`, max `50`) for standard search/directory browsing and **cursor pagination** (`cursor`, `limit`) for high-volume admin queues and audit logs.

```json
{
  "data": [ ... ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 142,
    "total_pages": 8,
    "has_next": true
  },
  "meta": {
    "request_id": "req_9f8a7b6c",
    "town_slug": "jangaon",
    "locale": "en"
  }
}
```

### 4.3 Standard Error Envelope (RFC 9457 / Problem Details Inspired)
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "One or more fields failed validation.",
    "details": [
      { "field": "primary_phone", "issue": "Must be a valid Indian E.164 phone number." }
    ],
    "request_id": "req_9f8a7b6c"
  }
}
```

| HTTP Status | Standard `error.code` | When Used |
| :--- | :--- | :--- |
| `400` | `BAD_REQUEST` | Malformed syntax or invalid query combination |
| `401` | `UNAUTHORIZED` | Missing, expired, or invalid JWT / session |
| `403` | `FORBIDDEN` | Authenticated but lacks role or town scope |
| `404` | `NOT_FOUND` | Town, business, or resource does not exist |
| `409` | `CONFLICT` | Duplicate slug, duplicate active claim, or state conflict |
| `422` | `VALIDATION_ERROR` | Pydantic schema/domain validation failure |
| `429` | `RATE_LIMITED` | Rate limit exceeded (includes `Retry-After` header) |
| `500` | `INTERNAL_ERROR` | Unhandled server error (never leaks stack traces) |

---

## 5. Filtering, Sorting & Idempotency

- **Search & Listing Query Parameters:**
  - `q` (search text), `category` (slug), `locality` (slug), `open_now` (`true|false`), `verified_only` (`true|false`), `lat` & `lng` & `radius_m` (max `25000`), `sort` (`relevance | distance | updated_at`).
- **Idempotency:** Write endpoints that trigger side effects (OTP request, business submission, claim creation, payment checkout in Post-MVP) accept an optional `Idempotency-Key` header (UUID, cached in Redis for 24h) to safely handle mobile network retries.
- **Standard Headers:**
  - `X-Request-ID`: Echoed on every response for end-to-end log tracing.
  - `Cache-Control`: Set explicitly on public GET endpoints (`public, s-maxage=60, stale-while-revalidate=300`) and `no-store` on auth/admin/merchant endpoints.
  - `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`: Returned on rate-limited routes.

---

## 6. OpenAPI & Type Safety Contract

- FastAPI generates the authoritative OpenAPI 3.1 schema.
- CI verifies that the frontend TypeScript API types (`openapi-typescript`) are in sync with the backend OpenAPI schema, preventing silent frontend-backend contract drift.


---

## Addendum — Onboarding, Maps, Discoverability & Sponsored Search Endpoints (`/api/v1`)

### 4-Step Business Onboarding & Media
- `POST /businesses/draft` — Create Step 1 draft (`onboarding_step=2`).
- `GET /businesses/{id}/onboarding` — Resume full 4-step draft state, media, tags, services, specialties, and dynamic `category_attributes`.
- `PATCH /businesses/{id}/identity` — Update Step 1 (names, description, `primary_category_id`, `secondary_category_ids`, public phone, email).
- `PATCH /businesses/{id}/location` — Update Step 2 with PostGIS town-boundary validation and `service_areas`.
- `PATCH /businesses/{id}/discoverability` — Update Step 3 (services, specialties, approved/suggested tags with max-10 & stuffing/competitor guards).
- `PATCH /businesses/{id}/presence` — Update Step 4 (WhatsApp, website, social links, `price_range`, `payment_methods`, validated `attributes`).
- `POST /businesses/{id}/media/presign`, `POST /businesses/{id}/media`, `PATCH /businesses/{id}/media/{media_id}`.

### Map Provider Proxy & Reference
- `GET /maps/search`, `GET /maps/reverse-geocode`, `GET /maps/towns/{town_id}/validate-point` (server-side proxy for `Google`, `Mappls`, or `Nominatim` fallback; API keys never sent to frontend).
- `GET /categories/{category_id}/tags`, `GET /categories/{category_id}/attributes`.

### Customer Search & Sponsored Separation
- `GET /towns/{town_slug}/search` & `POST /towns/{town_slug}/search/ai` return `{ sponsored_results, organic_results, pagination, search_metadata }` (with `sponsored`/`items` aliases preserved).
- `GET /towns/{town_slug}/search/suggestions`, `GET /towns/{town_slug}/businesses/{business_slug}`.

### Admin Sponsored Search, Tags & Attributes
- `GET /admin/sponsored/positions`, `GET /admin/sponsored/eligible-businesses`, `POST /admin/sponsored/placements`, `PATCH /admin/sponsored/placements/{placement_id}`, `GET /admin/sponsored/campaigns/{campaign_id}/history`.
- `POST/PATCH/DELETE /admin/categories/{category_id}/attributes`.
- `GET/POST/PATCH /admin/tags`.
