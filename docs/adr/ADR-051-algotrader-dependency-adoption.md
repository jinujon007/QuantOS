---
type: adr
number: 051
date: 2026-07-28
status: accepted  # entries activate at the WP that first uses them — nothing enters a lockfile before its WP
supersedes: none
---

# ADR-051 — Dependency Adoption for `algotrader/`

**Status: Accepted (2026-07-28) — entries activate at the WP that first uses them.**

## Decision

The AlgoTrader product (`algotrader/`, doc F §3.1) may adopt the
dependencies below and no others — each with the need it serves, why
stdlib/existing locked deps (fastapi, pydantic, requests, pandas,
numpy, ...) don't cover it, its Non-Goals check, and the WP at which
it first enters the lockfile. **Deps are added at first use, not up
front** (Constitution Part I: complexity traceable to a cited need).

### Python dependencies (enter the single repo lockfile at the WP named)

1. **`supabase` (Python SDK)** — auth JWT verification + Postgres
   access from the backend (AT-001, doc F §3.3). Stdlib has no
   JWT/JWKS support; a security boundary, never hand-rolled over bare
   `requests`. **Sub-choice decided at AT-001:** if the only need is
   JWT verification against the project JWKS, `PyJWT` + cached JWKS
   fetch (existing `requests`) is the smaller adoption — whichever is
   smaller lands; the loser never enters the lockfile.
2. **`psycopg` (v3, sync)** — Postgres driver for
   `PostgresRepository[T]`, the SKIP LOCKED job queue, and audit log
   (AT-001); stdlib ships sqlite3 only. Over `asyncpg`: the FastAPI
   app and workers are synchronous, matching existing service style
   and the `SqliteRepository` precedent — async buys nothing at this
   scale and splits the backend into two calling conventions.
3. **`razorpay` (SDK)** — subscriptions + webhook signature
   verification (AT-008, doc F §3.8); a payments security boundary,
   so the official SDK over hand-rolled HMAC + REST. **Demo scope
   excludes AT-008 — planned only, in no lockfile until AT-008.**
4. **`sentry-sdk`** — error tracking for a public multi-tenant
   service (doc F §3.9); stdlib logging has no aggregation/alerting.
   **PII scrubbing (`before_send`) mandatory from first install**; the
   GlitchTip fallback (§3.9 residency question) uses the same SDK.
   Enters at AT-001+ (first deployed service).
5. **`posthog`** — funnel analytics the Master Prompt requires
   (signup → builder → backtest → paid, doc F §3.9); hand-rolled
   POSTs would reimplement batching/retry/flush. **No strategy content
   in events** (ADR-047). Enters at AT-004+ (first funnel events).
6. **`pynacl` (libsodium) + cloud KMS client (`boto3`, AWS KMS
   Mumbai per ADR-050)** — envelope encryption of customer broker
   credentials; stdlib has no vetted AEAD, hand-rolled crypto is
   banned. **Planned only — enters at AT-009 (live path).**

### Frontend stack (never in the Python lockfile)

7. **Next.js + TypeScript + Tailwind + shadcn/ui** (doc F §3.1) —
   pinned by its **own `package.json` + JS lockfile in
   `algotrader/web/`**, never the Python lockfile (one-pyproject rule
   governs Python; the web tree is a leaf with its own toolchain).
   `node_modules/` never committed. Enters at AT-001 (signup/login
   page is the first web deliverable).

### Explicit non-adoptions

8. **No Redis, no Celery/Dramatiq** — the message-bus Non-Goal holds;
   jobs run on the Postgres SKIP LOCKED queue (ADR-046, upgrade
   trigger stated there). **No new deps for the backtest engine** —
   it composes existing `quantos_core` parts (ADR-046); metrics stay
   native ported formulas (ADR-043 — empyrical remains rejected).

## Non-Goals check

No entry touches the rejected-forever list — Qlib, zipline,
backtrader, LangGraph, empyrical, MLflow (ADR-043), Kubernetes,
message brokers, DI frameworks (Constitution Part I Non-Goals; Part
III, Dependency Injection). supabase/psycopg are adapters behind
existing ports, not frameworks; sentry-sdk/posthog are leaf emitters.

## Rule going forward

Any `algotrader/` dependency not on this list needs a new ADR or an
amendment row appended here **before** it enters either lockfile
(Constitution Part III: an ADR is mandatory for a new dependency).

## Consequences

AT-000 ships with zero new Python deps; the lockfile grows only as
WPs land, each addition traceable to a row above. The demo build
carries no payments or crypto/KMS deps (rows 3/6 stay planned-only).
