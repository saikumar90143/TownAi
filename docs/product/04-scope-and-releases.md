# Scope Definition: MVP, Post-MVP & Future

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Purpose:** Define strict release boundaries so the team delivers a fast, trustworthy launch in Jangaon without scope creep, while preserving architectural readiness for monetization and multi-town scale.

---

## 1. Release Strategy Overview

```mermaid
flowchart LR
    P1["MVP (v1.0)<br/>Trustworthy Discovery<br/>Single Launch Town (Jangaon)<br/>Multi-Town Schema Ready"] --> P2["Post-MVP (v1.5 - v2.0)<br/>Monetization & Engagement<br/>Subscriptions, Promotions,<br/>Merchant Analytics, Reviews"]
    P2 --> P3["Future (v3.0+)<br/>Regional Multi-Town Scale<br/>Growth Services, Microsites,<br/>WhatsApp Bot & Mobile PWA+"]
```

---

## 2. Detailed Feature Matrix by Release

| Domain | MVP (v1.0 — Launch) | Post-MVP (v1.5 – v2.0 — Monetize & Retain) | Future (v3.0+ — Scale & Expand) |
| :--- | :--- | :--- | :--- |
| **Multi-Town Platform** | Multi-town database schema, `/{locale}/{town_slug}` routing, town selector UI, Super Admin town CRUD; launch with Jangaon active. | Self-serve onboarding toolkit for Towns #2–#10; town-specific homepage banners, custom domains/subdomains, town-level pricing overrides. | District/state-level rollups, cross-town search ("within 30 km"), regional franchise/partner admin portals. |
| **Localization (i18n)** | Full English (`en`) and Telugu (`te`) UI, bilingual categories, bilingual business fields with fallback, Tenglish synonym dictionary. | Automated EN↔TE translation assist for moderators/merchants; Telugu voice search (Web Speech API). | Additional Indian regional languages (e.g., Hindi, Urdu, Kannada) via existing translation table architecture. |
| **Search & Discovery** | PostgreSQL FTS + `pg_trgm` fuzzy search, autocomplete, 2-level category browse, locality filter, `Open Now` & `Verified` filters, interactive map + `Near Me` PostGIS sort. | Trending searches per town, "Recently Added" & "Popular" carousels, saved searches, smarter ranking combining engagement signals. | AI-assisted natural language conversational search (e.g., *"24 hour medical shop near bus stand"*), semantic/vector hybrid search. |
| **Business Profiles** | Core bilingual profile, verified badge, operating hours + live Open/Closed, address + landmark, map pin, up to 5 photos, one-tap Call / WhatsApp / Directions / Share, "Report Issue". | Richer galleries (up to 20 photos for Pro), active offers/announcements banner, downloadable menu/price-list PDF, FAQ section, verified license/GST badges. | Embedded appointment/table booking links, product/service catalogs, video reels, standalone merchant microsites (`<slug>.townpulse.in`). |
| **Resident Accounts & Engagement** | Zero-login resident discovery; anonymized lead event logging (views, call/WhatsApp/direction taps). | Optional resident login (Phone OTP), saved/bookmarked places, moderated ratings & reviews with helpfulness voting, direct business inquiry form. | Personalized town feed, local community bulletin (civic alerts, blood bank/emergency directory, local events & job board). |
| **Merchant Portal** | Phone OTP login, Add Business form, Claim Business workflow, edit basic listing details, view moderation status. | Merchant Analytics Dashboard (monthly views, calls, WhatsApp & direction taps), self-serve subscription checkout (Razorpay/UPI), offer/promotion manager, renewal notifications. | Multi-branch business management, CRM lead inbox, automated WhatsApp Business catalog sync, ad campaign performance ROI reports. |
| **Monetization** | **Schema & feature-flag hooks ready**; Free listings live; manual "Featured" flag available for pilot testing (labeled `Sponsored`). | Monthly/quarterly paid subscriptions (Verified Pro tier), time-bound Sponsored Promotions (Homepage, Category Top, Search Boost), GST-ready invoicing, automated expiry jobs. | Business Growth Services marketplace (photography packs, microsite setup, festive ad packages), pay-per-lead / sponsored push campaigns. |
| **Moderation & Ops** | Town-scoped Admin Console: listing CRUD, approval/claim/report queues, duplicate warnings, verified badge toggle, immutable audit log. | Bulk CSV/GeoJSON import tool for field onboarding teams, stale-listing automated re-verification reminders (every 90 days), SLA dashboard for moderators. | AI-assisted spam/duplicate detection, field-agent mobile data collection workflow with GPS check-in. |

---

## 3. Explicit Non-Goals for MVP (v1.0)

To protect launch velocity and data quality, the following are **explicitly excluded** from MVP:
1. **Native iOS / Android apps** — Responsive mobile-first web app (with PWA manifest/installability) is sufficient for v1.0.
2. **In-app real-time chat** — Direct Phone Call and WhatsApp (`wa.me`) already match local user behavior with zero friction.
3. **Public user ratings & reviews** — Deferred to Post-MVP to avoid early fake-review manipulation and moderation overload.
4. **Online payment checkout & automated billing** — Deferred to Post-MVP (Phase 3) after supply density and resident traffic are validated in Jangaon.
5. **E-commerce / delivery / transactions** — TownPulse is a discovery and direct-connection platform, not a delivery marketplace.
6. **External search cluster (Elasticsearch/OpenSearch)** — PostgreSQL FTS + `pg_trgm` + PostGIS handles tens of thousands of listings with zero extra infrastructure.

---

## 4. MVP Launch Readiness Gate (Exit Criteria)

MVP (v1.0) is ready for public launch in Jangaon only when:
- All `P0` functional requirements (`FR-001` through `FR-025`) pass automated and manual acceptance tests.
- Multi-town isolation is verified with at least 2 seeded test towns in staging (e.g., `jangaon` and a synthetic `demo-town`) proving zero cross-town data leakage.
- Both `en` and `te` locales pass UI layout, font rendering, and search tests on mobile viewports (360px).
- Initial verified business dataset for Jangaon is onboarded via the Admin Console (no synthetic placeholder businesses in production).
- Security baseline, daily backups, monitoring, and CI/CD pipelines are operational.
