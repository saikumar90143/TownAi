# TownPulse — Production Readiness, Security Audit & Operations Runbook

**Audit Date:** 2026-11-25  
**Release Verdict:** **READY FOR STAGING DEPLOYMENT — HOLD PRODUCTION UNTIL UNRESOLVED HIGH/CRITICAL ITEMS ARE RESOLVED & EXPLICIT APPROVAL IS GRANTED**

---

## 1. 20-Point Security & Production Readiness Audit

| # | Area | Status | Controls Verified |
|---|---|---|---|
| 1 | **Authentication** | Pass | Argon2id password hashing (`argon2-cffi`), phone OTP with 5m expiry, 5-attempt lockout & 60s resend cooldown, `HttpOnly`/`SameSite=lax`/`Secure` (`tp_session`) cookies, server-side revocation & expiry. |
| 2 | **Authorization** | Pass | Server-side `require_roles(...)` & `require_business_access(...)` enforced on every protected endpoint; denial audit events persisted in independent DB transactions. |
| 3 | **Business Ownership** | Pass | `BusinessMembership` role checks (`owner`/`manager`/`staff`) prevent IDOR across profile, products, services, media, offers, analytics, checkout, and team endpoints. |
| 4 | **Admin Permissions** | Pass | 3-tier separation (`moderator` vs `admin` vs `super_admin`); destructive actions require `confirm=true`; private verification evidence (`proof_storage_key`) redacted in API responses. |
| 5 | **SQL Injection** | Pass | SQLAlchemy 2.0 parameterized queries throughout; AI search uses strict Pydantic `extra="forbid"` + allowlisted fields (zero raw SQL generation); tested with SQLi payloads. |
| 6 | **XSS** | Pass | React auto-escaping, `safeJsonLd()` escaping `<`, `>`, `&` in all JSON-LD scripts, `Content-Security-Policy` + `X-Content-Type-Options: nosniff` + `X-Frame-Options: DENY`. |
| 7 | **CSRF** | Pass | Session-bound `tp_csrf` cookie + mandatory `X-CSRF-Token` header verification (`verify_csrf`) on all cookie-authenticated state mutations. |
| 8 | **File Uploads** | Pass | Magic-byte inspection + MIME allowlist (`image/jpeg`, `image/png`, `image/webp`) + 5 MB hard cap + randomized storage keys in `backend/app/modules/listings/uploads.py`. |
| 9 | **Rate Limiting** | Pass | Sliding-window rate limiter on login, OTP, public search (`60/min`), and AI search (`20/min`) returning `429 RATE_LIMITED`. |
| 10 | **Payment Webhooks** | Pass | Server-side HMAC-SHA256 signature verification (`verify_webhook_signature`), idempotent `webhook_events` deduplication, zero client-side payment trust. |
| 11 | **Secret Management** | Pass | Zero hardcoded secrets in repo; `Settings.validate_production_readiness()` fails fast in `staging`/`production` if `AUTH_SECRET_KEY` (<32 chars), `DATABASE_URL`, wildcard CORS, `DEBUG=true`, or `PAYMENT_WEBHOOK_SECRET` is unsafe. |
| 12 | **Personal Data Handling** | Pass | Analytics uses SHA-256 session hashes (no raw IP/PII stored); verification evidence keys redacted from admin list/detail APIs; private consoles send `Cache-Control: no-store`. |
| 13 | **Database Backups** | Pass | `ops/scripts/backup_postgres.sh` (`pg_dump --format=custom --compress=9` + SHA-256 checksum + S3 SSE upload + 14d retention) & verified `ops/scripts/restore_postgres.sh`. |
| 14 | **Error Handling** | Pass | Centralized exception handlers in `backend/app/core/exceptions.py` return uniform JSON error envelope without stack traces or internal SQL details. |
| 15 | **Logging** | Pass | Structured JSON logging via `structlog` with per-request `X-Request-ID`, method, path, and slow-request warnings (`> 300ms`). |
| 16 | **Dependency Vulnerabilities** | **Action Needed** | `npm audit` identified 8 advisories: `next` bundled `postcss` (High, GHSA-qx2v-qp2m-jg93 / path traversal in source maps) and dev-only `vitest`/`tinypool`/`esbuild` (Critical/Moderate in test runner only). Tracked in Section 2. |
| 17 | **API Validation** | Pass | Strict Pydantic v2 schemas across all modules (`422 VALIDATION_ERROR` with field-level details), bounded pagination, E.164 phone and coordinate bounds validation. |
| 18 | **Search Abuse & Scraping** | Pass | Per-IP rate limiting on `/search` & `/search/ai`, bounded `page_size`, `robots.txt` blocking `/*?*`, and Redis caching to absorb burst reads. |
| 19 | **Accessibility** | Pass | Semantic landmarks, breadcrumb/pagination `aria-label`s, focus rings, responsive 375px/768px/1280px QA verified with `0px` horizontal overflow. |
| 20 | **Performance** | Pass | API p95 `3.56–4.82 ms` (target `≤ 300 ms`), Next.js First Load JS `103–119 kB`, AVIF/WebP images, CDN `Cache-Control`, RUM Core Web Vitals telemetry. |

---

## 2. Unresolved Risks Register

