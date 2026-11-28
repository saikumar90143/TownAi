# TownPulse — Phase 0 Product & Technical Documentation

Welcome to the Phase 0 Product Discovery and Technical Planning documentation for **TownPulse** *(working codename)*—a mobile-first, bilingual (English & Telugu), multi-town hyperlocal discovery platform launching first in **Jangaon, Telangana, India**.

> **Phase 0 Rule:** This repository currently contains planning and architecture documentation only. No application code has been written yet, and no unverified Jangaon business data has been invented.

---

## Document Map

### 1. Product Discovery (`docs/product/`)
| Document | Description |
| :--- | :--- |
| [01-prd.md](./product/01-prd.md) | Vision, problem statement, business model, KPIs, risks, assumptions, and open product decisions (`OPD-01`–`OPD-07`). |
| [02-personas-and-journeys.md](./product/02-personas-and-journeys.md) | Resident, Student/Newcomer, Business Owner, Town Moderator, and Super Admin personas with end-to-end journey diagrams. |
| [03-requirements.md](./product/03-requirements.md) | Prioritized Functional Requirements (`FR-001`–`FR-030`) and Non-Functional Requirements (`NFR-001`–`NFR-012`). |
| [04-scope-and-releases.md](./product/04-scope-and-releases.md) | Release boundaries across MVP (v1.0), Post-MVP (v1.5–v2.0), and Future (v3.0+), plus explicit MVP non-goals and launch gates. |
| [05-trust-and-verification-policy.md](./product/05-trust-and-verification-policy.md) | Phase 8 trust indicator rules (Verified badge, reviews, offers, reporting, non-endorsement of unverified medical/professional credentials). |

### 2. System & Data Architecture (`docs/architecture/`)
| Document | Description |
| :--- | :--- |
| [01-hld.md](./architecture/01-hld.md) | System context diagram, component responsibilities, multi-town routing, caching, deployment, and CI/CD topology. |
| [02-lld.md](./architecture/02-lld.md) | Monorepo structure, FastAPI modular monolith internals, bilingual PostGIS/FTS search algorithm, OTP auth, media pipeline, and Next.js App Router design. |
| [03-database-erd.md](./architecture/03-database-erd.md) | Full Mermaid ERD, PostgreSQL + PostGIS schema conventions, GiST/GIN/trigram indexes, multi-town scoping, and Alembic migration strategy. |
| [04-domain-modules.md](./architecture/04-domain-modules.md) | The 9 cohesive domain modules, dependency DAG, table ownership, public contracts, and CI boundary governance. |
| [05-database-design-decisions.md](./architecture/05-database-design-decisions.md) | Phase 2 implemented schema decisions (21 tables, 16 enums, PostGIS, constraints, transaction boundaries). |
| [06-ai-search-design.md](./architecture/06-ai-search-design.md) | Phase 7 AI search architecture, prompt versioning, cost modeling, latency budgets, and fallback behavior. |

### 3. Engineering Standards (`docs/standards/`)
| Document | Description |
| :--- | :--- |
| [01-api-conventions.md](./standards/01-api-conventions.md) | RESTful URL conventions, multi-town scoping, i18n negotiation, response/error envelopes, pagination, idempotency, and OpenAPI contract checks. |
| [02-security-requirements.md](./standards/02-security-requirements.md) | OTP & JWT hardening, town-scoped RBAC, OWASP Top 10 controls, media safety, India DPDP Act 2023 privacy compliance, and audit logging. |
| [03-testing-and-acceptance.md](./standards/03-testing-and-acceptance.md) | Testing pyramid, PostGIS/i18n/multi-town isolation test suites, Gherkin acceptance criteria (`AC-01`–`AC-05`), and CI quality gates. |

### 4. Architecture Decision Records (`docs/adr/`)
| Document | Decision | Status |
| :--- | :--- | :--- |
| [ADR-001](./adr/ADR-001-modular-monolith.md) | Modular Monolith Backend Architecture | Accepted |
| [ADR-002](./adr/ADR-002-multi-town-architecture.md) | Shared Schema (`town_id`) Multi-Town Tenancy & Path Routing | Accepted |
| [ADR-003](./adr/ADR-003-bilingual-i18n-and-search.md) | EN/TE Translation Tables & PostgreSQL FTS + `pg_trgm` Search | Accepted |
| [ADR-004](./adr/ADR-004-geospatial-postgis.md) | PostGIS Spatial Engine & MapLibre/OSM Display Strategy | Proposed |
| [ADR-005](./adr/ADR-005-tech-stack-and-caching.md) | Next.js, FastAPI, PostgreSQL, Redis, SQLAlchemy/Alembic Stack | Accepted |
| [ADR-006](./adr/ADR-006-auth-and-verification.md) | Passwordless Mobile OTP Auth & Moderated Business Claiming | Proposed |

### 5. Execution Roadmap (`docs/roadmap/`)
| Document | Description |
| :--- | :--- |
| [01-implementation-roadmap.md](./roadmap/01-implementation-roadmap.md) | Phased delivery plan from Phase 1 (Foundation) through Phase 4 (Multi-Town Scale & Growth), with exit criteria and pre-Phase-1 actions. |

---

## Key Open Product Decisions (Summary)
See [01-prd.md §10.2](./product/01-prd.md#102-unresolved-product-decisions-require-stakeholder-sign-off) for full details:
- **OPD-01:** Final town-agnostic brand name & domain.
- **OPD-02:** India DLT-compliant SMS OTP provider (recommended: MSG91).
- **OPD-03:** Map tile provider for MapLibre GL JS (recommended: OSM via MapTiler/Protomaps + Google Maps deep-link for navigation).
- **OPD-04:** Confirm deferring public user reviews to Post-MVP (recommended: Yes).
- **OPD-05:** Payment gateway for Phase 3 subscriptions (recommended: Razorpay + assisted UPI).
- **OPD-06:** Anonymous vs. OTP-gated "Report Issue" (recommended: Anonymous + Turnstile + rate-limit).
- **OPD-07:** Automated EN↔TE translation draft assist for moderators/merchants.
