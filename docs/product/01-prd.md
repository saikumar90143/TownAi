# Product Requirements Document (PRD)

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Working Product Codename:** TownPulse *(placeholder — brand name TBD; see [Open Product Decisions](#10-assumptions--open-product-decisions))*  
**Initial Launch Market:** Jangaon, Telangana, India *(configured as a data-driven town tenant, never hardcoded)*  
**Supported Languages (Launch):** English (`en`), Telugu (`te`)  
**Platform:** Responsive, mobile-first web application  

---

## 1. Executive Summary

Residents in Tier-3 and Tier-4 Indian towns—beginning with Jangaon, Telangana—struggle to find accurate, up-to-date, and trustworthy local information. Existing global maps and national directories frequently suffer from stale phone numbers, missing small businesses, poor Telugu-language search, unverified addresses, and high listing fees that exclude neighborhood shops and independent service providers.

**TownPulse** is an independent, hyperlocal town discovery platform built from day one on a **multi-town architecture**. It serves as a single, fast, mobile-first destination where residents can search naturally in English or Telugu, browse structured local categories (shops, restaurants, hospitals, services, educational institutions, utilities, and civic places), view verified business profiles on interactive maps, and contact businesses directly via phone, WhatsApp, or turn-by-turn directions.

For local merchants, TownPulse offers **free base listings** to maximize coverage and adoption, paired with transparent **monthly subscriptions**, **sponsored promotions**, and future **business growth services** to build a sustainable, high-margin local revenue engine.

---

## 2. Problem Statement

### 2.1 Resident Pain Points
- **Fragmented discovery:** Residents rely on word-of-mouth, WhatsApp forwards, outdated pamphlets, or incomplete map pins to find local services (e.g., an electrician, diagnostic lab, or coaching center).
- **Language friction:** Many residents search or read more comfortably in Telugu or Telugu-transliterated English ("Tenglish", e.g., *"mandula shop"*, *"davakhana"*), which generic directories handle poorly.
- **Unreliable contact data:** Phone numbers are frequently disconnected, timings are inaccurate, and landmark-based local addresses are missing.
- **Heavy mobile experiences:** Many web directories are slow on mid-range Android phones and inconsistent 4G mobile networks.

### 2.2 Local Business Pain Points
- **Low digital visibility:** Micro and small businesses lack websites and do not know how to maintain online listings.
- **High customer acquisition cost:** National aggregator platforms charge steep commissions or opaque lead fees that do not fit Tier-3/4 unit economics.
- **No self-serve local promotion:** Merchants lack an affordable, localized way to announce festive offers, new clinics, or seasonal admissions directly to residents of their town.

---

## 3. Product Vision & Strategic Principles

### 3.1 Vision
> Become the most trusted, fastest, and most complete digital utility for everyday local discovery in Indian towns—starting with Jangaon and replicating cleanly across neighboring towns and districts.

### 3.2 Guiding Principles
1. **Multi-Town by Design:** Every entity, URL, search index, pricing tier, and admin role is town-scoped. Launching a second town is a configuration and data-onboarding task, not a code change.
2. **Mobile-First & Low-Bandwidth Friendly:** Designed primarily for 360px–412px Android screens on variable 4G networks, prioritizing fast First Contentful Paint and minimal payload size.
3. **Bilingual First-Class Experience:** English and Telugu are equal citizens—UI chrome, category taxonomy, business names/descriptions, and search queries all support bilingual discovery.
4. **Trust & Data Freshness Over Volume:** Verified badges, clear "last updated" timestamps, landmark-aware addresses, and lightweight user error reporting keep data trustworthy.
5. **Direct Connection, Zero Friction:** Residents can call, WhatsApp, or open map directions in one tap without mandatory account creation.
6. **Pragmatic Simplicity:** Modular monolith architecture that minimizes operational overhead while preserving clean domain boundaries for future scale.

---

## 4. Target Market & Launch Strategy

### 4.1 Initial Market: Jangaon, Telangana
- Jangaon is a district headquarters town in Telangana with a mix of retail markets, healthcare clinics/hospitals, educational institutions, agricultural/hardware suppliers, eateries, and local trades.
- **Data Integrity Rule:** No unverified business names, phone numbers, or addresses will be invented during planning or development. Production launch data will be collected via verified field onboarding, merchant self-registration, and public/official sources with explicit verification workflows.

### 4.2 Multi-Town Expansion Model
- Towns are represented as first-class records in the platform (`towns` module) with geographic boundaries, default languages, local currency/timezone, and town-level moderators.
- Post-MVP expansion can onboard adjacent towns (e.g., other Telangana district/mandal towns) under the same deployment, sharing core taxonomy while allowing town-specific promotions, pricing, and featured categories.

---

## 5. Business Model & Monetization

| Revenue Stream | Target Release | Description | Pricing Model (Indicative — TBD) |
| :--- | :--- | :--- | :--- |
| **Free Business Listings** | MVP | Core profile: name (EN/TE), category, address + landmark, map pin, phone/WhatsApp, operating hours, basic photos. | ₹0 forever |
| **Monthly Business Subscriptions** | Post-MVP (Phase 3) | Verified Pro badge, priority placement in category/search, richer media gallery, offer/announcement banners, lead analytics dashboard (calls, WhatsApp clicks, map taps). | Tiered monthly/quarterly INR plans (town-configurable) |
| **Sponsored Promotions** | Post-MVP (Phase 3) | Time-bound featured cards on town homepage, category top-slots, and search sponsored results (clearly labeled `Sponsored` / `ప్రాయోజిత`). | Weekly/monthly slot pricing or fixed campaign packages |
| **Business Growth Services** | Future (Phase 4+) | Done-for-you digital storefront microsites, WhatsApp catalog setup, local festive campaign management, photography/onboarding packs. | One-time setup + recurring retainer |

---

## 6. Core Product Capabilities (Overview)

1. **Natural & Bilingual Search:** Instant search across business names, categories, tags, services, and localities in English, Telugu script, and common transliterations, with typo tolerance and proximity sorting.
2. **Structured Category Browsing:** Hierarchical category and subcategory directory (e.g., Healthcare -> Hospitals, Clinics, Pharmacies, Diagnostics) with clear icons and counts per town.
3. **Rich Business Profiles:** Bilingual name & summary, verification badge, open/closed status based on IST operating hours, landmark-based address, interactive map pin, photo gallery, and one-tap Call / WhatsApp / Directions / Share actions.
4. **Interactive Map Discovery:** Browse businesses on a town map, filter by category, view cluster pins, and sort by "Near Me" (with browser geolocation permission).
5. **Merchant Self-Service & Claiming:** Local business owners can submit a new listing or claim an existing listing via phone OTP + verification workflow, then manage hours, contacts, photos, and offers.
6. **Town Admin & Moderation Console:** Town-scoped moderation queue for approving new listings, verifying business claims, resolving user-reported inaccuracies, and managing town banners/promotions.
7. **Monetization & Lead Analytics:** Track anonymized resident intent signals (profile views, call taps, WhatsApp taps, direction taps) to demonstrate clear ROI to subscribing merchants.

---

## 7. Success Metrics & KPIs

### 7.1 North Star Metric
- **Weekly Engaged Local Actions (WELA):** Count of unique resident-initiated high-intent actions (Call tap, WhatsApp tap, Directions tap) per town per week.

### 7.2 Product & Growth KPIs (First 90 Days Post-Launch in Initial Town)
| Category | Metric | Target (Initial Town — Indicative) |
| :--- | :--- | :--- |
| **Supply** | Verified active business listings | 300+ at launch; 750+ by Day 90 |
| **Supply** | Listings with complete bilingual (EN + TE) info | ≥ 70% of active listings |
| **Demand** | Monthly Active Users (MAU) | 5,000+ by Day 90 |
| **Engagement** | Search-to-action conversion rate (Call/WhatsApp/Directions) | ≥ 25% of detail page visits |
| **Data Quality** | Listing accuracy (verified or updated within 90 days) | ≥ 90% |
| **Performance** | Mobile Largest Contentful Paint (LCP) on 4G | < 2.5 seconds |
| **Monetization (Post-MVP)** | Free-to-paid merchant conversion rate | ≥ 5% of claimed listings |

---

## 8. Constraints & Compliance

- **Architecture Constraint:** Modular monolith backend (Python FastAPI) + Next.js (TypeScript) frontend + PostgreSQL/PostGIS + Redis + SQLAlchemy/Alembic + Docker + GitHub Actions.
- **No Single-Town Hardcoding:** Town identity, coordinates, default locale, and branding overrides must come from database/configuration.
- **Regulatory Compliance (India):** Must align with India's Digital Personal Data Protection (DPDP) Act, 2023 (consent for personal data/location, data minimization, deletion requests) and IT Rules (grievance/takedown handling for disputed listings).
- **Advertising Transparency:** Sponsored listings and promoted placements must be visually labeled as sponsored in both English and Telugu.

---

## 9. Risks & Mitigations

| Risk | Impact | Likelihood | Mitigation |
| :--- | :--- | :--- | :--- |
| **Cold-start supply gap** (empty categories at launch) | High | High | Seed initial town via structured field onboarding prior to public launch; hide empty subcategories or show graceful empty states. |
| **Stale business data** (closed shops, changed numbers) | High | Medium | Display `Last Verified` date; add one-tap "Report an issue" on every profile; periodic merchant OTP re-confirmation reminders. |
| **Telugu search mismatch** (users typing Tenglish or phonetic variants) | Medium | High | Support English, Telugu Unicode, and curated synonym/transliteration aliases in search indexing (see [ADR-003](../adr/ADR-003-bilingual-i18n-and-search.md)). |
| **Fake or duplicate listings / spam** | Medium | Medium | Mandatory moderation approval before public publication; phone OTP verification; duplicate detection on phone number + proximity. |
| **Map & SMS cost escalation** | Medium | Medium | Use OpenStreetMap/MapLibre GL JS for map rendering (zero per-load Google Maps fee); rate-limit OTP SMS and use WhatsApp/SMS fallback. |

---

## 10. Assumptions & Open Product Decisions

### 10.1 Key Assumptions
- **A-01:** Most target residents access the platform via Android smartphones using Chrome on mobile data (4G/5G).
- **A-02:** WhatsApp and direct phone calls are the primary conversion channels for local businesses in Jangaon and similar towns, ahead of in-app chat.
- **A-03:** Initial business catalog seeding for Jangaon will be performed by an operations/field team using the Admin/Moderation portal before public marketing begins.
- **A-04:** Residents should be able to browse, search, and contact businesses **without** creating an account; authentication is required only for merchants, admins, and (post-MVP) reviewers/bookmarking.
- **A-05:** Indian Rupee (`INR`) and Indian Standard Time (`Asia/Kolkata`) are the default currency and timezone for initial towns, though stored per town in configuration.

### 10.2 Unresolved Product Decisions (Require Stakeholder Sign-Off)
| ID | Decision Topic | Options | Recommended Default |
| :--- | :--- | :--- | :--- |
| **OPD-01** | **Official Product Brand Name & Domain** | Town-agnostic brand (e.g., *TownPulse*, *ManaTown*, etc.) vs. Jangaon-specific brand | Town-agnostic brand with town subdomains/paths (`/<locale>/<town_slug>`) to support multi-town expansion seamlessly. |
| **OPD-02** | **OTP & Messaging Provider** | MSG91 / Twilio / AWS SNS / Meta WhatsApp Cloud API | MSG91 (strong India DLT compliance for SMS OTP) + WhatsApp click-to-chat (`wa.me`) links at MVP (zero API cost). |
| **OPD-03** | **Map Tile & Geocoding Provider** | OpenStreetMap + MapLibre (Protomaps/MapTiler) vs. Google Maps Platform | MapLibre GL JS + OpenStreetMap tiles for display; deep-link to Google Maps app (`maps.google.com/?q=lat,lng`) for turn-by-turn navigation. |
| **OPD-04** | **User Reviews in MVP vs. Post-MVP** | Include reviews at MVP vs. defer to Post-MVP | Defer to Post-MVP to prevent fake-review spam and moderation bottleneck during launch; focus MVP on verified accuracy. |
| **OPD-05** | **Payment Gateway for Subscriptions** | Razorpay vs. Cashfree vs. Manual/UPI offline invoicing first | Manual/UPI assisted onboarding in early Phase 3, paired with Razorpay Subscriptions (UPI AutoPay + Cards) for self-serve. |
| **OPD-06** | **Guest vs. Authenticated "Report Issue"** | Allow anonymous issue reports (with rate limit/CAPTCHA) vs. require OTP | Allow anonymous issue reports with rate-limiting + Turnstile/CAPTCHA to reduce friction for data hygiene. |
| **OPD-07** | **Bilingual Content Authoring** | Manual bilingual entry vs. automated EN↔TE translation draft with human review | Automated translation draft assist for admins/merchants with mandatory human review before publishing. |

---

## Related Documents
- [Personas & User Journeys](./02-personas-and-journeys.md)
- [Functional & Non-Functional Requirements](./03-requirements.md)
- [MVP, Post-MVP & Future Scope](./04-scope-and-releases.md)
- [High-Level Design (HLD)](../architecture/01-hld.md)


---

## Addendum — Implemented Capabilities (Onboarding, Discoverability & Category Sponsored Priority)

- **4-Step Business Onboarding Wizard**: Replaces single-page form with Identity → Interactive Map Location & Service Coverage → Structured Discoverability (Services, Specialties, Multilingual Keywords/Tags) → Business Presence & Dynamic Category Attributes, with automatic draft saving and resumption.
- **Category-Based Sponsored Search Priority**: Independent Top-5 sponsored positions (`1–5`) per town and category (plus optional subcategory precedence and opt-in parent fallback). Paid subscriptions provide eligibility only; admin-approved active placements with confirmed payment/entitlement and DB-enforced overlap prevention are required. Sponsored results are visibly labeled (`Sponsored`) and separated above organic results without ever bypassing customer hard filters.
- **Analytics Attribution**: Tracks `sponsored_impression`, `sponsored_click`, `search_impression`, `profile_view`, and contact actions (`call_click`, `whatsapp_click`, `website_click`, `directions_click`) for both merchant and admin dashboards.