| ID | Risk | Severity | Owner | Recommended Fix |
|---|---|---|---|---|
| **R-01** | `next@15.5.29` bundles a vulnerable `postcss` (`<=8.5.22`, GHSA-qx2v-qp2m-jg93 / GHSA-r28c-9q8g-f849) | **High** | Frontend Lead | Upgrade `next` to `16.4.6+` (or patched `15.x` release once published) in a dedicated staging PR and re-verify `npm audit` + full build. |
| **R-02** | Dev-only test runner `vitest@2.1.9` pulls vulnerable `tinypool` (Critical, GHSA-5gmw-xhrv-c9v3) and `esbuild`/`@vitest/mocker` (Moderate) | **Medium** (Dev/CI only; not shipped in runtime image) | Frontend Lead | Upgrade `vitest` to `4.1.12+` in a dedicated PR; verify `npm test` and CI green. |
| **R-03** | Local filesystem media storage (`uploads/`) is single-node only | **High** (before multi-replica prod) | Backend / Infra Lead | Swap `uploads.py` storage backend to S3/R2/GCS with signed URLs before scaling `api` beyond 1 replica. |
| **R-04** | In-process sliding-window `metrics_registry` resets on container restart and is per-replica | **Medium** | Platform / SRE | Export Prometheus `/metrics` scraped by Prometheus/Alertmanager using `ops/monitoring/alerts.yml`. |
| **R-05** | Staging/Production SMS OTP provider & live Razorpay credentials not yet provisioned | **High** (launch blocker) | DevOps / Product | Provision production SMS gateway + Razorpay live keys in secret manager and verify end-to-end on staging before production approval. |
| **R-06** | `Content-Security-Policy` currently includes `'unsafe-inline'` for Next.js inline JSON-LD/hydration scripts | **Low** | Security / Frontend | Adopt per-request CSP nonces via Next.js middleware after staging stabilization. |

---

## 3. Production Runbook

### Pre-Deployment (Staging First)
1. Merge to `main` -> `.github/workflows/deploy.yml` runs full CI + security regression tests and deploys to **staging** automatically.
2. Verify staging health:
   - `curl -fsS https://<staging>/api/v1/health/ready` returns `{"data":{"status":"ok",...}}`.
   - `curl -fsS https://<staging>/robots.txt` and `/sitemap.xml` return `200 OK`.
   - Confirm `GET /api/v1/admin/performance` shows `error_rate == 0` and `overall_p95_ms < 300`.
3. Never deploy to production automatically. Production requires explicit manual `workflow_dispatch` with `deploy_production=true` AND GitHub Environment `production` reviewer approval.

### Backup & Restore Verification
- **Backup (daily cron + pre-release):**
  ```bash
  PGHOST=... PGUSER=... PGDATABASE=... PGPASSWORD=... BACKUP_S3_URI=s3://... ./ops/scripts/backup_postgres.sh
  ```
- **Restore drill (monthly on staging):**
  ```bash
  PGHOST=... PGUSER=... PGDATABASE=... PGPASSWORD=... ./ops/scripts/restore_postgres.sh /backups/<file>.dump
  ```

### Monitoring & Alerting
- Load `ops/monitoring/alerts.yml` into Prometheus/Alertmanager.
- Critical pages: `TownPulseApiReadinessDown`, `TownPulseApiHighErrorRate` (>1% 5xx for 5m), `TownPulseBackupStale` (>26h).
- Warning alerts: `TownPulseApiLatencyP95Breach` (>300ms for 5m), `TownPulseSearchRateLimitSpike`.

---

## 4. Rollback Instructions

1. **Application Rollback (Zero-Downtime Image Revert):**
   - Identify last known-good immutable image digest (`API_IMAGE`, `WEB_IMAGE`).
   - Re-deploy previous tags via `docker compose -f docker-compose.prod.yml up -d --no-deps api web` (or target orchestrator rollback).
   - Verify `GET /api/v1/health/ready` returns `200 OK`.
2. **Database Schema Rollback (Only if migration caused failure):**
   - Stop `api` traffic first.
   - Run `alembic downgrade -1` (all migrations `0001`–`0006` have tested `downgrade()` handlers; note PostgreSQL enum additions in `0006` are additive and safe to leave in place).
   - If data corruption occurred, restore the pre-release backup using `ops/scripts/restore_postgres.sh`.
3. **Post-Incident:**
   - Capture `X-Request-ID` logs and `/api/v1/admin/performance` snapshot, open a postmortem, and add a regression test before re-deploying.

---

## 5. Go / No-Go Release Checklist

- [x] All backend static checks pass (`ruff check`, `ruff format --check`, `mypy` strict).
- [x] All backend unit, integration, E2E, and critical security regression tests pass against live PostGIS.
- [x] All frontend checks pass (`eslint`, `prettier`, `tsc --noEmit`, `vitest`, `next build`).
- [x] `Settings.validate_production_readiness()` enforces secrets, HTTPS cookies, non-wildcard CORS, and `DEBUG=false`.
- [x] Production Docker (`docker-compose.prod.yml`), backup/restore scripts, and alerting rules committed.
- [x] Staging-first CI/CD workflow (`.github/workflows/deploy.yml`) with manual production approval gate committed.
- [ ] **Staging Gate:** Deploy to staging and pass smoke + E2E QA.
- [ ] **Risk Gate:** Resolve or formally accept **R-01** (`next`/`postcss` upgrade), **R-03** (object storage), and **R-05** (live SMS + payment credentials).
- [ ] **Approval Gate:** Obtain explicit written sign-off from Engineering & Security owner before triggering `deploy_production=true`.
