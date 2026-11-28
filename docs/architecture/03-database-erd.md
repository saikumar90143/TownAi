# Database Entity-Relationship Diagram (ERD) & Schema Design

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Database Engine:** PostgreSQL 16+ with PostGIS 3.4+, `pg_trgm`, `unaccent`  
**ORM & Migrations:** SQLAlchemy 2.0 (async) + GeoAlchemy2 + Alembic  

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    TOWNS ||--o{ TOWN_TRANSLATIONS : has
    TOWNS ||--o{ LOCALITIES : contains
    LOCALITIES ||--o{ LOCALITY_TRANSLATIONS : has
    TOWNS ||--o{ BUSINESSES : scopes
    TOWNS ||--o{ USER_ROLES : scopes
    TOWNS ||--o{ PROMOTIONS : scopes

    CATEGORIES ||--o{ CATEGORIES : parent_of
    CATEGORIES ||--o{ CATEGORY_TRANSLATIONS : has
    CATEGORIES ||--o{ BUSINESS_CATEGORIES : classifies
    BUSINESSES ||--o{ BUSINESS_CATEGORIES : belongs_to

    LOCALITIES ||--o{ BUSINESSES : locates
    USERS ||--o{ BUSINESSES : owns
    USERS ||--o{ USER_ROLES : assigned

    BUSINESSES ||--o{ BUSINESS_TRANSLATIONS : has
    BUSINESSES ||--o{ BUSINESS_HOURS : schedules
    BUSINESSES ||--o{ BUSINESS_MEDIA : displays
    BUSINESSES ||--o{ BUSINESS_CLAIMS : claimed_via
    BUSINESSES ||--o{ ISSUE_REPORTS : flagged_by
    BUSINESSES ||--o{ BUSINESS_ENGAGEMENT_DAILY : tracks
    BUSINESSES ||--o{ SUBSCRIPTIONS : subscribes
    BUSINESSES ||--o{ PROMOTIONS : promoted_via

    USERS ||--o{ BUSINESS_CLAIMS : submits
    USERS ||--o{ AUDIT_LOGS : performs
    SUBSCRIPTION_PLANS ||--o{ SUBSCRIPTIONS : defines
    SUBSCRIPTION_PLANS ||--o{ PLAN_TOWN_PRICES : priced_in
    TOWNS ||--o{ PLAN_TOWN_PRICES : overrides

    TOWNS {
        uuid id PK
        varchar slug UK
        varchar state_code
        varchar country_code
        varchar timezone
        varchar currency_code
        varchar default_locale
        geography center_point
        geography boundary
        boolean is_active
        jsonb settings
        timestamptz created_at
    }

    LOCALITIES {
        uuid id PK
        uuid town_id FK
        varchar slug
        varchar pincode
        geography center_point
        boolean is_active
    }

    CATEGORIES {
        uuid id PK
        uuid parent_id FK
        varchar slug UK
        varchar icon_name
        int sort_order
        boolean is_active
    }

    USERS {
        uuid id PK
        varchar phone_e164 UK
        varchar email UK
        varchar full_name
        varchar preferred_locale
        boolean is_active
        timestamptz last_login_at
        timestamptz created_at
    }

    USER_ROLES {
        uuid id PK
        uuid user_id FK
        varchar role
        uuid town_id FK
        timestamptz created_at
    }

    BUSINESSES {
        uuid id PK
        uuid town_id FK
        uuid locality_id FK
        uuid owner_user_id FK
        varchar slug
        varchar status
        varchar primary_phone
        varchar secondary_phone
        varchar whatsapp_phone
        varchar website_url
        geography location
        boolean is_verified
        timestamptz verified_at
        tsvector search_vector
        text search_text
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    BUSINESS_TRANSLATIONS {
        uuid id PK
        uuid business_id FK
        varchar locale
        varchar name
        text short_description
        text address_line
        varchar landmark
        text_array tags
    }

    BUSINESS_HOURS {
        uuid id PK
        uuid business_id FK
        smallint day_of_week
        time open_time
        time close_time
        boolean is_closed
        boolean is_24_hours
    }

    BUSINESS_MEDIA {
        uuid id PK
        uuid business_id FK
        varchar media_type
        varchar storage_key
        varchar status
        boolean is_cover
        int sort_order
    }

    BUSINESS_CLAIMS {
        uuid id PK
        uuid town_id FK
        uuid business_id FK
        uuid claimant_user_id FK
        varchar status
        varchar proof_storage_key
        text notes
        uuid reviewed_by FK
        timestamptz reviewed_at
    }

    ISSUE_REPORTS {
        uuid id PK
        uuid town_id FK
        uuid business_id FK
        uuid reporter_user_id FK
        varchar issue_type
        text description
        varchar status
        uuid resolved_by FK
        timestamptz created_at
    }

    BUSINESS_ENGAGEMENT_DAILY {
        uuid business_id PK_FK
        date metric_date PK
        uuid town_id FK
        int profile_views
        int call_clicks
        int whatsapp_clicks
        int directions_clicks
        int share_clicks
    }

    SUBSCRIPTION_PLANS {
        uuid id PK
        varchar code UK
        varchar name_en
        varchar name_te
        int duration_days
        int base_price_paise
        jsonb features
        boolean is_active
    }

    SUBSCRIPTIONS {
        uuid id PK
        uuid town_id FK
        uuid business_id FK
        uuid plan_id FK
        varchar status
        timestamptz starts_at
        timestamptz ends_at
        varchar payment_provider
        varchar external_ref
    }

    PROMOTIONS {
        uuid id PK
        uuid town_id FK
        uuid business_id FK
        varchar placement_type
        uuid category_id FK
        timestamptz starts_at
        timestamptz ends_at
        varchar status
    }

    AUDIT_LOGS {
        uuid id PK
        uuid town_id FK
        uuid actor_user_id FK
        varchar action
        varchar entity_type
        uuid entity_id
        jsonb before_state
        jsonb after_state
        text reason
        timestamptz created_at
    }
```

---

## 2. Schema Design Conventions

1. **Primary Keys:** `UUID` (application-generated UUIDv7 for time-ordered B-tree index locality).
2. **Timestamps:** All timestamps stored as `TIMESTAMPTZ` in UTC (`created_at`, `updated_at`, and `deleted_at` for soft-deletable entities).
3. **Money:** Stored as integer minor units (`paise` for INR, e.g., `49900` = ₹499.00) to avoid floating-point rounding errors.
4. **Multi-Town Scoping:** Every town-bound table includes a non-null `town_id` FK (`ON DELETE RESTRICT`) and composite unique constraints scoped by `town_id` (e.g., `UNIQUE (town_id, slug)` on `businesses` and `localities`).
5. **Bilingual Translations:** Stored in child `*_translations` tables with `UNIQUE (<entity>_id, locale)` where `locale` is `en` or `te` (extensible without DDL changes).
6. **Geospatial Types:** `GEOGRAPHY(Point, 4326)` for accurate meter-based distance calculations (`ST_DWithin`, `ST_Distance`) across India without manual projection math.

---

## 3. Critical Table Details & Indexing Strategy

### 3.1 `businesses` (Core Discovery Table)
| Index Name | Definition | Purpose |
| :--- | :--- | :--- |
| `uq_businesses_town_slug` | `UNIQUE (town_id, slug) WHERE deleted_at IS NULL` | Canonical URL lookup per town |
| `ix_businesses_town_status` | `(town_id, status, is_verified DESC, updated_at DESC) WHERE deleted_at IS NULL` | Fast town listing & default sorting |
| `ix_businesses_location_gist` | `USING GIST (location)` | PostGIS `ST_DWithin` / map bounding box / nearest queries |
| `ix_businesses_search_vector_gin` | `USING GIN (search_vector)` | Full-text search across EN/TE terms |
| `ix_businesses_search_text_trgm` | `USING GIN (search_text gin_trgm_ops)` | Fuzzy/typo-tolerant matching & autocomplete |
| `ix_businesses_town_phone` | `(town_id, primary_phone) WHERE deleted_at IS NULL` | Duplicate business detection during submission/moderation |

### 3.2 `search_synonyms` (Auxiliary Search Table)
Stores curated bilingual & Tenglish alias mappings:
- `id (UUID PK)`, `town_id (UUID NULLABLE FK — NULL for global)`, `locale (VARCHAR)`, `term (VARCHAR)`, `canonical_terms (TEXT[])`, `is_active (BOOLEAN)`.
- Enables mapping colloquial terms (e.g., `"mandula shop"` -> `["pharmacy", "medical store"]`) without hardcoding synonyms in application code.

### 3.3 `user_roles` (Town-Scoped RBAC)
- `role` enum: `resident`, `merchant`, `town_moderator`, `town_admin`, `super_admin`.
- `town_id`: `NULL` for `super_admin` (platform-wide) and `resident`; populated for `town_moderator` and `town_admin` (a user may hold multiple rows to moderate multiple towns).

### 3.4 `business_engagement_daily` (Analytics Rollup)
- Composite PK `(business_id, metric_date)` with index on `(town_id, metric_date)`.
- Keeps storage compact and merchant dashboard queries instantaneous (`SUM(...) WHERE business_id = ? AND metric_date >= ?`).

### 3.5 Post-MVP Readiness Tables (`subscription_plans`, `plan_town_prices`, `subscriptions`, `promotions`, `invoices`)
- Included in the ERD and domain ownership plan now so `monetization` foreign keys and `town_id` scoping are cleanly aligned.
- `invoices` (linked to `subscriptions` and `promotions`, storing GST-ready INR amounts in `paise`, invoice number, and payment status) and all monetization Alembic migrations will be introduced in Phase 3 without altering the core `businesses` schema.

---

## 4. Alembic Migration Strategy

- One Alembic environment (`backend/alembic/`) managing all modules' SQLAlchemy models (imported centrally in `alembic/env.py`).
- **Naming Convention:** `YYYYMMDD_HHMM_<module>_<short_description>.py`.
- **Safe Migrations Policy:**
  - Never drop or rename columns in a single destructive step in production; use expand-and-contract migrations.
  - Create large indexes `CONCURRENTLY` in production once tables grow.
  - Every PR with a migration must pass `alembic upgrade head` -> `alembic downgrade -1` -> `alembic upgrade head` in CI.


---

## Addendum (Migrations `0007` & `0008` — Onboarding, Discoverability & Category Sponsored Placements)

### New Tables
- **`tags`**: Multilingual search keywords (`slug`, `name_en`, `name_te`, `transliterations` JSONB, `normalized_key` unique, optional `category_id`, `status`: `approved|pending|rejected|inactive`, `is_active`).
- **`business_tags`**: Normalized link `(business_id, tag_id, town_id, status)` with unique `(business_id, tag_id)`.
- **`business_service_areas`**: Home-service / delivery coverage `(business_id, town_id, area_id?, radius_km?, notes?)` with partial unique `(business_id, area_id)` where `area_id IS NOT NULL`.
- **`campaign_placements`**: Admin-approved sponsored slots (`position` 1–5) per `(town_id, category_id, subcategory_id?, scope_subcategory_id)` with `starts_at`, `ends_at`, `status` (`pending_approval|active|paused|expired|cancelled`), `approved_by`.
  - **PostgreSQL `btree_gist` Exclusion Constraints**:
    - `excl_campaign_placements_active_slot`: Prevents two `active` placements from occupying the same `(town_id, category_id, scope_subcategory_id, position)` during overlapping `tstzrange(starts_at, ends_at, '[)')`.
    - `excl_campaign_placements_active_business`: Prevents the same business from occupying two `active` slots in the same scope during overlapping windows.

### Extended Tables
- **`businesses`**: Added `email`, `onboarding_step` (`1..4`), `has_physical_premises`, `price_range`, `payment_methods` (JSONB); `location` nullable for drafts/non-premises with `ck_businesses_published_location`.
- **`category_attributes`**: Added `is_required`, `validation_rules` (JSONB), `is_active`.
- **`business_media`**: Added `storage_provider` (`local|s3|r2|gcs`), `width_px`, `height_px`, `is_private`.
- **`business_services_products`**: Extended `catalog_item_type` with `'specialty'`.
- **`sponsored_campaigns`**: Added `subcategory_id`, `subscription_id`, `payment_id`, `allow_parent_fallback`, `approved_by_user_id`, `approved_at`, `cancelled_at`, `notes`; extended `campaign_status` with `pending_approval`, `payment_pending`, `cancelled`.
- **`analytics_events`**: Extended `analytics_event_type` with `sponsored_impression`, `sponsored_click`, `website_click`; added nullable `campaign_id` and `placement_id`.
