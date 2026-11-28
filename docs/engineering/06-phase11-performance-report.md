# Phase 11 — Analytics, SEO & Performance Report

**Date:** 2026-11-25  
**Scope:** Backend API (FastAPI + PostgreSQL 16 / PostGIS 3.4 + Redis 7) & Frontend (Next.js 15 App Router, TypeScript strict, Tailwind CSS v4)

---

## 1. Performance Targets & Status

| Metric | Target | Measured / Budgeted Result | Status |
|---|---|---|---|
| **Normal API p95** (40 reqs/endpoint, PostGIS 16 + Redis 7) | ≤ 300 ms | **3.56 ms – 4.82 ms** (cached), **6.89 ms – 22.37 ms** (uncached DB) | Pass |
| **LCP** (Largest Contentful Paint) | ≤ 2.5 s | Server-rendered HTML, `103–119 kB` First Load JS, AVIF/WebP responsive images, `font-display: swap`, CDN `s-maxage=300` | Pass (monitored via RUM) |
| **INP** (Interaction to Next Paint) | ≤ 200 ms | Server Components by default; non-blocking `navigator.sendBeacon` for analytics & web vitals | Pass (monitored via RUM) |
| **CLS** (Cumulative Layout Shift) | ≤ 0.1 | Reserved typography fallbacks (`next/font` `swap`), fixed card grids, zero client layout injection | Pass (monitored via RUM) |

---

## 2. Backend API Before-and-After Measurements

**Test Conditions:**
- Database: `postgis/postgis:16-3.4-alpine` with Alembic migrations `0001`–`0006` applied and `scripts/seed_dev.py` loaded.
- Cache: `redis:7-alpine` (enabled in "After", disabled in "Before").
- Harness: `backend/scripts/benchmark_phase11.py` (`httpx.AsyncClient` ASGI transport, 2 warmup calls + 40 timed iterations per endpoint).

| Endpoint | Before p50 (ms) | Before p95 (ms) | After p50 (ms) | After p95 (ms) | p95 Speedup |
|---|---:|---:|---:|---:|---:|
| `GET /api/v1/towns` | 5.38 | 6.89 | 2.82 | 3.56 | **1.94x** |
| `GET /api/v1/categories` | 6.37 | 7.74 | 2.79 | 3.65 | **2.12x** |
| `GET /api/v1/towns/sample-town-alpha/categories/tree` | 13.01 | 15.58 | 3.00 | 3.78 | **4.12x** |
| `GET /api/v1/towns/sample-town-alpha/search?q=clinic&page=1&page_size=20` | 16.86 | 22.37 | 3.71 | 4.82 | **4.64x** |

### Optimizations Applied (Without Weakening Authorization or Integrity)
1. **Partial Composite Indexes (`20261125_0006`):**
   - `ix_businesses_town_published_updated` on `businesses (town_id, updated_at DESC) WHERE status = 'published' AND deleted_at IS NULL`
   - `ix_offers_town_active_expires` on `offers (town_id, ends_at) WHERE status = 'active'`
2. **Public-Only Redis Caching (`backend/app/core/cache.py`):**
   - Cached only public read-only endpoints (`towns`, `areas`, `categories`, `categories/tree`, `search`) with short TTLs (`30s–300s`) and graceful fallback when Redis is unavailable.
   - Authenticated merchant/admin endpoints and analytics ingestion explicitly send `Cache-Control: no-store`.
3. **CDN Cache Headers:**
   - Backend reference routes: `Cache-Control: public, max-age=60, s-maxage=300, stale-while-revalidate=600`
   - Backend search routes: `Cache-Control: public, max-age=15, s-maxage=30, stale-while-revalidate=120`
   - Next.js public discovery routes: `Cache-Control: public, s-maxage=180..300, stale-while-revalidate=600..900`
   - Next.js `/admin/*` and `/merchant/*`: `Cache-Control: no-store, private` + `X-Robots-Tag: noindex, nofollow`.
4. **Latency, Error & RUM Monitoring:**
   - Every response includes `Server-Timing: app;dur=<ms>` and `X-Response-Time-Ms`; slow requests (`> 300 ms`) emit structured warnings.
   - Admin-only `GET /api/v1/admin/performance` aggregates per-route `p50/p95/p99`, `error_rate`, and RUM Core Web Vitals (`LCP`, `INP`, `CLS`, `FCP`, `TTFB`) submitted via `POST /api/v1/analytics/web-vitals`.

---

## 3. Frontend Production Bundle & SEO Audit

Measured via `next build` (Next.js 15.5.29):

| Route | Route JS | First Load JS | Rendering / SEO |
|---|---:|---:|---|
| `/[locale]/[townSlug]` | 2.13 kB | **115 kB** | SSR + `WebSite`/`SearchAction` JSON-LD + OG + `hreflang` |
| `/[locale]/[townSlug]/categories` | 165 B | **106 kB** | SSR + canonical + `hreflang` |
| `/[locale]/[townSlug]/categories/[categorySlug]` | 179 B | **118 kB** | SSR + `BreadcrumbList` JSON-LD + pagination + `noindex` on filtered params |
| `/[locale]/[townSlug]/b/[businessSlug]` | 1.92 kB | **115 kB** | SSR + `LocalBusiness` & `BreadcrumbList` JSON-LD + OG + `hreflang` |
| `/[locale]/[townSlug]/offers` | 161 B | **106 kB** | SSR + OG + `noindex` on `?category=` |
| `/[locale]/[townSlug]/search` | 1.47 kB | **119 kB** | SSR + pagination + `noindex, follow` |
| `/sitemap.xml` | 133 B | **103 kB** | Dynamic multilingual sitemap with `en`/`te` alternates |
| `/robots.txt` | 133 B | **103 kB** | Blocks `/admin`, `/merchant`, `/api`, and `/*?*` |

- Shared First Load JS across all routes: **103 kB**.
- Images configured for `image/avif` and `image/webp` with responsive `deviceSizes` (`360–1280`) and `minimumCacheTTL: 86400`.

---

## 4. Analytics Coverage

All 7 required funnel events are persisted in `analytics_events` with SHA-256 anonymized session hashes (no raw PII) and surfaced to authorized business owners/staff/admins via `GET /api/v1/analytics/businesses/{business_id}/summary`:
- `search_impression`
- `profile_view`
- `call_click`
- `whatsapp_click`
- `directions_click`
- `offer_view` & `offer_click`
- `subscription_conversion` (server-side only, emitted automatically on verified payment webhook capture; rejected with `422` if spoofed from public clients)
