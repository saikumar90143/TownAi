# Low-Level Design (LLD)

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Related Documents:** [High-Level Design](./01-hld.md) | [Database ERD](./03-database-erd.md) | [Domain Modules](./04-domain-modules.md) | [API Conventions](../standards/01-api-conventions.md)

---

## 1. Repository & Monorepo Structure (Planned for Phase 1)

```text
/
├── docs/                           # Product, architecture, standards, ADRs, roadmap
├── backend/                        # Python FastAPI Modular Monolith
│   ├── alembic/                    # Database migrations
│   ├── app/
│   │   ├── main.py                 # FastAPI app factory, lifespan, router registration
│   │   ├── core/                   # Config, DB session, Redis, security, logging, exceptions
│   │   ├── shared/                 # Shared base models, pagination, locale helpers, audit types
│   │   ├── modules/                # Cohesive domain modules (strict boundaries)
│   │   │   ├── towns/
│   │   │   ├── identity/
│   │   │   ├── catalog/
│   │   │   ├── listings/
│   │   │   ├── search/
│   │   │   ├── engagement/
│   │   │   ├── monetization/
│   │   │   ├── moderation/
│   │   │   └── notifications/
│   │   └── workers/                # ARQ background worker entrypoint & scheduled jobs
│   ├── tests/                      # Unit, integration (PostGIS/Redis), contract tests
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/                       # Next.js App Router (TypeScript)
│   ├── src/
│   │   ├── app/
│   │   │   ├── [locale]/
│   │   │   │   ├── page.tsx                        # Town selector / root redirect
│   │   │   │   ├── [townSlug]/
│   │   │   │   │   ├── page.tsx                    # Town Home
│   │   │   │   │   ├── search/page.tsx             # Search & Map Discovery
│   │   │   │   │   ├── categories/[catSlug]/page.tsx
│   │   │   │   │   └── b/[businessSlug]/page.tsx   # Business Detail Page
│   │   │   │   ├── merchant/                       # Merchant Self-Service Portal
│   │   │   │   └── admin/                          # Town Moderator & Super Admin Console
│   │   ├── components/             # UI primitives, MapView, SearchBar, BusinessCard
│   │   ├── lib/                    # Typed API client, i18n utils, formatting
│   │   └── messages/               # en.json, te.json UI translations
│   ├── package.json
│   └── Dockerfile
├── infra/                          # Docker Compose, Nginx/Caddy configs, scripts
└── .github/workflows/              # CI/CD pipelines (lint, test, build, deploy)
```

---

## 2. Internal Backend Module Pattern

Every domain module under `backend/app/modules/<module_name>/` follows a uniform layered structure:

```text
modules/<module_name>/
├── router.py        # FastAPI APIRouter (HTTP parsing, auth/town dependencies, response mapping)
├── schemas.py       # Pydantic v2 Request/Response DTOs (never expose ORM models directly)
├── service.py       # Business logic, orchestration, transaction boundaries, domain events
├── repository.py    # SQLAlchemy 2.0 async queries (strictly enforces town_id scoping)
├── models.py        # SQLAlchemy ORM table definitions
└── interfaces.py    # Public contract exposed to other modules (read-only DTOs / commands)
```

**Strict Dependency Rules:**
- `router.py` -> `service.py` -> `repository.py` -> `models.py` (never skip layers; routers never query DB directly).
- Cross-module calls **must** go through another module's `service.py` / `interfaces.py`, never by importing another module's `repository.py` or mutating its ORM models directly.

---

## 3. Core Technical Workflows

### 3.1 Bilingual Search & Geospatial Ranking Algorithm

Search combines **PostgreSQL Full-Text Search (FTS)**, **`pg_trgm` fuzzy similarity**, **curated EN/TE/Tenglish synonym expansion**, and **PostGIS proximity**.

1. **Query Normalization:**
   - Trim, lowercase, collapse whitespace.
   - Check `search_synonyms` table (cached in Redis per locale) to expand Tenglish/Telugu colloquial terms (e.g., `"mandula"` -> `["pharmacy", "medical", "మందుల"]`, `"davakhana"` -> `["hospital", "clinic", "ఆసుపత్రి"]`).
2. **Search Document Maintenance:**
   - Each `business` maintains a denormalized `search_vector` (`tsvector`) and `search_text` (`text`) combining:
     - English & Telugu business names (Weight `A`)
     - Category & subcategory names in EN + TE (Weight `B`)
     - Locality name, landmark, tags, and service keywords in EN + TE (Weight `C`)
     - Short description in EN + TE (Weight `D`)
   - Updated synchronously on listing create/update (and re-indexed via background job if a category or synonym changes).
