# Architecture Decision Records (ADRs)

This directory captures significant architectural decisions made during Phase 0 and future phases of the TownPulse platform. Each ADR records the context, the decision made, alternatives considered, and consequences.

## Index

| ID | Title | Status | Date |
| :--- | :--- | :--- | :--- |
| [ADR-001](./ADR-001-modular-monolith.md) | Adopt a Modular Monolith Backend Architecture | Accepted | 2026-11-24 |
| [ADR-002](./ADR-002-multi-town-architecture.md) | Multi-Town Tenancy via Shared Schema (`town_id`) & Path Routing | Accepted | 2026-11-24 |
| [ADR-003](./ADR-003-bilingual-i18n-and-search.md) | English/Telugu Localization & PostgreSQL FTS + Trigram Search | Accepted | 2026-11-24 |
| [ADR-004](./ADR-004-geospatial-postgis.md) | PostGIS Spatial Engine & MapLibre/OpenStreetMap Display Strategy | Proposed | 2026-11-24 |
| [ADR-005](./ADR-005-tech-stack-and-caching.md) | Core Stack: Next.js, FastAPI, PostgreSQL, Redis, SQLAlchemy/Alembic | Accepted | 2026-11-24 |
| [ADR-006](./ADR-006-auth-and-verification.md) | Passwordless Mobile OTP Auth & Moderated Business Claiming | Proposed | 2026-11-24 |

> **Status Legend:** `Accepted` = aligned with core technical direction; `Proposed` = recommended default pending final stakeholder sign-off on vendor/OPD choices.
