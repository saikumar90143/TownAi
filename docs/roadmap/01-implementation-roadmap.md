# Phased Implementation Roadmap

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Target Architecture:** Modular Monolith (FastAPI + Next.js + PostgreSQL/PostGIS + Redis)  
**Launch Strategy:** Launch in Jangaon, Telangana (as a data-driven town tenant) -> Validate Engagement -> Activate Monetization -> Scale to Additional Towns

---

## 1. Roadmap Overview

```mermaid
flowchart LR
    P0["Phase 0 (Complete)<br/>Discovery & Planning<br/>PRD, HLD/LLD, ERD, ADRs"] --> P1["Phase 1 (Weeks 1–2)<br/>Platform Foundation<br/>Repo, Docker, CI, Schema,<br/>Auth & Multi-Town Core"]
    P1 --> P2["Phase 2 (Weeks 3–6)<br/>MVP Discovery & Ops<br/>Search, Maps, Bilingual UI,<br/>Merchant & Admin Portals"]
    P2 --> P2B["Phase 2.5 (Weeks 7–8)<br/>Data Seeding, QA & Launch<br/>Jangaon Field Onboarding,<br/>Perf/Security Audit, Go-Live"]
    P2B --> P3["Phase 3 (Weeks 9–14)<br/>Monetization & Retention<br/>Subscriptions, Promotions,<br/>Merchant Analytics, Reviews"]
    P3 --> P4["Phase 4 (Months 4+)<br/>Multi-Town Scale & Growth<br/>Towns #2–#10, Microsites,<br/>Growth Services"]
```

---

## 2. Detailed Phase Breakdown

### Phase 0: Product Discovery & Technical Planning *(Current Phase — Complete)*
- **Deliverables:** PRD, Personas & Journeys, Requirements (`FR`/`NFR`), MVP/Post-MVP Scope, HLD, LLD, Database ERD, Domain Modules, API Conventions, Security Requirements, Testing & Acceptance Criteria, ADRs, Roadmap.
- **Exit Criteria:** Stakeholder sign-off on Open Product Decisions (`OPD-01` through `OPD-07`, especially brand name, SMS DLT vendor, and map tile provider).

---

### Phase 1: Platform Foundation & Multi-Town Core *(Estimated: 2 Weeks)*
**Goal:** Establish a production-grade engineering foundation with zero business-logic debt.

- **Deliverables:**
  1. Monorepo scaffolding (`backend/`, `frontend/`, `infra/`, `.github/workflows/`).
  2. Local Docker Compose stack (`postgres` + PostGIS, `redis`, `minio`, `api`, `worker`, `web`).
  3. GitHub Actions CI pipeline (`ruff`, `mypy`, `import-linter`, `pytest` with PostGIS/Redis, `eslint`, `tsc`, Docker build).
  4. Core Alembic migrations: `towns`, `town_translations`, `localities`, `locality_translations`, `categories`, `category_translations`, `users`, `user_roles`, `audit_logs`.
  5. `identity` module: Mobile OTP auth flow (with dev mock + pluggable SMS adapter), JWT access + rotating `HttpOnly` refresh cookies, town-scoped RBAC dependencies.
  6. `towns` & `catalog` modules: Town resolution middleware/dependency, Super Admin town & category CRUD APIs, seed script for global categories + synthetic test towns.
  7. Next.js App Router skeleton with `next-intl` (`en`, `te`), `Noto Sans Telugu` typography, `/{locale}/{townSlug}` routing, and OpenAPI TypeScript client generation.
- **Exit Criteria:** CI green on `main`; 2 synthetic towns isolated end-to-end in integration tests; `/health/ready` green in Docker.

---

### Phase 2: MVP Discovery, Merchant Portal & Moderation *(Estimated: 4 Weeks)*
**Goal:** Deliver all `P0` functional requirements (`FR-001` through `FR-025`) for a complete resident, merchant, and moderator experience.

- **Sprint 2.1 — Listings & Bilingual Profiles (Weeks 3–4):**
  - `listings` module: Business CRUD, bilingual translations with fallback, PostGIS location storage, split-shift operating hours (`Open Now` in town timezone), S3 presigned media upload + ARQ WebP/EXIF-strip processor, duplicate detection.
  - Resident UI: Mobile-first Town Home, Category Directory, Business Detail Page (SSR/ISR, `LocalBusiness` JSON-LD, Open Graph previews, one-tap Call / WhatsApp / Directions / Share).
