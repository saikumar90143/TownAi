# High-Level Design (HLD)

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Architecture Style:** Modular Monolith (Backend) + SSR/ISR Web Application (Frontend)  
**Related Documents:** [Low-Level Design](./02-lld.md) | [Database ERD](./03-database-erd.md) | [Domain Modules](./04-domain-modules.md) | [ADRs](../adr/README.md)

---

## 1. System Context Diagram

```mermaid
flowchart TB
    subgraph Users["End Users & Operators"]
        R["Residents & Visitors<br/>(Mobile Web — EN / TE)"]
        M["Local Business Owners<br/>(Merchant Portal — Mobile/Web)"]
        A["Town Moderators & Super Admins<br/>(Admin Console — Web)"]
    end

    subgraph Platform["TownPulse Platform"]
        WEB["Next.js Web App<br/>(TypeScript, App Router, SSR/ISR)"]
        API["FastAPI Modular Monolith<br/>(Python 3.12+, SQLAlchemy, Alembic)"]
        WORKER["Background Job Worker<br/>(ARQ / Redis-backed Async Worker)"]
        DB[("PostgreSQL 16 + PostGIS<br/>Primary Relational & Geospatial Store")]
        CACHE[("Redis 7<br/>Cache, Rate Limits, OTP, Job Queue")]
        OBJ[("S3-Compatible Object Storage<br/>Business Media & Verification Docs")]
    end

    subgraph External["External Services"]
        CDN["CDN / Edge Proxy<br/>(Cloudflare — TLS, WAF, Media Cache)"]
        SMS["SMS OTP Provider<br/>(MSG91 / DLT-Compliant India SMS)"]
        TILES["Map Tile Provider<br/>(OpenStreetMap / MapTiler / Protomaps)"]
        PAY["Payment Gateway (Post-MVP)<br/>(Razorpay / UPI)"]
    end

    R --> CDN
    M --> CDN
    A --> CDN
    CDN --> WEB
    CDN --> API
    CDN --> OBJ

    WEB -->|"Server-side & Client REST API"| API
    WEB -->|"Map Tiles"| TILES
    API --> DB
    API --> CACHE
    API --> OBJ
    API -->|"Enqueue Async Tasks"| CACHE
    WORKER --> CACHE
    WORKER --> DB
    WORKER --> SMS
    API -->|"Checkout / Webhooks (Post-MVP)"| PAY
```

---

## 2. Architectural Principles

1. **Modular Monolith, Not Microservices:** All backend domains live in one deployable FastAPI codebase with strict internal module boundaries, shared ACID transactions, and single operational footprint (see [ADR-001](../adr/ADR-001-modular-monolith.md)).
2. **Multi-Town First:** Every town-scoped entity references `town_id`. URLs are scoped by `/{locale}/{town_slug}/...` (with optional subdomain rewrite support). Zero hardcoded town identifiers exist in code.
3. **Read-Optimized Discovery Path:** Discovery pages (Town Home, Category Listings, Business Detail) leverage Next.js ISR/SSR + Redis read-through caching + PostgreSQL covering/GiST indexes for sub-200ms p95 API responses on mobile 4G.
4. **Bilingual by Construction:** UI strings are managed in Next.js (`next-intl`), while domain content uses normalized translation tables (`en`, `te`, extensible) with automatic fallback.
5. **Swappable External Adapters:** SMS OTP, object storage, map tiles, and payment gateways sit behind clean Python/TypeScript interfaces so vendors can be swapped without touching domain logic.

---

## 3. Component Responsibilities

| Component | Technology | Primary Responsibilities |
| :--- | :--- | :--- |
| **Edge / CDN** | Cloudflare (or Nginx + CDN) | TLS termination, DDoS/WAF protection, Turnstile bot protection, static asset & resized image caching, optional subdomain routing (`jangaon.domain.in` -> `/en/jangaon`). |
| **Web Frontend** | Next.js (App Router, TypeScript, Tailwind CSS, `next-intl`, MapLibre GL JS) | Mobile-first responsive UI for Residents, Merchant Portal, and Admin Console; SSR/ISR for SEO (`LocalBusiness` JSON-LD, Open Graph, `hreflang`); bilingual rendering (EN/TE). |
| **API Backend** | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), GeoAlchemy2, Alembic | Stateless REST API (`/api/v1/...`), domain business logic across 9 cohesive modules, RBAC & JWT/OTP auth, PostGIS spatial queries, PostgreSQL FTS + `pg_trgm` search, OpenAPI spec generation. |
| **Background Worker** | ARQ (async Python worker on Redis) running from the same codebase | Async SMS/OTP dispatch, image thumbnail/WebP processing, engagement event batch aggregation, stale-listing reminders, subscription expiry sweeps (Post-MVP). |
| **Primary Database** | PostgreSQL 16 + PostGIS 3.4 + `pg_trgm` + `unaccent` | Source of truth for towns, localities, categories, businesses, translations, geospatial coordinates, moderation queues, audit logs, users, engagement summaries, and subscriptions. |
| **Cache & Broker** | Redis 7 | Read-through caching (town config, category tree, business detail), OTP short-TTL storage, sliding-window rate limiting, JWT refresh token revocation list, ARQ job queue. |
| **Object Storage** | S3-compatible (Cloudflare R2 / AWS S3; MinIO locally) | Public bucket (via CDN) for business photos; private bucket (presigned URLs only) for merchant claim verification documents. |

