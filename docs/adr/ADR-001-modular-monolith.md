# ADR-001: Adopt a Modular Monolith Backend Architecture

- **Status:** Accepted
- **Date:** 2026-11-24

## Context
We are building a greenfield hyperlocal town discovery platform starting with a lean engineering team. The domain spans towns, identity, categories, business listings, search, engagement, moderation, monetization, and notifications. We must balance fast MVP delivery and low operational overhead against long-term maintainability and scalability across multiple towns.

## Decision
Build the backend as a **Modular Monolith** in Python FastAPI (`backend/app/modules/<domain>`), running alongside an async ARQ background worker from the same codebase, backed by a single PostgreSQL + PostGIS database and Redis instance. Enforce strict internal module boundaries (no cross-module direct ORM/repository access) via CI `import-linter` checks.

## Alternatives Considered
1. **Microservices from Day 1:** Rejected. Introduces distributed transactions, network latency, service discovery, multiple CI/CD pipelines, and high DevOps overhead with zero benefit at launch scale.
2. **Unstructured Monolith (layered by technical type only):** Rejected. Leads to tangled models and makes future domain ownership or module extraction painful.

## Consequences
- **Positive:** Atomic ACID transactions across modules (e.g., approving a listing + writing an audit log); single Docker image & deployment pipeline; simple local debugging; low infrastructure cost.
- **Negative / Trade-offs:** Requires discipline and automated `import-linter` rules to prevent accidental tight coupling between modules.
- **Reversibility:** High. Well-isolated modules (`search`, `engagement`, `notifications`) can be extracted into standalone services later if traffic ever demands independent scaling.
