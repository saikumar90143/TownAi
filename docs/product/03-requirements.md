# Functional & Non-Functional Requirements

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Priority Legend:** `P0` = MVP Must-Have | `P1` = Post-MVP | `P2` = Future

---

## 1. Functional Requirements (FR)

### 1.1 Multi-Town & Localization
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| **FR-001** | The platform shall support multiple independent towns from a single deployment, each identified by a unique URL-safe `slug` (e.g., `jangaon`) and geographic boundary. | P0 |
| **FR-002** | Users shall be able to switch between active towns via a town selector; all search results, category counts, maps, and featured content shall be strictly scoped to the selected town. | P0 |
| **FR-003** | The platform shall support English (`en`) and Telugu (`te`) for all UI chrome, navigation, category labels, and business content, with seamless locale switching that preserves the current page context. | P0 |
| **FR-004** | When a Telugu translation is unavailable for a specific business field, the system shall gracefully fall back to English (and vice versa) without displaying blank labels. | P0 |
| **FR-005** | Town metadata (name in EN/TE, district, state, center coordinates, bounding polygon, default locale, active status, feature flags) shall be configurable by Super Admins via the admin interface without code deployment. | P0 |

### 1.2 Discovery, Search & Browse
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| **FR-006** | Users shall be able to search naturally across business names, descriptions, categories, tags, services, and locality names in English, Telugu Unicode, and common transliterated terms (e.g., Tenglish aliases). | P0 |
| **FR-007** | Search shall provide real-time autocomplete suggestions (matching categories and businesses) within the active town. | P0 |
| **FR-008** | Search shall tolerate minor spelling mistakes (fuzzy/trigram matching) and rank results by relevance, verification status, proximity (when location is granted), and active sponsored boost (clearly labeled). | P0 |
| **FR-009** | Users shall be able to browse a 2-level category hierarchy (Category -> Subcategory) displaying live counts of active businesses in the selected town. | P0 |
| **FR-010** | Users shall be able to filter search and category listings by: `Open Now`, `Verified Only`, `Locality/Area`, `Subcategory`, and sort by `Relevance`, `Nearest First` (if geolocation granted), or `Recently Updated`. | P0 |
| **FR-011** | Users shall be able to view listings on an interactive map with marker clustering, tap a marker to preview a business summary card, and filter map results by category. | P0 |

### 1.3 Business Profiles & Direct Contact
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| **FR-012** | Each business profile shall display: bilingual name, category/subcategories, verification badge, short description, full address with local landmark, locality, interactive map pin, weekly operating hours with live `Open Now` / `Closes at HH:MM` indicator (computed in town timezone), primary/secondary phone numbers, optional WhatsApp number, website/social links, and photo gallery. | P0 |
| **FR-013** | Users shall be able to initiate one-tap **Call** (`tel:`), **WhatsApp** (`https://wa.me/...` with pre-filled context), **Directions** (deep-link to Google Maps / Apple Maps coordinates), and **Share** (Web Share API / copy link) without logging in. | P0 |
| **FR-014** | The platform shall log anonymized engagement events (`profile_view`, `call_click`, `whatsapp_click`, `directions_click`, `share_click`) per business for merchant analytics. | P0 |
| **FR-015** | Users shall be able to report inaccurate business information (wrong phone, closed, wrong pin, duplicate, other) via a lightweight form on the business profile. | P0 |

### 1.4 Merchant Self-Service & Claiming
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| **FR-016** | Business owners shall be able to authenticate using their Indian mobile number via SMS OTP. | P0 |
| **FR-017** | Authenticated merchants shall be able to submit a new business listing using a mobile-friendly multi-step form (including interactive map pin placement and photo upload). | P0 |
| **FR-018** | Authenticated merchants shall be able to submit a **Claim Request** for an existing unclaimed listing, providing ownership proof (phone match or uploaded shop-board/registration photo). | P0 |
| **FR-019** | Verified business owners shall be able to edit their listing's hours, phone numbers, description, and photos; sensitive changes (name, category, coordinates, primary phone) shall trigger re-moderation or audit logging. | P0 |
| **FR-020** | Verified merchants shall have a dashboard displaying listing status and monthly engagement metrics (views, calls, WhatsApp taps, direction taps). | P1 |

### 1.5 Moderation & Town Administration
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| **FR-021** | Town Moderators shall be able to create, edit, verify, suspend, or archive business listings strictly within their assigned town(s). | P0 |
| **FR-022** | Town Moderators shall have a unified Moderation Queue for: (a) new merchant submissions, (b) business claim requests, and (c) user-submitted issue reports, with approve/reject/request-changes actions and mandatory rejection reasons. | P0 |
| **FR-023** | The system shall warn moderators of potential duplicate listings based on matching normalized phone numbers or name similarity within 200 meters in the same town. | P0 |
| **FR-024** | All moderation and administrative state changes shall be recorded in an immutable audit log (actor, timestamp, entity, before/after state, reason). | P0 |
| **FR-025** | Super Admins shall be able to manage global categories, subcategories, search synonyms (EN/TE), towns, and role assignments. | P0 |

