# Trust Indicators & Verification Policy

**Document Status:** Implemented (Phase 8)  
**Purpose:** Define how every public trust signal on TownPulse is earned, moderated, and displayed—ensuring resident safety and honest representation.

---

## 1. Non-Endorsement Rule (Healthcare & Professional Services)

> **Policy:** TownPulse **never** claims medical accreditation, clinical quality, legal licensing, or professional certification unless an explicit, auditable credential check has been completed and documented.  
> The public **Verified** (`ధృవీకరించబడింది`) badge strictly signifies **Listing & Contact Verification** (confirmed existence, location, and contact ownership), never clinical or professional quality endorsement.

---

## 2. How Each Trust Indicator Is Earned & Displayed

| Trust Indicator | How It Is Earned | Moderation / Evidence Requirement | Public Display Rule |
| :--- | :--- | :--- | :--- |
| **Phone Verified** | Merchant completes 6-digit SMS OTP challenge (`users.phone_verified_at` set). | Automated OTP verification with 5-minute TTL and 5-attempt limit. | Internal prerequisite for submitting a business for review; never shown as a standalone public badge. |
| **Listing Verified (`Verified` / `ధృవీకరించబడింది`)** | Business passes Town Moderator/Admin review (`businesses.is_verified = true`, `verified_at` set). | Requires approved `VerificationRecord` with uploaded evidence (shop-board/registration photo) or confirmed contact/field check + immutable `AuditLog` entry. | Displayed as a teal `Verified` badge on cards, map pins, and business profiles **only** after moderator approval. |
| **Customer Rating & Reviews** | Authenticated non-member residents submit a 1–5 rating and optional comment (`UNIQUE(business_id, author_user_id)`). | All new and edited reviews enter `pending` status. Business owners/staff cannot review their own business. Edits are allowed within 7 days and trigger re-moderation. | Only `published` reviews are displayed and included in SQL `AVG(rating)` / `COUNT(*)` aggregation. |
| **Active Local Offers** | Verified business creates a time-bound offer (`starts_at < ends_at`). | Starts in `draft`; requires Moderator/Admin approval (`active`) before public display. | Displayed publicly **only** when `status='active'`, business is `published`, and `starts_at <= now() < ends_at`. Expired offers are hidden automatically. |
| **Profile Freshness** | Computed from `GREATEST(updated_at, verified_at)`. | Automated (`fresh` ≤30d, `aging` ≤90d, `stale` >90d). | Contributes a modest trust signal in search ranking and flags stale listings for re-verification. |
| **Incorrect-Info Reporting & Duplicate Checks** | Residents flag wrong phone, closed shop, misplaced pin, or duplicates (`POST /towns/{slug}/reports`). | Moderators inspect reports and run `GET /moderation/businesses/{id}/duplicates` (phone match + 200m PostGIS proximity + `pg_trgm` name similarity) before resolving with an audit log entry. | Protects catalog accuracy without allowing unmoderated public tampering. |
