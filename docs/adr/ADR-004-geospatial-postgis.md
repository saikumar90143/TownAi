# ADR-004: PostGIS Spatial Engine & MapLibre/OpenStreetMap Display Strategy

- **Status:** Proposed *(aligns with OPD-03 — pending final map tile vendor selection)*
- **Date:** 2026-11-24

## Context
Residents need interactive town maps, marker clustering, "Near Me" distance sorting, and turn-by-turn navigation to local businesses. Google Maps JavaScript API incurs per-map-load costs that can escalate rapidly in a free consumer discovery app.

## Decision
1. **Backend Spatial Engine:** Use **PostgreSQL + PostGIS (`GEOGRAPHY(Point, 4326)`)** via GeoAlchemy2 for all geospatial storage, `ST_DWithin` radius queries, bounding-box map viewport queries, and `ST_Distance` calculations.
2. **Frontend Map Rendering:** Use **MapLibre GL JS** (open-source WebGL map renderer) backed by OpenStreetMap vector tiles (via MapTiler free/low-cost tier or self-hosted Protomaps on S3/CDN) behind a thin frontend `MapProvider` wrapper.
3. **Turn-by-Turn Navigation:** Deep-link the "Directions" button directly to native maps (`https://www.google.com/maps/dir/?api=1&destination={lat},{lng}`), which is free and familiar to Indian Android users.

## Alternatives Considered
1. **Google Maps JS SDK for all map views:** Rejected as default due to recurring per-load billing risk for free consumer traffic; remains a swappable option if tile detail in a specific town is insufficient.
2. **Plain `lat`/`lng` float columns with Haversine SQL:** Rejected. Cannot use spatial GiST indexes effectively for bounding boxes or town polygon containment checks.

## Consequences
- **Positive:** Predictable, near-zero mapping costs; accurate meter-based spatial indexing; crisp vector maps on mobile.
- **Negative / Trade-offs:** OpenStreetMap street/POI detail in some Tier-3/4 Indian towns can be sparser than Google Maps. Mitigated by displaying prominent local landmarks in business profiles and deep-linking Directions to Google Maps.
