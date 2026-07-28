---
type: adr
number: 047
date: 2026-07-28
status: accepted  # live-path provisions activate at AT-009/010
supersedes: none
---

# ADR-047 — Public Exposure Security Architecture (AlgoTrader)

**Status:** Accepted (2026-07-28) — live-path provisions activate at AT-009/010

## Decision

This ADR reverses the Constitution Non-Goal **"A public-facing API or
dashboard"** — both halves, API and dashboard — **for `algotrader/`
only**, and defines the security architecture that public exposure
requires (doc F §3.2 ADR-047 row, §3.3, §3.9).

1. **Scope of the reversal.** The AlgoTrader backend (FastAPI, Mumbai
   VPS) and the Next.js customer UI are public-facing by design. The
   QuantOS `api/` module stays loopback-only (`127.0.0.1:8742`,
   ADR-036) — the Constitution's local-only default is untouched for
   operator tooling. ADR-028's read-only / one-write-surface rule
   stays binding on the QuantOS operator dashboard; the AlgoTrader
   customer UI (builder, dashboard, kill switch, deploy) is governed
   by this ADR instead.
2. **Authentication.** Rented, not built: Supabase Auth phone-OTP
   (Mumbai region; doc F §2 row 5), JWT verification in FastAPI
   middleware on every request. JWT lifecycle: short access-token TTL,
   refresh-token rotation (reuse of a rotated refresh token revokes
   the family), revocation on logout and on account suspension.
   **Engaging a tenant's kill switch also invalidates that tenant's
   sessions for state-changing routes** — a halted tenant can still
   read, but cannot mutate until re-authenticated after release.
3. **Step-up 2FA (TOTP)** required, per action, on: broker-connect
   *(activates at AT-009/010)*, credential changes, live deploy
   *(activates at AT-009/010)*, kill-switch release. Phone-OTP alone
   is SIM-swap-weak for an account gating broker credentials (doc A
   §3 baseline; doc F §3.9).
4. **Authorization.** Every query is **tenant-scoped by
   construction**: `tenant_id` comes from the verified JWT — never
   from a request body, path, or query parameter — and repository
   methods take it as a mandatory argument. Deny-by-default: a route
   without an explicit authorization rule returns 403. RLS posture:
   Postgres row-level security enabled on tenant tables as
   defence-in-depth behind the application scoping; the Supabase
   **service-role key** (which bypasses RLS) lives only in backend
   worker/API environment injection, never in the frontend, never in
   git, and its custody and rotation follow the §3.9 secrets rule.
5. **Transport and edge hardening.** TLS on everything public. Rate
   limits on all public routes (per-IP and per-tenant). CSRF
   protection (SameSite cookies + token), strict CORS allow-list,
   security headers (CSP, HSTS, frame-deny, nosniff). An OWASP Top 10
   pass — **including BOLA / object-level authorization checks** — is
   a gate before public exposure, not after.
6. **Platform-wide append-only audit log** covering auth events,
   strategy CRUD, billing, deployment lifecycle, and orders. The
   application's DB role on `audit_log` has INSERT only — **no UPDATE,
   no DELETE** — with periodic export to immutable storage.
   Retention: **5 years platform-wide** (doc A §3 baseline).
7. **Threat model — customer strategy IP.** Strategies are the
   customers' asset: access is tenant-scoped like all data, strategy
   **reads are audit-logged**, and strategy content never appears in
   logs, error tracking, or analytics events (Sentry PII-scrubbed,
   PostHog minimal event set — doc F §3.9). App-level encryption of
   strategy documents at rest is **documented-deferred**: Postgres
   disk encryption plus the controls above cover the MVP threat
   model; revisit with its own ADR if the threat model changes
   (insider risk, multi-operator team).

## Activation

Provisions that only matter once live trading exists — the
broker-connect step-up flow and the live-deploy step-up gate — are
built and enforced in **AT-009/010**, which stay lawyer- and
partnership-gated (doc F §2 row 3). Everything else in this ADR is
binding from AT-001 onward: no route ships public without items 2,
4, 5, and 6 in place.

## Consequences

- The Constitution's Non-Goal list acquires its first scoped
  reversal: reversed for `algotrader/`, intact for QuantOS. The
  import boundary (ADR-046) keeps the two from blurring — nothing
  outside `algotrader/` may import it.
- Supabase becomes a security dependency, not just a convenience;
  its Auth availability is on the platform's critical path
  (fallback recorded in doc F §2 row 5: Firebase).
- Audit-log append-only enforcement lives in the database role, not
  application discipline — a compromised app process cannot rewrite
  history.
- The OWASP/BOLA pass and rate limiting are ship-gates for AT-001's
  first public route; the VAPT + ISO 27001 gates for live money
  remain in doc F §3.7 and are not restated here.
