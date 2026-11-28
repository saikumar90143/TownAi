# ADR-002: Multi-Town Tenancy via Shared Schema (`town_id`) & Path Routing

- **Status:** Accepted
- **Date:** 2026-11-24

## Context
The product launches in Jangaon, Telangana, but must support onboarding additional towns without code changes, separate deployments, or hardcoded town assumptions.

## Decision
1. **Data Isolation Model:** Use a **shared database, shared schema** multi-tenant model where every town-scoped table carries a mandatory `town_id` foreign key (`towns.id`) and composite unique/filter indexes led by `town_id`.
2. **URL & API Routing:**
   - Web canonical URLs: `/{locale}/{town_slug}/...` (e.g., `/en/jangaon/b/{slug}`). Optional subdomain mapping (`jangaon.<domain>`) can rewrite transparently at the CDN/Next.js middleware layer.
   - REST API URLs: `/api/v1/towns/{town_slug}/...` resolved by a shared FastAPI dependency (`get_active_town`).
3. **RBAC Isolation:** `user_roles` binds `town_moderator` and `town_admin` roles to specific `town_id` values.

## Alternatives Considered
1. **Separate Database / Schema per Town:** Rejected. Operational nightmare for Alembic migrations across 20–50+ towns, complicates cross-town analytics and global category taxonomy sharing.
2. **Single-Town Schema Refactor Later:** Rejected. Retrofitting `town_id` into URLs, unique constraints, caches, and RBAC after launch is high-risk and violates core architectural requirements.

## Consequences
- **Positive:** Adding a new town is a zero-downtime data operation; shared global categories and search infrastructure; simple backups and migrations.
- **Negative / Trade-offs:** Risk of accidental cross-town data leakage if a developer omits `town_id` in a query.
- **Mitigation:** Repository methods require `town_id` as an explicit parameter; automated multi-town isolation tests in CI seed 2+ towns and assert zero leakage.