### 1.6 Monetization, Reviews & Growth (Post-MVP / Future)
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| **FR-026** | Super Admins shall be able to configure subscription plans (features, duration, INR price) with optional town-level price overrides. | P1 |
| **FR-027** | Verified merchants shall be able to purchase/renew monthly subscriptions via integrated payment gateway (Razorpay/UPI) or admin-recorded offline UPI payment, unlocking Pro badges, offers/announcements, and priority visibility. | P1 |
| **FR-028** | Town Admins and subscribing merchants shall be able to schedule time-bound **Sponsored Promotions** (Homepage Featured, Category Top Slot, Search Boost) with clear `Sponsored` / `ప్రాయోజిత` disclosure badges. | P1 |
| **FR-029** | Authenticated residents shall be able to save/bookmark favorite businesses and submit moderated ratings and reviews. | P1 |
| **FR-030** | Platform shall support merchant growth add-ons (standalone micro-website slugs, WhatsApp product catalog links, and direct inquiry forms). | P2 |

---

## 2. Non-Functional Requirements (NFR)

### 2.1 Performance & Responsiveness
| ID | Category | Target / Requirement |
| :--- | :--- | :--- |
| **NFR-001** | **Web Vitals (Mobile 4G)** | LCP < 2.5s, INP < 200ms, CLS < 0.1 on mid-tier Android devices over simulated 4G. |
| **NFR-002** | **API Latency** | p95 response time < 200ms for cached reads (town home, category list, business detail); < 400ms for PostGIS + FTS search queries. |
| **NFR-003** | **Payload Budget** | Initial mobile page JS bundle < 180 KB gzipped; all uploaded business images automatically resized and served as WebP/AVIF via CDN. |

### 2.2 Scalability & Multi-Town Readiness
| ID | Category | Target / Requirement |
| :--- | :--- | :--- |
| **NFR-004** | **Data Scale** | Support at least 50 towns, 100,000+ business listings, and 500,000+ monthly active users on a single modular monolith deployment with horizontal API replicas and read-replica readiness. |
| **NFR-005** | **Tenant Isolation** | All town-scoped queries must enforce `town_id` filtering at the repository/service layer; town moderators cannot access or mutate records outside their assigned `town_id`s. |

### 2.3 Availability, Reliability & Observability
| ID | Category | Target / Requirement |
| :--- | :--- | :--- |
| **NFR-006** | **Availability** | ≥ 99.5% uptime during MVP; ≥ 99.9% post-MVP. |
| **NFR-007** | **Backups & Recovery** | Automated daily PostgreSQL backups with 30-day retention; RPO ≤ 24 hours (MVP) / ≤ 1 hour (Post-MVP via WAL archiving); RTO ≤ 4 hours. |
| **NFR-008** | **Observability** | Structured JSON logging with correlation/request IDs, health check endpoints (`/health/live`, `/health/ready`), Prometheus-compatible metrics, and error tracking (e.g., Sentry). |

### 2.4 Usability, Accessibility & SEO
| ID | Category | Target / Requirement |
| :--- | :--- | :--- |
| **NFR-009** | **Accessibility** | WCAG 2.1 Level AA compliance: minimum 4.5:1 text contrast, 44x44px touch targets, semantic HTML, keyboard navigation, and proper `lang="te"` / `lang="en"` attributes for screen readers and Telugu font rendering (Noto Sans Telugu). |
| **NFR-010** | **SEO & Shareability** | Server-Side Rendering (SSR) / ISR via Next.js App Router; clean localized URLs; dynamic `hreflang` tags (`en`, `te`); Schema.org `LocalBusiness` JSON-LD structured data; Open Graph meta tags for rich WhatsApp link previews. |

### 2.5 Security, Privacy & Maintainability
| ID | Category | Target / Requirement |
| :--- | :--- | :--- |
| **NFR-011** | **Security** | HTTPS/TLS 1.2+ enforced everywhere; OWASP Top 10 protections; strict RBAC; OTP rate limiting; signed URLs or private buckets for verification documents (detailed in [Security Requirements](../standards/02-security-requirements.md)). |
| **NFR-012** | **Maintainability** | Strict separation between domain modules inside the FastAPI monolith; automated linting (`ruff`, `mypy`, `eslint`, `tsc`), DB migrations exclusively via Alembic, and CI quality gates via GitHub Actions. |
