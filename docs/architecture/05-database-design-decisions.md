# Phase 2 Database Design Decisions

**Document Status:** Implemented (Phase 2 — Database & Backend Core)  
**Migration:** `backend/alembic/versions/20261124_0001_initial_schema.py`  
**Related:** [Database ERD](./03-database-erd.md) | [Domain Modules](./04-domain-modules.md) | [ADR-002](../adr/ADR-002-multi-town-architecture.md) | [ADR-004](../adr/ADR-004-geospatial-postgis.md)

---

## 1. Summary of Implemented Schema (21 Tables, 16 Enums)

| Domain Module | Tables Implemented |
| :--- | :--- |
| `towns` | `towns`, `areas` |
| `identity` | `users`, `user_roles` |
| `catalog` | `categories`, `category_attributes` |
| `listings` | `businesses`, `business_categories`, `business_memberships`, `business_hours`, `business_media`, `business_services_products`, `verification_records`, `offers` |
| `moderation` | `reviews`, `reports`, `audit_logs` |
| `monetization` | `subscription_plans`, `subscriptions`, `payments` |
| `engagement` | `analytics_events` |

---

## 2. Key Database Design Decisions

### DD-01: UUID Primary Keys & Timezone-Aware Timestamps
- Every table uses PostgreSQL native `UUID` primary keys (`UUIDTimestampMixin`) and `TIMESTAMPTZ` UTC columns (`created_at`, `updated_at`, `deleted_at`, `starts_at`, `ends_at`, `occurred_at`, `paid_at`).
- Append-only tables (`audit_logs`, `analytics_events`) intentionally omit `updated_at` to reinforce immutability.

### DD-02: Inline Bilingual Columns (`*_en`, `*_te`) for Phase 2 Simplicity
- **Decision:** Core display entities (`towns`, `areas`, `categories`, `category_attributes`, `businesses`, `business_services_products`, `offers`, `subscription_plans`) store `*_en` (required) and `*_te` (nullable, falling back to `en`) inline rather than across 8+ separate `*_translations` join tables.
- **Rationale:** Eliminates N+1 / multi-table joins on every discovery read while delivering first-class English and Telugu support.
- **Upgrade Path:** When a 3rd regional language is added in Phase 4+, introduce a normalized translation table or JSONB locale map without breaking existing `*_en`/`*_te` columns.

### DD-03: Multi-Town Tenant Isolation at Schema & Repository Layers
- Every town-scoped table carries a non-null `town_id` FK (`ON DELETE RESTRICT` to prevent accidental cascading town deletion).
- Uniqueness constraints are town-scoped (`uq_businesses_town_slug`, `uq_areas_town_slug`), allowing identical business or area slugs in different towns.
- `user_roles` uses two partial unique indexes (`uq_user_roles_global` where `town_id IS NULL` and `uq_user_roles_town` where `town_id IS NOT NULL`) because PostgreSQL treats `NULL` values as distinct in standard unique constraints.

### DD-04: PostGIS `GEOGRAPHY(POINT, 4326)` for Accurate Meter Distances
- `businesses.location`, `towns.center_point`, and `areas.center_point` use `GEOGRAPHY(POINT, 4326)` (WGS84), with GeoAlchemy2 automatically managing GiST spatial indexes.
- `BusinessRepository.find_within_radius` uses `ST_DWithin` (index-accelerated) + `ST_Distance` directly in meters without manual projection math.

### DD-05: Strict Enums, Check Constraints & Referential Integrity
- All status and role fields use explicit PostgreSQL `ENUM` types (created and dropped cleanly in Alembic `upgrade()` / `downgrade()`).
- Domain invariants enforced at the DB layer:
  - `ck_users_contact_required`: `phone_e164 IS NOT NULL OR email IS NOT NULL`
  - `ck_business_hours_day`: `0 <= day_of_week <= 6`
  - `ck_reviews_rating_range`: `1 <= rating <= 5`
  - `ck_offers_date_range` & `ck_subscriptions_date_range`: `ends_at > starts_at`
  - Non-negative money (`paise`) on `business_services_products`, `subscription_plans`, `payments`.
- Delete semantics: `RESTRICT` on parent towns/plans/subscriptions/categories to protect financial & catalog history; `CASCADE` on child rows owned by a business (`business_hours`, `business_media`, `business_memberships`); `SET NULL` on optional actor/reviewer references in `audit_logs` and `verification_records`.

### DD-06: Transaction-Safe Session & Repository Pattern
- `DatabaseManager.session_scope()` (and FastAPI `get_db_session`) owns the ACID transaction boundary: commits on clean exit, rolls back on any exception.
- `BaseRepository` and domain repositories call `session.flush()` (never `commit()`), enabling atomic multi-repository workflows (e.g., creating a business + membership + audit log in one transaction).

### DD-07: Reversible Migrations & PostGIS System Table Exclusion
- `alembic/env.py` excludes PostGIS system tables (`spatial_ref_sys`, `geometry_columns`, `geography_columns`) from Alembic autogenerate diffs.
- Initial migration `20261124_0001` is fully reversible (`alembic upgrade head` -> `alembic downgrade base` -> `alembic upgrade head`), verified in CI against `postgis/postgis:16-3.4-alpine`.
