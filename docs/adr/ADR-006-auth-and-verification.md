# ADR-006: Passwordless Mobile OTP Auth & Moderated Business Claiming

- **Status:** Proposed *(aligns with OPD-02 — pending SMS vendor contract)*
- **Date:** 2026-11-24

## Context
Local shopkeepers and service providers in Indian towns rarely remember passwords or check email regularly, but almost universally use Indian mobile numbers (`+91`) and WhatsApp. At the same time, allowing unverified instant publishing or claiming of businesses invites spam and hijacking.

## Decision
1. **Resident Discovery:** Zero authentication required to search, browse, view profiles, or tap Call/WhatsApp/Directions.
2. **Merchant & Resident Login:** Passwordless **Indian Mobile Number + 6-digit SMS OTP** (via DLT-compliant India SMS provider such as MSG91), backed by short-lived JWT access tokens (15m) and rotating `HttpOnly` refresh cookies (30d).
3. **Admin Login:** Email + strong Argon2id password + mandatory 2FA/OTP.
4. **Business Claim Verification:** Merchants submitting a claim for an existing business must be OTP-authenticated and either match the listing's verified phone number or upload proof (shop board / registration photo to private S3 bucket), followed by mandatory **Town Moderator approval** before ownership is granted.

## Alternatives Considered
1. **Email + Password for Merchants:** Rejected. High onboarding drop-off among Tier-3/4 local merchants.
2. **Auto-approval of Merchant Submissions without Moderation:** Rejected. High risk of duplicate listings, spam, and competitor hijacking.

## Consequences
- **Positive:** Familiar, low-friction onboarding for local merchants; strong trust and data quality via human-in-the-loop verification.
- **Negative / Trade-offs:** Per-SMS OTP cost and India DLT template registration lead time (plan 1–2 weeks before beta). Mitigated by strict Redis OTP rate limiting and Turnstile bot protection.