---

## 4. Multi-Town Routing & Resolution Strategy

```mermaid
flowchart LR
    REQ["Incoming Request"] --> EDGE{"Host / Path Check"}
    EDGE -->|"/{locale}/{town_slug}/..."| MW["Next.js Middleware"]
    EDGE -->|"Optional: {town_slug}.domain.in"| MW
    EDGE -->|"/" (root)| RES["Town Selector / Auto-Redirect<br/>(Cookie -> Default Active Town)"]
    MW --> VAL["Validate Locale (en|te)<br/>& Town Slug (Cached Registry)"]
    VAL -->|Valid| PAGE["Render Town-Scoped Page"]
    VAL -->|Unknown Town| NOTFOUND["404 / Town Directory Page"]
```

- **Canonical URL Structure:** `/{locale}/{town_slug}/...` (e.g., `/en/jangaon`, `/te/jangaon/categories/healthcare`, `/en/jangaon/b/{business_slug}`).
- **API Scoping:** All town-scoped endpoints use `/api/v1/towns/{town_slug}/...`. A FastAPI dependency (`get_active_town`) resolves `town_slug` -> `Town` (cached in Redis for 5 min) and injects `town.id` into downstream services.

---

## 5. Caching & Performance Strategy

| Data / Endpoint | Cache Layer | TTL | Invalidation Strategy |
| :--- | :--- | :--- | :--- |
| Active Towns Registry | Redis + Next.js ISR | 5 min | Explicit key eviction on town update |
| Category Tree & Counts per Town | Redis + Next.js ISR | 5 min | Explicit eviction when listing published/archived in town |
| Business Detail Page | Next.js ISR + Redis | 2 min | On-demand revalidation + Redis delete on listing edit/approval |
| Search & Autocomplete Results | Redis (short TTL) | 30–60 sec | TTL expiry (keyed by `town_id + locale + query_hash + filters`) |
| Static Business Images | CDN Edge | 30 days | Immutable content-addressed filenames (`{uuid}.webp`) |

---

## 6. Deployment & CI/CD Topology

```mermaid
flowchart LR
    DEV["Developer PR"] --> GHA["GitHub Actions CI"]
    subgraph CI["CI Pipeline"]
        LINT["Lint & Typecheck<br/>(ruff, mypy, eslint, tsc)"]
        TEST["Unit & Integration Tests<br/>(pytest + PostGIS + Redis, Vitest)"]
        BUILD["Docker Image Build<br/>(Frontend & Backend)"]
        SEC["Dependency & Container Scan"]
    end
    GHA --> LINT --> TEST --> BUILD --> SEC
    SEC -->|"Merge to main"| STG["Staging Environment<br/>(Docker Compose / Cloud Run / VPS)"]
    STG -->|"Smoke & E2E Tests + Manual Gate"| PROD["Production Environment<br/>(Docker Containers + Managed Postgres/Redis)"]
```

- **Local Development:** Single `docker-compose.yml` running `postgres` (PostGIS image), `redis`, `minio`, `api` (FastAPI), `worker` (ARQ), and `web` (Next.js).
- **Production Portability:** Containerized stateless `web`, `api`, and `worker` services can deploy cleanly to a single cost-effective VPS (Docker Compose + Caddy/Nginx) for MVP launch and scale horizontally to managed containers (ECS / Cloud Run / Kubernetes) with managed PostgreSQL & Redis as town count grows.

---

## 7. Cross-Cutting Concerns

- **Observability:** Structured JSON logs (`structlog` in Python) with `X-Request-ID` propagated from Next.js -> FastAPI -> Worker; OpenTelemetry-ready instrumentation; `/health/live` and `/health/ready` endpoints.
- **Database Migrations:** Exclusively managed via Alembic; zero manual DDL changes; migration step runs as a pre-deploy job before new API containers accept traffic.
- **Graceful Degradation:** If Redis is temporarily unavailable, read endpoints bypass cache and query PostgreSQL directly (rate limits fail open or fall back to conservative in-memory limits for non-auth reads, while OTP endpoints fail closed to prevent SMS abuse).