3. **Query Execution (Single SQL Query via SQLAlchemy + PostGIS):**
   - Filter: `b.town_id = :town_id AND b.status = 'published' AND b.deleted_at IS NULL`.
   - Optional filters: `category_id`, `locality_id`, `is_verified`, `open_now` (evaluated against `business_hours` in town's timezone), `ST_DWithin(b.location, :user_point, :radius_m)`.
   - Match condition: `b.search_vector @@ websearch_to_tsquery('simple', :expanded_query)` OR `similarity(b.search_text, :raw_query) > 0.25` OR `b.search_text ILIKE '%' || :raw_query || '%'`.
   - Composite Ranking Score:
     - `text_score` (weighted `ts_rank_cd` + `pg_trgm` similarity)
     - `+ verification_boost` (`+0.15` if `is_verified = true`)
     - `+ distance_score` (inverse decay when `lat,lng` provided)
     - Sponsored slots (Post-MVP): fetched cleanly via a separate bounded query (e.g., max 2 top sponsored slots matching `town_id` + `category/query`) and merged at top with explicit `is_sponsored: true` flag so organic ranking stays predictable and transparent.

### 3.2 Operating Hours & "Open Now" Evaluation
- Stored in `business_hours` as `(business_id, day_of_week [0=Mon..6=Sun], open_time TIME, close_time TIME, is_closed BOOLEAN, is_24_hours BOOLEAN)`. Supports split shifts (multiple rows per `day_of_week`, e.g., morning 09:00–13:00 and evening 17:00–21:00).
- Backend computes `is_open_now` and `next_status_change` using the town's IANA timezone (e.g., `Asia/Kolkata`) so residents traveling outside IST still see accurate local town hours.

### 3.3 Phone OTP Authentication & Session Lifecycle

```mermaid
sequenceDiagram
    actor User as Merchant / User
    participant Web as Next.js App
    participant API as FastAPI (identity)
    participant Redis as Redis 7
    participant Worker as ARQ Worker
    participant SMS as SMS Provider

    User->>Web: Enter 10-digit Indian mobile number
    Web->>API: POST /api/v1/auth/otp/request
    API->>Redis: Check rate limits (per phone & per IP)
    API->>Redis: Store HMAC-hashed 6-digit OTP (TTL 5 min, max 5 attempts)
    API->>Redis: Enqueue send_otp_sms job
    API-->>Web: 202 Accepted (masked phone, retry_after_sec)
    Worker->>SMS: Send DLT-approved OTP template
    User->>Web: Submit 6-digit OTP
    Web->>API: POST /api/v1/auth/otp/verify
    API->>Redis: Verify hashed OTP & delete key
    API->>API: Upsert User record (role: merchant/resident)
    API-->>Web: Set HttpOnly Secure SameSite=Lax Refresh Cookie + Short-lived Access JWT (15m)
```

### 3.4 Media Upload & Processing Pipeline
1. Client requests a presigned upload URL via `POST /api/v1/towns/{slug}/businesses/{id}/media/presign` (validating MIME type `image/jpeg|png|webp` and max size `5 MB`).
2. Client uploads directly to S3-compatible staging prefix (zero large-file buffering through FastAPI).
3. Client calls `POST .../media/confirm` -> API creates `business_media` row (`status='processing'`) and enqueues `process_business_image` on ARQ.
4. ARQ worker downloads staging object, strips EXIF/GPS metadata for privacy, generates WebP variants (`thumb_400`, `card_800`, `full_1600`), uploads to public CDN bucket, deletes staging object, and marks `status='ready'`.

### 3.5 Engagement Event Ingestion (Low-Overhead Lead Tracking)
- Resident taps Call / WhatsApp / Directions -> Frontend fires a non-blocking `navigator.sendBeacon` (or `fetch(..., { keepalive: true })`) to `POST /api/v1/towns/{slug}/engagement/events`.
- API validates `business_id`, deduplicates rapid duplicate clicks per `(session_hash, business_id, event_type)` using Redis `SET NX EX 60`, and pushes raw events to a Redis stream/list.
- ARQ periodic job flushes and aggregates events every 5 minutes into `business_engagement_daily` (avoiding hot-row write contention on PostgreSQL during traffic spikes).

---

## 4. Frontend Low-Level Design (Next.js App Router)

- **Rendering Strategy:**
  - **SSR / ISR (Server Components):** Town Home, Category Directory, Business Detail Page — ensures fast First Contentful Paint on 4G, full SEO indexing, dynamic `LocalBusiness` JSON-LD, and localized Open Graph cards for WhatsApp sharing.
  - **Client Components (Islands):** Interactive Map (MapLibre GL JS dynamically imported to keep initial bundle small), Autocomplete Search Bar, Filter Drawer, Merchant Forms, Admin Moderation Console.
- **Internationalization (`next-intl`):**
  - Middleware enforces locale prefix (`/en/...` or `/te/...`).
  - Static UI chrome stored in `src/messages/en.json` and `src/messages/te.json`.
  - Dynamic API content requested with `Accept-Language: te` (or `?locale=te`), returning resolved localized fields alongside fallback metadata.
  - Typography: `Inter` for Latin/English and `Noto Sans Telugu` (loaded via `next/font/google` with `display: 'swap'`) for crisp Telugu rendering on Android.
- **State & Data Fetching:**
  - Server Components fetch directly from FastAPI over internal network with Next.js cache tags (`town:{slug}`, `business:{id}`).
  - Client interactive views (Merchant & Admin portals) use TanStack Query with typed OpenAPI-generated TypeScript clients (`openapi-typescript`).
