# H — Development Handoff (2026-07-28)

**Purpose:** paste this into a new chat (or tell Claude "read docs/algotrader_venture/H-dev-handoff-2026-07-28.md") to continue AlgoTrader development with zero warm-up. No secrets in this file — machine-local facts live in `algotrader/infra/runbook-local.md` (gitignored).

---

## 1. What this project is

**AlgoTrader** — customer-facing SaaS where a retail trader builds a trading strategy without code, backtests it on real NSE data, paper trades it, and (later, gated) deploys it live via their own broker. Built ON **QuantOS** (this repo's engine) as an unmodified library — never fork, never edit engine code. Commercial plan: venture docs A–E; technical source of truth: **`docs/algotrader_venture/F-mvp-technical-design.md`** (v2, adversarially reviewed). DSL semantics: **`G-dsl-semantics-v1.md`** (normative). Governance: **ADR-046..051** in `docs/adr/`.

## 2. State: Demo MVP COMPLETE

Branch **`feat/algotrader-demo-mvp`** (pushed, CI green, unmerged). One commit per work package:

| Commit | Delivered |
|---|---|
| d7f6dae | Design doc F v2 + plans |
| 958ff7e | AT-000 foundation: ADR-046..051, `algotrader/` boundary-gated skeleton, CI, compose |
| 07b3c64 | AT-001 auth: Supabase OTP, JWT-verified tenant-scoped API, profiles, audit log |
| 64e97fc | AT-002 DSL v1: 6 close-only indicators (pinned tests), fail-closed schema, evaluator |
| d3b1265 | AT-004 builder UI + strategies CRUD (5-persona reviewed) |
| a129d5c | AT-003 backtest engine + Postgres SKIP-LOCKED job queue + bhavcopy backfill to 2024-07-01 |
| 82f864d | AT-005 results UI: tiles, equity chart, tables, disclosures |
| fda04d9 | AT-006 multi-tenant paper: dsl_cycle, per-tenant kill switches, EOD fan-out, UI |
| aac7bb4 | AT-007 dashboard aggregate + home |
| d0f6c75 | Demo Freeze polish (12-finding review) |
| db3ea41 | chore: inventory regen |
| (local) | ES256/JWKS token verification (post-freeze fix — see §5) |

**Verification bar (all green):** 423+ pytest (pg suite against real Postgres), `mypy --strict` on `quantos_core` AND `algotrader`, ruff + format, determinism 3× byte-identical, web lint + build (11 routes), CI on GitHub.

## 3. Architecture map (where things live)

```
algotrader/backend/domain/     dsl.py (schema=security boundary) · dsl_eval.py · indicators.py
                               backtest.py · dsl_cycle.py · session.py (shared step) · schedule.py
algotrader/backend/adapters/   db.py (profiles/strategies/audit) · backtests.py (jobs)
                               paper.py (deployments/kill switches/state/events) · migrations/*.sql
algotrader/backend/app/        main.py (factory) · auth.py (HS256+ES256/JWKS) · deps.py (Claims/Db)
                               routes_{strategies,backtests,deployments,dashboard}.py
algotrader/backend/workers/    __main__.py (poll loop) · runner.py (backtest jobs) · paper_cycle.py (EOD fan-out)
algotrader/web/src/            app/{login,account,dashboard,strategies/**,backtests/[id],deployments/**}
                               components/builder/* · lib/{dsl,api,supabase}.ts
tests/algotrader/              full suite; pg-marked tests need ALGOTRADER_TEST_DATABASE_URL
```

Hard rules: nothing outside `algotrader/` may import it (CI-enforced); algotrader imports quantos_core public surfaces only; tenant_id only from verified JWT; fail-closed everywhere; frozen root scripts untouched.

## 4. How to run locally

Follow **`algotrader/infra/runbook-local.md`** (gitignored; 4 PowerShell windows: Postgres → API :8000 → worker → web :4321). Web port is **4321** (3000/3001 occupied by unrelated apps on this machine). Supabase project ref `umwgoopxgiekwzbypmff`; login uses a Supabase **test phone number** (entry + fixed code in the runbook; no real SMS configured yet).

## 5. Known state / recent fixes not yet fully landed

- **ES256/JWKS auth fix is committed-local only if `git log` shows it — otherwise working-tree**: Supabase signs user tokens ES256; `auth.py` now verifies HS256 (legacy secret) + ES256/RS256 (via `PyJWKClient`), `cryptography==46.0.4` added. CHECK: `git status` — if `auth.py`/`deps.py`/`test_auth.py`/`pyproject.toml` are dirty, commit as "AT-001 follow-up: ES256/JWKS verification" and refreeze `requirements-lock.txt` per its header method.
- `getSupabase()` is a singleton now (multiple-client bug found live).
- Login normalizes phone to digits-only `91XXXXXXXXXX` (Supabase matches test numbers literally, no "+").
- `data/universe_pit.db` has a pre-existing uncommitted modification — operator state, never stage it.
- First user walkthrough was mid-flight at handoff: signed in, dashboard was the next screen.

## 6. Deliberately NOT built (gated — do not start without operator + legal)

AT-008 billing (Razorpay), AT-009 Dhan broker + credential vault (needs lawyer + Dhan partnership), AT-010 live deploy (needs SEBI items + VAPT + ISO per F §3.7). TOTP step-up lands with AT-009 (first real protected action). Non-NIFTY500 universes fail closed (no index-membership data). Trailing stop / ATR / VWAP / volume / intraday = DSL v1.1+.

## 7. Next steps (the ladder)

1. Finish the user walkthrough: build → backtest → paper trade → stop (verifies the whole demo end-to-end).
2. Commit/push any dirty ES256 fix files (§5).
3. **Rotate all Supabase keys** before anyone else touches the app (they transited chat).
4. PR `feat/algotrader-demo-mvp` → main, merge after CI.
5. Lawyer call (gates AT-009/010) — 5 questions listed in F §4 parallel-tracks.
6. Audience building per doc B (Telegram) — the demo now exists to show.
7. Real SMS provider (MSG91/Twilio) when outsiders need login.

## 8. Working agreements (how this repo is developed)

Plan per work package (`docs/superpowers/plans/`), TDD, one reviewable commit per WP, adversarial review before finalizing designs, every WP closes with: full gates + `tools/generate_inventory.py` + STATUS.md product-track line. Every deviation from a plan/ADR is recorded, never silent. Constitution + ADRs bind everything; new ADRs start at ADR-052.
