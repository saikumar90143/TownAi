# ADR-003: English/Telugu Localization & PostgreSQL FTS + Trigram Search

- **Status:** Accepted
- **Date:** 2026-11-24

## Context
Residents in Jangaon and Telangana search in English, Telugu Unicode (`తెలుగు`), and Romanized Telugu ("Tenglish", e.g., *"mandula shop"*, *"davakhana"*). The platform must support bilingual UI and content, plus typo-tolerant natural search, without introducing unnecessary infrastructure complexity at MVP.

## Decision
1. **UI Localization:** Use `next-intl` in Next.js App Router with locale prefixes (`/en/...`, `/te/...`) and `Noto Sans Telugu` web font.
2. **Database Content Localization:** Use dedicated `*_translations` child tables (`business_translations`, `category_translations`, `town_translations`, `locality_translations`) keyed by `(entity_id, locale)` with automatic fallback to `en`.
3. **Search Engine (MVP & Early Post-MVP):** Use **PostgreSQL Full-Text Search (`tsvector` with `'simple'` dictionary for script-agnostic EN + TE tokenization) + `pg_trgm` trigram similarity + curated `search_synonyms` table** for Tenglish/colloquial expansion, combined with PostGIS spatial ranking.

## Alternatives Considered
1. **Inline `_en` and `_te` columns on every table:** Rejected. Adding a third language (e.g., Hindi/Urdu) later would require invasive schema migrations across every table.
2. **Elasticsearch / OpenSearch / Meilisearch at MVP:** Rejected. Adds another stateful cluster to host, sync, and monitor when PostgreSQL easily handles 100k+ listings with sub-100ms GIN index queries.

## Consequences
- **Positive:** Zero search-index synchronization lag (transactional updates in PostgreSQL); adding new Indian languages requires zero DDL changes; handles English, Telugu Unicode, typos, and Tenglish colloquialisms cleanly.
- **Negative / Trade-offs:** `'simple'` FTS does not perform Telugu morphological stemming; mitigated via `pg_trgm` substring/fuzzy similarity and curated `search_synonyms`.
- **Reversibility:** High. All search logic is encapsulated in the `search` module; an external engine (e.g., Meilisearch/OpenSearch) can be plugged in behind `search.service` if scale ever exceeds PostgreSQL capacity.
