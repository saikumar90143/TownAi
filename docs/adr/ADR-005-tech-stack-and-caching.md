# ADR-005: Core Technology Stack & Caching Architecture

- **Status:** Accepted
- **Date:** 2026-11-24

## Context
The platform requires fast mobile-first SEO-friendly pages, strong TypeScript/Python type safety, rich geospatial and relational querying, low-latency reads, and containerized CI/CD portability.

## Decision
Adopt the following core stack:
- **Frontend:** Next.js (App Router, TypeScript, Tailwind CSS) for SSR/ISR SEO (`LocalBusiness` JSON-LD, Open Graph), mobile-first UI, and shared component library across Resident, Merchant, and Admin surfaces.
- **Backend:** Python 3.12+ with FastAPI, Pydantic v2, SQLAlchemy 2.0 (async via `asyncpg`), GeoAlchemy2, and Alembic.
- **Data & Cache:** PostgreSQL 16 + PostGIS 3.4 as primary datastore; Redis 7 for read-through caching, sliding-window rate limiting, OTP storage, and ARQ async background jobs.
- **DevOps:** Docker / Docker Compose for local parity and deployment portability; GitHub Actions for CI/CD.

## Alternatives Considered
1. **Next.js full-stack (API routes + Prisma) without Python backend:** Rejected per technical direction and because Python/FastAPI + SQLAlchemy/GeoAlchemy2 provides superior ecosystem support for geospatial, data processing, and future AI/NLP search capabilities.
2. **Celery + RabbitMQ for background jobs:** Rejected. Over-engineered for MVP; ARQ runs natively on asyncio + the existing Redis instance with minimal operational overhead.

## Consequences
- **Positive:** Strong end-to-end type safety (Pydantic -> OpenAPI -> TypeScript); fast SSR/ISR on mobile 4G; minimal infrastructure footprint (only 2 stateful services: Postgres + Redis).
- **Negative / Trade-offs:** Two languages (TypeScript + Python) in the monorepo; mitigated by automated OpenAPI contract generation and unified Docker Compose dev workflow.
