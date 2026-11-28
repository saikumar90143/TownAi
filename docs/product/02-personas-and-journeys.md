# Personas & User Journeys

**Document Status:** Draft (Phase 0 — Discovery & Planning)  
**Related PRD:** [01-prd.md](./01-prd.md)

---

## 1. User Personas

### Persona 1: Everyday Resident ("Ramesh")
- **Role:** Local resident / salaried employee / parent in a Tier-3 town (e.g., Jangaon).
- **Demographics:** Age 28–50, uses a mid-range Android phone, comfortable in Telugu and basic English.
- **Goals:** Quickly find a reliable local service (e.g., pediatrician, AC repair, hardware store, tiffin center), verify if it is open right now, and call or WhatsApp immediately.
- **Frustrations:** Outdated phone numbers on Google, confusing English-only categories, slow websites filled with pop-up ads.
- **Usage Pattern:** Sporadic high-intent visits (2–5 times/week), often triggered by an urgent need; expects zero login friction.

### Persona 2: Student / Newcomer ("Ananya")
- **Role:** College student or newly relocated resident/employee.
- **Demographics:** Age 18–26, smartphone-native, uses English and Tenglish searches, relies heavily on maps and landmarks.
- **Goals:** Discover hostels, coaching centers, cafes, libraries, gyms, and clinics near her locality; get accurate map directions.
- **Frustrations:** Directions that rely on local verbal landmarks she doesn't know; lack of photos or clear timings.
- **Usage Pattern:** Explores via category browsing and map view; shares business profile links with friends on WhatsApp.

### Persona 3: Local Business Owner ("Srinivas")
- **Role:** Proprietor of a local shop, clinic, restaurant, or service business.
- **Demographics:** Age 30–55, uses WhatsApp Business daily, limited familiarity with complex SaaS dashboards.
- **Goals:** Be easily found by town residents, keep phone number/timings accurate, showcase photos/offers, and get more calls/footfall at an affordable monthly cost.
- **Frustrations:** Complex onboarding forms, expensive national directories, unable to update holiday hours or festive offers easily.
- **Usage Pattern:** Claims listing once via phone OTP, updates profile occasionally from mobile, checks call/WhatsApp lead counts monthly, subscribes to promotions during peak seasons.

### Persona 4: Town Moderator / Operations Admin ("Kavitha")
- **Role:** Town-level operations coordinator responsible for data quality and merchant onboarding in one or more assigned towns.
- **Demographics:** Desktop + mobile user, fluent in English and Telugu.
- **Goals:** Rapidly onboard verified local businesses, review merchant claim requests, resolve user-reported data issues, and manage sponsored placements for her town.
- **Frustrations:** Duplicate listings, unverified submissions without coordinates, lack of bulk or structured review queues.
- **Usage Pattern:** Daily desktop usage via the Admin Console.

### Persona 5: Platform Super Admin ("Platform Owner")
- **Role:** Product/operations lead managing the multi-town platform.
- **Goals:** Onboard new towns, configure global category taxonomy, manage town admins, define subscription plans, and monitor platform-wide health and revenue KPIs.

---

## 2. Core User Journeys

### Journey 1: Resident Discovers & Contacts a Local Business (MVP Core)

```mermaid
flowchart LR
    A["Land on Town Home<br/>(/en/jangaon or /te/jangaon)"] --> B{"How does user<br/>discover?"}
    B -->|Search| C["Type query in EN/TE/Tenglish<br/>(autocomplete + typo tolerance)"]
    B -->|Browse| D["Select Category / Subcategory"]
    B -->|Explore| E["Open Map View / Near Me"]
    C --> F["View Results List<br/>(Open Now, Distance, Verified)"]
    D --> F
    E --> F
    F --> G["Open Business Detail Page<br/>(Photos, Hours, Landmark, Map)"]
    G --> H{"Take Direct Action"}
    H -->|Call| I["Tap Call (tel:) + Log Lead Event"]
    H -->|WhatsApp| J["Tap WhatsApp (wa.me) + Log Lead Event"]
    H -->|Directions| K["Open Maps Deep-Link + Log Lead Event"]
    H -->|Share| L["Share Link via Web Share / WhatsApp"]
```

