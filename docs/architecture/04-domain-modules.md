# Domain Modules & Ownership

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Architecture Style:** Modular Monolith (`backend/app/modules/`)  
**Related Documents:** [HLD](./01-hld.md) | [LLD](./02-lld.md) | [ADR-001: Modular Monolith](../adr/ADR-001-modular-monolith.md)

---

## 1. Module Dependency Map

```mermaid
flowchart TD
    TOWNS["towns<br/>(Town Registry & Localities)"]
    IDENTITY["identity<br/>(Users, OTP Auth, RBAC)"]
    CATALOG["catalog<br/>(Categories & Taxonomies)"]
    LISTINGS["listings<br/>(Businesses, Hours, Media, Claims)"]
    SEARCH["search<br/>(FTS, PostGIS, Synonyms, Ranking)"]
    ENGAGEMENT["engagement<br/>(Lead Events & Daily Rollups)"]
    MODERATION["moderation<br/>(Queues, Issue Reports, Audit Logs)"]
    MONETIZATION["monetization<br/>(Plans, Subscriptions, Promotions)"]
    NOTIFICATIONS["notifications<br/>(SMS/OTP & Alert Adapters)"]

    LISTINGS --> TOWNS
    LISTINGS --> CATALOG
    LISTINGS --> IDENTITY
    SEARCH --> TOWNS
    SEARCH --> CATALOG
    SEARCH --> LISTINGS
    SEARCH -.->|"Active sponsored slots (Post-MVP)"| MONETIZATION
    ENGAGEMENT --> TOWNS
    ENGAGEMENT --> LISTINGS
    MODERATION --> TOWNS
    MODERATION --> IDENTITY
    MODERATION --> LISTINGS
    MODERATION --> NOTIFICATIONS
    MONETIZATION --> TOWNS
    MONETIZATION --> LISTINGS
    MONETIZATION --> NOTIFICATIONS
    IDENTITY --> TOWNS
    IDENTITY --> NOTIFICATIONS
```

> **Rule:** Dependency arrows must form a **Directed Acyclic Graph (DAG)**. Circular imports between domain modules are forbidden and enforced via automated import-linter checks in CI.

---

## 2. Domain Module Specifications & Ownership

### 2.1 `towns`
- **Responsibility:** System of record for active/inactive towns, geographic boundaries, localities/wards, town-level settings, default locale, and feature flags.
- **Owned Tables:** `towns`, `town_translations`, `localities`, `locality_translations`.
- **Public Interfaces:** `get_town_by_slug(slug)`, `get_town_by_id(town_id)`, `list_active_towns(locale)`, `list_localities(town_id, locale)`.
- **Primary Owner Role:** Platform Core / Backend Lead.

### 2.2 `identity`
- **Responsibility:** User accounts, phone OTP issuance/verification, admin credentials, JWT access/refresh token lifecycle, and town-scoped RBAC authorization dependencies.
- **Owned Tables:** `users`, `user_roles`, `refresh_tokens` (or Redis-backed session store).
- **Public Interfaces:** `require_authenticated_user`, `require_role(role, town_id)`, `get_user_summary(user_id)`.
- **Primary Owner Role:** Backend Security / Core Lead.

### 2.3 `catalog`
- **Responsibility:** Global 2-level category/subcategory taxonomy, bilingual labels, icons, sort orders, and per-town active listing counts.
- **Owned Tables:** `categories`, `category_translations`.
- **Public Interfaces:** `get_category_tree(town_id, locale)`, `validate_category_ids(ids)`.
- **Primary Owner Role:** Product / Backend Engineer.

### 2.4 `listings`
- **Responsibility:** Lifecycle of business entities—creation, editing, bilingual translations, PostGIS coordinates, operating hours (`Open Now` calculation), media upload confirmation, business ownership, and claim submission.
- **Owned Tables:** `businesses`, `business_translations`, `business_categories`, `business_hours`, `business_media`, `business_claims`.
- **Public Interfaces:** `get_business_detail(town_id, slug, locale)`, `get_businesses_by_ids(ids, locale)`, `publish_business(id)`, `assign_owner(business_id, user_id)`, `find_potential_duplicates(town_id, phone, point)`.
- **Primary Owner Role:** Core Discovery / Backend Engineer.

### 2.5 `search`
- **Responsibility:** Bilingual full-text + trigram + PostGIS geospatial search, autocomplete suggestions, synonym/transliteration expansion, and search document indexing.
- **Owned Tables:** `search_synonyms` (reads `businesses`, `business_translations`, `categories`, `localities` via read-optimized queries or projections).
- **Public Interfaces:** `search_businesses(town_id, query, filters, geo, locale, pagination)`, `autocomplete(town_id, prefix, locale)`, `reindex_business(business_id)`.
- **Primary Owner Role:** Search & Data Engineer.

### 2.6 `engagement`
- **Responsibility:** High-throughput, anonymized resident action tracking (profile views, call taps, WhatsApp taps, directions taps, shares) and daily rollups for merchant ROI dashboards.
- **Owned Tables:** `business_engagement_daily`.
- **Public Interfaces:** `record_event(town_id, business_id, event_type, session_hash)`, `get_business_metrics(business_id, date_range)`.
- **Primary Owner Role:** Analytics / Backend Engineer.

### 2.7 `moderation`
- **Responsibility:** Unified moderation queue (new listings, claims, user-submitted issue reports), approve/reject workflows, and immutable platform audit logging.
- **Owned Tables:** `issue_reports`, `audit_logs`.
- **Public Interfaces:** `log_audit_event(...)`, `get_moderation_queue(town_id, filters)`, `decide_moderation_item(...)`.
- **Primary Owner Role:** Operations / Admin Engineer.

### 2.8 `monetization` *(Schema & hooks in MVP; active checkout in Post-MVP)*
- **Responsibility:** Subscription plans, town-specific INR pricing overrides, active merchant subscriptions, time-bound sponsored promotions, invoice records, and payment gateway webhook handling.
- **Owned Tables:** `subscription_plans`, `plan_town_prices`, `subscriptions`, `promotions`, `invoices`.
- **Public Interfaces:** `get_active_sponsored_businesses(town_id, placement, category_id)`, `get_business_entitlements(business_id)`.
- **Primary Owner Role:** Growth / Monetization Engineer.

### 2.9 `notifications`
- **Responsibility:** Vendor-agnostic outbound messaging adapters (DLT-compliant India SMS OTP, email, future WhatsApp Business API notifications) executed asynchronously via ARQ workers.
- **Owned Tables:** `notification_logs` (optional delivery audit).
- **Public Interfaces:** `enqueue_otp_sms(phone, otp_code, locale)`, `enqueue_moderation_update(user_id, template, context)`.
- **Primary Owner Role:** Platform Core Engineer.

---

## 3. Governance & Boundary Enforcement

1. **No Cross-Module Writes:** Only `listings` writes to `businesses`; when `moderation` approves a listing or claim, it invokes `listings.service.approve_listing(...)` inside a shared SQLAlchemy async session so the state change and audit log commit atomically.
2. **Automated Architecture Tests:** Use `import-linter` (Python) in CI to enforce:
   - `modules.*` cannot import `modules.<other>.models` or `modules.<other>.repository`.
   - `core` and `shared` cannot import from `modules.*`.
3. **Future Extraction Readiness:** Because every module communicates through `service.py` / `interfaces.py` and owns its tables, any high-load module (e.g., `search` or `engagement`) can be extracted into a separate service later if traffic ever justifies it—without paying microservices tax today.
