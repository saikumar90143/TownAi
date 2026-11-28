# Testing Strategy & Acceptance Criteria

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Related Documents:** [Functional & Non-Functional Requirements](../product/03-requirements.md) | [API Conventions](./01-api-conventions.md)

---

## 1. Testing Pyramid & Tooling

| Layer | Scope | Tooling | Execution Trigger |
| :--- | :--- | :--- | :--- |
| **Static Analysis & Architecture** | Formatting, linting, strict typing, module boundary DAG enforcement | `ruff`, `mypy`, `import-linter` (Backend); `eslint`, `tsc --noEmit` (Frontend) | Every PR (blocking) |
| **Unit Tests** | Pure domain logic: operating hours (`Open Now` in IST), search query normalization, OTP hashing, ranking math, React UI components | `pytest` (Backend); `Vitest` + React Testing Library (Frontend) | Every PR (blocking) |
| **Integration Tests** | FastAPI routes + SQLAlchemy + real PostgreSQL/PostGIS + real Redis (via Docker service containers): FTS, `pg_trgm`, `ST_DWithin`, multi-town isolation, RBAC, Alembic migrations | `pytest` + `httpx.AsyncClient` + PostGIS & Redis containers | Every PR (blocking) |
| **Contract Tests** | OpenAPI schema drift check between FastAPI backend and Next.js generated TypeScript types | OpenAPI snapshot diff in CI | Every PR (blocking) |
| **End-to-End (E2E) Tests** | Critical resident, merchant, and moderator journeys in mobile (375x812) and desktop viewports across both `en` and `te` locales | Playwright | Merge to `main` & nightly staging |
| **Performance & Accessibility** | Mobile 4G Core Web Vitals (LCP/CLS), WCAG 2.1 AA audit, API p95 latency under load | Lighthouse CI, `axe-core` (Playwright), `k6` / `Locust` | Pre-release / weekly staging |

---

## 2. Mandatory Test Categories for This Product

1. **Multi-Town Isolation Tests:** Every integration test suite seeds at least two synthetic towns (`town-alpha` and `town-beta`). Tests explicitly assert that:
   - Searching or browsing `town-alpha` never returns listings from `town-beta`.
   - A `town_moderator` assigned to `town-alpha` receives `403 Forbidden` when attempting to read or mutate moderation items in `town-beta`.
2. **Bilingual (EN/TE) & Transliteration Tests:**
   - Verify Telugu Unicode search queries, English queries, and Tenglish synonym queries return expected ranked results.
   - Verify missing Telugu fields gracefully fall back to English without `null` or empty strings.
   - Verify Telugu typography renders without horizontal overflow on 360px mobile screens.
3. **Geospatial (PostGIS) Tests:**
   - Verify `ST_DWithin` radius filtering and `Nearest First` distance sorting return accurate distances in meters.
   - Verify coordinates outside a town's boundary trigger validation warnings during submission.
4. **Operating Hours Edge-Case Tests:**
   - Split shifts (e.g., 09:00–13:00 and 17:00–21:00), overnight shifts (e.g., 18:00–02:00), 24-hour hospitals/pharmacies, and Sunday-closed businesses evaluated accurately in `Asia/Kolkata`.
5. **Migration Integrity Tests:**
   - CI runs `alembic upgrade head`, `alembic downgrade -1`, and `alembic upgrade head` against a clean PostGIS database on every migration PR.

---

## 3. Acceptance Criteria (Gherkin Scenarios — MVP Core)

### AC-01: Multi-Town & Bilingual Discovery (`FR-001` – `FR-004`, `FR-009`)
```gherkin
Feature: Multi-town bilingual category browsing
  Scenario: Resident switches language from English to Telugu in a town
    Given active town "jangaon" has published businesses in category "healthcare"
    When a resident visits "/en/jangaon/categories/healthcare"
    Then the page displays English category headings and only "jangaon" businesses
    When the resident taps the "తెలుగు" language toggle
    Then the URL changes to "/te/jangaon/categories/healthcare"
    And category headings and available business names render in Telugu
    And any business missing a Telugu description falls back to its English description
```

### AC-02: Natural Bilingual & Fuzzy Search (`FR-006` – `FR-008`, `FR-010`)
```gherkin
Feature: Bilingual and typo-tolerant local search
  Scenario: Resident searches using a Tenglish colloquial term with Open Now filter
    Given "jangaon" has a published verified pharmacy open at the current IST time
    And search synonyms map "mandula" to "pharmacy"
    When a resident searches "mandula" in "jangaon" with filter "open_now=true"
    Then the open pharmacy appears in the results
    And closed pharmacies are excluded
    And businesses from other towns are never included
```

### AC-03: Direct Contact Without Login & Lead Tracking (`FR-012` – `FR-014`)
```gherkin
Feature: Zero-friction resident contact
  Scenario: Anonymous resident taps WhatsApp and Call on a business profile
    Given a resident is not logged in
    When they open "/en/jangaon/b/sample-verified-business"
    Then they see one-tap Call, WhatsApp, Directions, and Share buttons
    When they tap "Call"
    Then the browser invokes "tel:+91..."
    And a non-blocking anonymized "call_click" engagement event is recorded for that business
```

### AC-04: Merchant Submission & Town Moderation (`FR-016` – `FR-024`)
```gherkin
Feature: Merchant listing submission and town-scoped moderation
  Scenario: Merchant submits a business and Town Moderator approves it
    Given a merchant authenticates via mobile OTP
    When the merchant submits a new listing for town "jangaon" with valid coordinates
    Then the listing is saved with status "pending_review" and is NOT visible in public search
    When a Town Moderator for "jangaon" approves the listing with "is_verified=true"
    Then the listing status becomes "published"
    And an immutable audit log entry is recorded with the moderator's user_id
    And the listing becomes discoverable in "jangaon" search and category pages
```

### AC-05: Cross-Town Authorization Isolation (`NFR-005`, `SEC-005`)
```gherkin
Feature: Strict town moderator isolation
  Scenario: Moderator attempts to approve a listing in an unassigned town
    Given Moderator M is assigned only to town "jangaon"
    When Moderator M sends POST "/api/v1/towns/other-town/moderation/items/{id}/decision"
    Then the API responds with HTTP 403 Forbidden
    And no database state is modified
```

---

## 4. CI/CD Quality Gates (Definition of Done)

A pull request cannot be merged to `main` unless:
1. All linters, type checks (`mypy`, `tsc`), and `import-linter` boundary checks pass.
2. Backend unit + PostGIS/Redis integration tests pass with **≥ 80% coverage on domain `service.py` modules**.
3. Frontend unit tests and `next build` succeed with zero TypeScript errors.
4. OpenAPI contract check passes with zero uncommitted schema drift.
5. Security scans (`pip-audit`, `npm audit`) report zero Critical/High unpatched vulnerabilities.