**Key Experience Requirements:**
- Language toggle (`EN | తెలుగు`) is always visible in the header and persists across navigation.
- Zero login wall from landing to direct contact.
- If a resident lands on `/` without a town selected, the platform detects or prompts for town selection (defaulting to the single active town when only one town is live, while keeping the town selector accessible).

---

### Journey 2: Business Owner Submits or Claims a Listing (MVP)

```mermaid
flowchart TD
    A["Merchant taps 'Add / Claim Business'"] --> B["Sign in via Mobile Number + OTP"]
    B --> C{"Business already<br/>listed in town?"}
    C -->|Yes| D["Search & select existing listing"]
    D --> E["Submit Claim Request<br/>(Role, proof photo/doc or phone match)"]
    C -->|No| F["Fill guided mobile form<br/>(Name EN/TE, Category, Phone, Hours, Map Pin)"]
    E --> G["Status: Pending Verification"]
    F --> H["Status: Pending Moderation"]
    G --> I["Town Moderator reviews & verifies"]
    H --> I
    I -->|Approved| J["Listing Live / Ownership Granted<br/>(Merchant notified via SMS/WhatsApp)"]
    I -->|Changes Needed| K["Moderator sends feedback<br/>Merchant edits & resubmits"]
```

---

### Journey 3: Town Moderator Reviews Queue & Maintains Quality (MVP)

```mermaid
sequenceDiagram
    actor Mod as Town Moderator
    participant AdminUI as Admin Console
    participant API as FastAPI Backend
    participant DB as PostgreSQL

    Mod->>AdminUI: Open Town Moderation Queue
    AdminUI->>API: GET /api/v1/towns/{slug}/moderation/queue
    API->>DB: Fetch pending listings, claims, and user reports
    DB-->>API: Queue items (scoped to moderator's town)
    API-->>AdminUI: Render prioritized queue
    Mod->>AdminUI: Inspect business details, map pin & duplicate check
    Mod->>AdminUI: Approve (with Verified badge) or Reject (with reason)
    AdminUI->>API: POST /api/v1/towns/{slug}/moderation/items/{id}/decision
    API->>DB: Update status + write Audit Log entry
    API-->>AdminUI: Confirmation + next queue item
```

---

### Journey 4: Merchant Upgrades to Subscription / Sponsored Promotion (Post-MVP)

```mermaid
flowchart LR
    A["Verified Merchant opens Dashboard"] --> B["Views Monthly Lead Metrics<br/>(Views, Calls, WhatsApp, Directions)"]
    B --> C["Selects Pro Subscription or<br/>Sponsored Placement Slot"]
    C --> D["Reviews Town-Specific INR Pricing<br/>& Placement Preview"]
    D --> E["Completes Payment<br/>(UPI / Razorpay or Assisted Invoice)"]
    E --> F["Webhook activates Subscription / Campaign"]
    F --> G["Pro Badge & Sponsored Slot Live<br/>(Clearly labeled 'Sponsored')"]
```

---

### Journey 5: Resident Reports Inaccurate Listing Data (MVP)

1. Resident notices a wrong phone number, closed shop, or misplaced map pin on a business profile.
2. Taps **"Report an issue"** (`సమస్యను నివేదించండి`).
3. Selects issue type (`Wrong Phone`, `Permanently Closed`, `Wrong Location`, `Incorrect Hours`, `Duplicate`, `Other`) and optional note.
4. Submits without needing an account (protected by rate-limiting + bot check).
5. Report enters the Town Moderator's queue linked to the business ID; moderator verifies and updates/archives the listing.

---

## 3. Journey-to-Capability Traceability

| Journey | Primary Personas | Release Phase | Key Modules Involved |
| :--- | :--- | :--- | :--- |
| J1: Discover & Contact Business | Resident, Student/Newcomer | MVP | `towns`, `catalog`, `listings`, `search`, `engagement` |
| J2: Submit / Claim Business | Business Owner, Town Moderator | MVP | `identity`, `listings`, `moderation`, `notifications` |
| J3: Moderate & Verify Data | Town Moderator | MVP | `moderation`, `listings`, `towns`, `identity` |
| J4: Subscribe & Promote | Business Owner, Super Admin | Post-MVP | `monetization`, `engagement`, `search`, `notifications` |
| J5: Report Inaccurate Info | Resident, Town Moderator | MVP | `moderation`, `listings` |