- **Sprint 2.2 — Search, Map & Lead Tracking (Week 5):**
  - `search` module: PostgreSQL FTS + `pg_trgm` + `search_synonyms` (EN/TE/Tenglish) + PostGIS proximity ranking + autocomplete + Redis short-TTL caching.
  - Resident UI: Instant Search bar, Filter drawer (`Open Now`, `Verified`, `Locality`), Interactive MapLibre GL JS view with marker clustering and `Near Me`.
  - `engagement` module: Non-blocking click/view event ingestion via Redis + ARQ 5-minute rollup into `business_engagement_daily`.
- **Sprint 2.3 — Merchant Self-Service & Town Moderation Console (Week 6):**
  - Merchant Portal: OTP login, mobile-friendly Add Business form (with map pin picker), Claim Business workflow (with private S3 proof upload), edit own listing.
  - `moderation` module & Admin Console: Unified Town Moderation Queue (new submissions, claims, anonymous Turnstile-protected issue reports), duplicate alerts, approve/reject with mandatory reason, immutable `audit_logs` viewer.
- **Exit Criteria:** All `AC-01` through `AC-05` Playwright E2E scenarios pass on mobile and desktop in both `en` and `te`.

---

### Phase 2.5: Staging Hardening, Jangaon Onboarding & MVP Launch *(Estimated: 2 Weeks)*
**Goal:** Validate quality, seed real verified data for Jangaon, and launch publicly.

- **Deliverables:**
  1. Complete India DLT SMS registration and connect live OTP provider (e.g., MSG91).
  2. Production deployment (Docker + TLS/Cloudflare + automated daily PostgreSQL backups + Sentry/structured logging).
  3. Performance & Accessibility audit: Lighthouse Mobile 4G LCP < 2.5s, WCAG 2.1 AA (`axe-core`), security checklist (`SEC-001`–`SEC-020`).
  4. **Jangaon Data Onboarding:** Operations team uses Admin Console to onboard and verify inaugural Jangaon categories, localities, and verified local businesses (zero invented data).
  5. Soft beta with local merchants -> Public launch in Jangaon.
- **Exit Criteria:** 300+ verified Jangaon businesses live; zero Critical/High bugs; backup/restore drill verified.

---

### Phase 3: Monetization, Analytics & Engagement *(Estimated: 6 Weeks — Post-MVP)*
**Goal:** Turn resident discovery traffic into recurring local merchant revenue and repeat resident visits.

- **Deliverables:**
  1. **Merchant Analytics Dashboard:** Monthly profile views, call taps, WhatsApp taps, and direction taps powered by `business_engagement_daily`.
  2. **`monetization` Module:** Alembic migrations for `subscription_plans`, `plan_town_prices`, `subscriptions`, `promotions`, `invoices`; Razorpay/UPI checkout + webhook handler + admin-assisted offline UPI activation.
  3. **Sponsored Promotions:** Time-bound Homepage Featured, Category Top Slot, and Search Boost placements with clear bilingual `Sponsored` / `ప్రాయోజిత` badges and automated expiry worker jobs.
  4. **Resident Accounts & Reviews:** Optional resident OTP login, saved/bookmarked businesses, moderated ratings & reviews, and merchant offer/announcement banners.
  5. **Ops Scale Tools:** Bulk CSV/GeoJSON import for town onboarding and automated 90-day stale-listing re-verification reminders.
- **Exit Criteria:** First paying monthly merchant subscriptions and sponsored campaigns live in Jangaon with automated invoice and expiry handling.

---

### Phase 4: Multi-Town Scale & Business Growth Services *(Months 4+ — Future)*
**Goal:** Replicate the proven Jangaon playbook across neighboring Telangana towns and launch value-added growth services.

- **Deliverables:**
  1. Onboard Towns #2–#10 via Super Admin console (town-specific pricing, local moderators, optional subdomains).
  2. Business Growth Services: Standalone merchant microsites, WhatsApp product catalog links, direct lead inquiry forms.
  3. Advanced Discovery: Telugu voice search, AI-assisted natural language search, cross-town nearby search.
  4. Infrastructure scaling: PostgreSQL read replicas, horizontal FastAPI/Next.js replicas as traffic grows.

---

## 3. Critical Path Dependencies & Pre-Phase-1 Actions

Before writing the first line of Phase 1 application code, resolve these items in parallel:
1. **Finalize Brand Name & Domain (`OPD-01`)** — needed for DNS, SSL, and India DLT entity registration.
2. **Initiate India DLT Registration (`OPD-02`)** — TRAI DLT entity + SMS OTP header/template approval takes 5–10 business days; start early so it never blocks Phase 2.5 launch.
3. **Confirm Map Tile Provider (`OPD-03`)** — verify OpenStreetMap road coverage in Jangaon and provision MapTiler/Protomaps key.
4. **Confirm Initial Category Taxonomy & Telugu Translations** — prepare the authoritative English + Telugu category/subcategory list for Phase 1 seeding.
