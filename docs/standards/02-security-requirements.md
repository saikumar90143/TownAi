# Security Requirements

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Scope:** Application Security, AuthN/AuthZ, Data Privacy (India DPDP Act 2023), Anti-Abuse & Infrastructure Hardening

---

## 1. Authentication & Session Management

| ID | Requirement |
| :--- | :--- |
| **SEC-001** | **Phone OTP Hardening:** Generate cryptographically random 6-digit OTPs (`secrets.randbelow`). Store only HMAC-SHA256 hashed OTPs in Redis with a strict 5-minute TTL and a maximum of 5 failed verification attempts before invalidation. |
| **SEC-002** | **OTP Abuse Prevention:** Enforce multi-dimensional Redis rate limits on `/auth/otp/request`: max 3 requests per phone number per 15 minutes, max 10 per phone per 24 hours, and max 15 per IP per 15 minutes, backed by Cloudflare Turnstile on the web client. |
| **SEC-003** | **Token Architecture:** Issue short-lived JWT Access Tokens (15 min TTL, signed with RS256/EdDSA or rotated HS256 secret) and opaque Refresh Tokens (30-day sliding TTL, stored hashed in Redis/DB) delivered in `HttpOnly; Secure; SameSite=Lax` cookies. Implement refresh token rotation with reuse detection. |
| **SEC-004** | **Admin Authentication:** Town Moderators, Town Admins, and Super Admins must authenticate with strong credentials (password hashed via Argon2id + mandatory 2FA/OTP verification) and shorter idle session timeouts (8 hours). |

---

## 2. Authorization & Multi-Town Isolation (RBAC)

| Role | Scope | Allowed Actions |
| :--- | :--- | :--- |
| `anonymous` | Public active towns | Browse, search, view published listings, log anonymized click events, submit rate-limited issue reports. |
| `resident` *(Post-MVP)* | Public active towns | Anonymous actions + bookmarks, reviews, own profile management. |
| `merchant` | Owned businesses only | Submit new listings, submit claims, edit own verified businesses, view own engagement metrics & subscriptions. |
| `town_moderator` | Assigned `town_id`(s) only | Create/edit/verify listings in assigned town(s), process moderation queue (submissions, claims, reports). |
| `town_admin` | Assigned `town_id`(s) only | Moderator actions + manage town localities, town banners, sponsored placements, and town moderators. |
| `super_admin` | Global | Manage towns, global categories, synonyms, subscription plans, all users/roles, and platform settings. |

- **SEC-005 (Mandatory Tenant Scoping):** Every town-scoped repository method must accept and filter by `town_id`. Authorization middleware must verify that `town_moderator` / `town_admin` holds a `user_roles` entry matching the resolved `town_id` of the request—preventing Broken Object Level Authorization (BOLA / IDOR) across towns.
- **SEC-006 (Ownership Verification):** Merchant edit/analytics endpoints must assert `business.owner_user_id == current_user.id` AND `business.town_id == resolved_town.id`.

---

## 3. Input Validation, Media Safety & OWASP Top 10

- **SEC-007 (SQL Injection):** Use SQLAlchemy parameterized queries exclusively; zero string-interpolated SQL, including inside PostGIS/FTS clauses.
- **SEC-008 (XSS & Injection):** React/Next.js auto-escaping; strict Content-Security-Policy (CSP) header; sanitize any rich/markdown fields (MVP uses plain text only for descriptions/landmarks); escape JSON-LD output safely.
- **SEC-009 (CSRF):** State-changing endpoints using cookie-based refresh tokens must validate `Origin`/`Referer` headers and enforce `SameSite=Lax`.
- **SEC-010 (Media Upload Security):**
  - Validate file magic bytes (not just filename extension) in the ARQ image processor.
  - Enforce 5 MB max upload size via S3 presigned POST policy.
  - Re-encode all uploaded images to WebP via Pillow/libvips, automatically stripping EXIF/GPS metadata and neutralizing polyglot payloads.
  - Verification documents (`business_claims.proof_storage_key`) must reside in a **private** S3 bucket accessible only via short-lived (5-minute) presigned GET URLs generated for authorized moderators of that town.
- **SEC-011 (SSRF Prevention):** Do not fetch user-supplied URLs from backend servers; validate `website_url` scheme (`http://` or `https://` only) and render with `rel="noopener noreferrer nofollow"`.

---

## 4. Data Privacy & Indian Regulatory Compliance (DPDP Act, 2023)

- **SEC-012 (Data Minimization):** Residents can discover and contact businesses without providing any PII. Browser geolocation coordinates (`lat`, `lng`) used for "Near Me" sorting are **never** persisted to the database or logged in access logs.
- **SEC-013 (Consent & Privacy Notice):** Present clear bilingual (EN/TE) privacy and consent notices when collecting merchant phone numbers, verification documents, or resident accounts.
- **SEC-014 (Data Retention & Deletion):**
  - Verification proof documents uploaded for business claims are automatically deleted from private storage 90 days after claim resolution (retaining only the audit log decision).
  - Users can request account deletion/anonymization, which scrubs personal phone/email while preserving anonymized audit integrity.
- **SEC-015 (PII in Logs):** Structured logging middleware must redact `Authorization`, `Cookie`, OTP codes, full phone numbers (mask to `+91******3210`), and request bodies on auth endpoints.

---

## 5. Anti-Spam, Rate Limiting & Infrastructure Security

- **SEC-016 (Rate Limiting):** Redis sliding-window rate limits per IP/user:
  - Public read/search APIs: 120 req/min per IP.
  - Issue reports & anonymous writes: 5 req/hour per IP + Turnstile token.
  - Engagement event endpoint: 60 req/min per IP + Redis deduplication.
- **SEC-017 (Transport & Headers):** Enforce HTTPS (TLS 1.2+), HSTS (`max-age=31536000; includeSubDomains`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and strict CORS allowlist (only platform frontend origins).
- **SEC-018 (Secrets Management):** Zero secrets in Git; use `.env` locally (gitignored) and platform secret managers (GitHub Actions Secrets / Vault / Cloud Secret Manager) in staging/production.
- **SEC-019 (Supply Chain & Container Hardening):** Run Docker containers as non-root users; pin base image digests; run `pip-audit`, `npm audit`, and Trivy container scans in GitHub Actions CI.
- **SEC-020 (Immutable Audit Trail):** All moderation approvals, rejections, role assignments, and subscription status overrides write append-only records to `audit_logs` (no `UPDATE`/`DELETE` permissions on `audit_logs` for the application DB role where feasible, or enforced strictly at service layer).
