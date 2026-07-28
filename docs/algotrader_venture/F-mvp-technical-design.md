# F — AlgoTrader MVP Technical Design & Build Plan

**Status:** DRAFT v2 — awaiting operator approval
**Date:** 2026-07-28
**Inputs:** Master Execution Prompt (2026-07-28), venture docs A–E, QuantOS Constitution, Blueprint 2026-07-13, ADR-001..045, STATUS.md (WP-021 / Phase 2 code-complete), INVENTORY.md
**Review record:** v1 stress-tested by a 5-lens adversarial review (45 findings: 6 blocker / 22 major / 17 minor, all evidence-cited against repo files); v2 incorporates every accepted fix. Findings archive: `docs/algotrader_venture/F-review-findings-2026-07-28.md`.
**Scope:** Technical architecture + phased build plan for the doc-C MVP (8 features). This doc decides *how*; docs A–E already decided *what* and *why*. Where this doc overrides an A–E decision or a Master Prompt claim, the override is recorded in §2 — nowhere else.

---

## 1. Inherited decisions (not re-opened here)

- **Model 1 white-box** (doc A): users build their OWN strategies. No prebuilt/featured algos, no QuantOS strategies, nothing needing SEBI RA licence.
- **MVP = the doc-C 8 features**: OTP auth, no-code builder, backtest, paper trade, Dhan connect, one-click live deploy, dashboard + kill switch, Razorpay billing.
- **Free tier** = build + backtest + paper. **Paid** = live deploy. Server-side paywall gate.
- **Paper-first** (doc D): multi-user paper must be stable and reconciled before any live-money routing ships.
- **QuantOS is the library; AlgoTrader is a consumer** (doc D + Constitution): never modify, fork, or rewrite QuantOS. Integrate through its public surfaces.
- **Compliance baseline** (doc A §3): servers in India, ISO 27001 + CERT-In VAPT before live, OAuth + 2FA, static IP, 5-year audit retention, <10 orders/sec per user, encrypted credentials, fail-closed.

## 2. Conflicts and overrides — the single place they are recorded

| # | Source says | Verified reality | Resolution |
|---|-------------|------------------|------------|
| 1 | Master Prompt: "Backtesting: use QuantOS. Never implement another engine." | No reusable backtest engine exists. The only backtester is frozen `momentum_backtest.py` (module-level constants, yfinance cache, unmodifiable — behavioral edits restart the 13-week validation clock). ADR-021 retains that frozen engine by policy. | Build a **new deterministic backtest engine in `algotrader/`** that composes QuantOS primitives: `BhavcopyPriceProvider`, accounting pure functions (ADR-037), the single `CostModel`. Sanctioned consumer pattern (ADR-031/034). No math duplicated: costs, fills, calendar all come from quantos_core. The second-engine decision and its relationship to ADR-021 are recorded in ADR-046. |
| 2 | Master Prompt indicator list (incl. VWAP, ATR, Donchian); time filters. Doc C feature 4: "paper trade… live market". Doc D: "live-data fan-out". | QuantOS is EOD-only. The bhavcopy parser (`quantos_core/data/bhavcopy.py`) keeps **close, prev_close, volume only** — O/H/L and the turnover fields needed for ATR, classic Donchian, and daily VWAP are discarded, and `BhavcopyPriceProvider`/`StrategyContext` serve close frames only. No intraday data exists or is planned. | **MVP = daily-bar (EOD) close-series strategies.** DSL v1 indicators: SMA, EMA, RSI, MACD, Bollinger Bands, Donchian channel **computed on closes** (labelled "close-based"). ATR, daily VWAP, and volume-based conditions move to v1.1 behind an explicit data-path work item: extend parsing + CA adjustment + validation for O/H/L/AvgPric, and surface an adjusted **volume** series (parsed today but not served by any provider/context) — algotrader-side or a QuantOS ADR, decided then. "Time filters" = trading-day filters only. **Paper trading is EOD-simulated** (one cycle per session after close), not live-market; doc D's live-data fan-out is deferred with intraday. |
| 3 | README-roadmap golden rule: "C/D/E only start once A confirms the path" (lawyer's empanelment answer). | Lawyer call not yet booked. Doc A's warning is that the *platform itself* may need exchange empanelment — the sunk cost at stake is the builder/backtest/paper build, not just live routing. | **This doc narrows the A-gate, and that narrowing is an operator decision to ratify (§6.1).** Proposed: AT-000..AT-008 (no order routing, no broker credentials, no live money) build now; AT-009/010 stay lawyer-gated. Rationale: worst lawyer answer converts the pre-live build into a longer empanelment runway, not a write-off; waiting months idles the only build capacity. If the operator rejects this, the whole build waits on the call. |
| 4 | Master Prompt: "Broker: Dhan only." | Zero Dhan code exists. Zerodha/Angel/Paper adapters implement the broker ports. Dhan partner terms, token lifetime, order-tagging requirements unverified. | Write `DhanAdapter` against the existing `OrderPlacer`/`AccountReader` ports (ADR-012), same shared contract tests. Confirm Dhan partner-program access, session/token lifetime, and Algo-ID tagging requirements on the lawyer/broker calls **before** AT-009 starts. |
| 5 | Master Prompt: FastAPI + mobile OTP implies hand-built auth. Doc E: rent auth; "mobile number + OTP, **plus email/password**"; doc A: OAuth + **2FA**. | Hand-building OTP is rework doc E already rejected. Single-factor SMS OTP is SIM-swap-weak for an account gating broker credentials. | Rent **Supabase Auth** (phone OTP, Mumbai region; bundles the Postgres we need). Firebase fallback. Email/password from doc E deferred — phone-OTP primary in MVP. **Step-up 2FA (TOTP) required** for broker-connect, credential changes, live deploy, kill-switch release (§3.9). |
| 6 | Doc C §3: "start with equity + simple options." | Options on an EOD limit-order CNC engine is a different engine problem (chains, expiry, margin, product types) — none of it exists in quantos_core. | **MVP = equity delivery (CNC) only.** Simple options deferred to post-MVP. This overrides doc C's segment line — ratify in §6.2. |
| 7 | Master Prompt stack: Redis + Celery/Dramatiq. | Constitution Non-Goal: "Event-sourcing or a message bus… No message broker is in scope." Reversal needs an ADR with a met trigger. MVP job load (backtest requests + one nightly fan-out) does not meet any trigger. | **No broker, no Redis in MVP.** Postgres-backed job queue (`jobs` table, `SELECT … FOR UPDATE SKIP LOCKED`, worker poll loop). Recorded in ADR-046 with the stated upgrade trigger (sustained queue depth / sub-minute latency needs → revisit with its own ADR). One less credential store, one less service. |
| 8 | Doc A: "Get ISO 27001 + first VAPT report before going live." | ISO 27001 certification takes months and materially costs money pre-revenue. | ISO 27001 stays in the **live ship gate** (§3.7) as: certification achieved, or audit complete with certification formally underway *and the lawyer confirms that suffices* — the fallback needs his explicit yes, else certification blocks. VAPT report: hard requirement, no fallback. |

## 3. Architecture

### 3.1 Where the code lives

New top-level sibling directory in this repo: `algotrader/`. Same pattern as `api/`, `research/`, `tools/` (ADR-031): a leaf consumer that imports `quantos_core` public surfaces and is never imported by it.

```
AlgoTrader/                      (existing repo)
├── quantos_core/                ← untouched library
├── algotrader/                  ← NEW: the product
│   ├── backend/                 FastAPI app (public API, auth, billing, jobs)
│   │   ├── app/                 routers, deps, middleware
│   │   ├── domain/              strategy DSL, indicators, backtest engine, dsl_cycle, tenancy
│   │   ├── adapters/            postgres repos, job queue, dhan, razorpay, supabase
│   │   └── workers/             job-queue worker processes
│   ├── web/                     Next.js + TS + Tailwind + shadcn/ui
│   └── infra/                   docker-compose, deploy notes
└── docs/adr/                    ADR-046+ govern all of the above
```

- Monorepo, not a separate repo: `quantos_core` is not published as a package; solo operator; one CI. ADR-002 (one repo) is respected, extended by ADR.
- Import boundary: `algotrader → quantos_core public surfaces + own code` only. Inbound: **nothing outside `algotrader/` — any tree — may import `algotrader`** (encoded in `tests/quantos_core/test_import_boundaries.py`).
- The existing loopback `api/` (QuantOS Desktop) is untouched. AlgoTrader's public API is a separate service so the Constitution's local-only default stays intact for operator tooling.

### 3.2 Required ADRs (filed at build start, sequential from ADR-046)

| ADR | Decision |
|-----|----------|
| ADR-046 | AlgoTrader product boundary: `algotrader/` sibling; import-matrix extension (inbound ban repo-wide); second backtest engine recorded against ADR-021 (frozen engine retained; new engine composes CostModel/accounting/data — no duplicated math); Postgres job queue inside the message-bus Non-Goal (no broker; upgrade trigger stated); coverage floor 90% on `algotrader/backend/domain` |
| ADR-047 | Public exposure security architecture — reverses the "public-facing API **or dashboard**" Non-Goal *for algotrader only*; ADR-028's read-only/one-write-surface rule stays binding on the QuantOS operator dashboard. Covers: authn (Supabase JWT: TTL, refresh rotation, revocation on suspension; tenant kill switch also invalidates sessions for state-changing routes), **authz (every query tenant-scoped by construction — tenant_id from verified JWT, never request body; deny-by-default; RLS posture + service-role key custody)**, step-up 2FA actions, TLS, rate limits, CORS/CSRF/headers, platform-wide audit logging (auth, strategy CRUD, billing, deployment lifecycle, orders — append-only via DB role without UPDATE/DELETE + periodic export; 5-year retention platform-wide per doc A §3.6), threat model incl. strategy-IP handling (tenant-scoped access, audit on reads, no strategy content in logs/analytics — app-level encryption documented-deferred) |
| ADR-048 | Multi-tenant state & execution: Postgres implementations of `Repository[T]`; per-tenant `PortfolioState` keyspace; **per-tenant kill switch = one `KillSwitchState` row per tenant keyspace via tenant-scoped Repository (row created at deployment provisioning, so absence after provisioning is an alarm, not silent False)** + platform-global switch, both in every gate stack; the **algotrader DSL cycle** (§3.6) and its relationship to `paper.run_cycle` (not reused — reasons recorded); worker isolation: paper = shared pool with per-invocation time limits + worker recycling (**recorded deviation from doc D rule 1**, upgrade trigger stated), live = per-deployment worker process (doc D rule honored where money moves); platform tenant-account limits (single-name %, rate cap) fixed once in this ADR — not per-customer-tunable, so ADR-025 governance is untouched |
| ADR-049 | Strategy DSL v1: schema, semantics doc (every operator's exact definition, hand-computed pinned tests per ADR-043 discipline), interpreter, determinism guarantee, versioning; holdings-aware evaluation context (§3.4) |
| ADR-050 | Customer broker-credential custody: **cloud KMS (AWS KMS Mumbai) from day one** — envelope encryption; decrypt permission restricted to a dedicated worker identity with no public-API exposure; key rotation procedure; ingestion path (TLS termination point, immediate encryption, plaintext lifetime in memory only); broker session lifecycle (Dhan token validity per partner call; expired session at order time = fail-closed skip + notify; daily re-auth UX if Dhan requires it; TOTP-seed custody explicitly OUT of scope v1) |
| ADR-051 | Dependency adoption for `algotrader/`: Supabase SDK, Razorpay SDK, Next.js stack, Sentry (PII-scrubbed), PostHog, libsodium — each justified against a cited need + Non-Goals check (none touch the rejected-forever list) |

### 3.3 Components

```
Next.js (Vercel or Mumbai VPS) ── HTTPS ──► FastAPI (Mumbai VPS, static IP)
                                              │  Supabase JWT verify + tenant scoping, rate limit, audit
                                              ├─► Postgres (Supabase Mumbai): users, strategies(DSL JSON),
                                              │     backtests, deployments, subscriptions, audit_log,
                                              │     jobs (SKIP LOCKED queue), tenant portfolio state
                                              └─► Worker processes (same VPS):
                                                    backtest worker     → DSL → BacktestEngine
                                                    paper cycle worker  → nightly EOD fan-out, DSL cycle per deployment
                                                    live worker (gated) → per-deployment process, ExecutionEngine + gates + DhanAdapter
                                              quantos_core = imported library everywhere above the line
```

- **Jobs:** Postgres queue (§2 row 7). No Redis, no broker.
- **Data:** one shared bhavcopy archive + `BhavcopyPriceProvider`; a nightly job fetches the day's bhavcopy once; all tenants read the same immutable archive. Customers never receive raw NSE files — they see derived analytics of their own strategy. Raw-data redistribution licensing goes on the lawyer-call agenda.
- **Hosting:** all customer data + API + DB + workers in India (Supabase Mumbai + one Mumbai VPS, Docker Compose, **static egress IP** — required for broker whitelisting at AT-009/010, so no PaaS for anything that touches a broker API). Next.js static frontend may sit on Vercel (no customer data at rest); moves to the VPS if the lawyer reads localization stricter.

### 3.4 Strategy DSL v1 — the builder-to-engine contract (the product's core)

The builder outputs a **versioned JSON document, never code**. A pure interpreter evaluates it deterministically. No user code execution — no sandboxing problem.

```json
{
  "dsl_version": "1.0",
  "name": "My RSI dip buyer",
  "universe": {"source": "pit_index", "index": "NIFTY500"},
  "entry": {"all": [
      {"indicator": {"type": "RSI", "period": 14}, "op": "<", "value": 30},
      {"indicator": {"type": "SMA", "period": 50}, "op": "crossover",
       "other": {"indicator": {"type": "SMA", "period": 100}}}
  ]},
  "exit":  {"any": [{"indicator": {"type": "RSI", "period": 14}, "op": ">", "value": 70}]},
  "risk": {"stop_loss_pct": 0.05, "target_pct": 0.15,
            "position_sizing": {"method": "equal_weight", "max_positions": 10},
            "max_deployed_pct": 1.0},
  "schedule": {"frequency": "daily", "days": ["MON","TUE","WED","THU","FRI"]}
}
```

- **Indicators v1 (6, all close-computable — §2 row 2):** SMA, EMA, RSI, MACD, Bollinger Bands, Donchian channel (close-based). Multi-output indicators take a mandatory `component` key (`MACD: line|signal|histogram`; `BOLLINGER: upper|middle|lower`; `DONCHIAN: upper|lower`) — doc C's "breakout" = `close > DONCHIAN(20).upper`, provably expressible. Pure functions in `algotrader/backend/domain/indicators.py`, `as_of`-parameterized, no I/O (pattern: `quantos_core/factors/momentum.py`).
- **Conditions:** crossover, crossunder, `>`, `<`, `>=`, `<=` between indicator/price/constant operands. (`==` on floats and volume operands cut from v1; universe filter sub-language cut — universe = PIT index choice only.)
- **Risk block:** stop-loss %, target %, equal-weight sizing with `max_positions`, max capital deployed. `max_positions` is schema-bounded so equal weight can never exceed the platform single-name limit (ADR-048); the builder validates the conflict at save time. Sizing divides deployable capital by `(1 + buy cost rate)` so the last position is never dropped for cost headroom (the TD-017 lesson, documented in the semantics doc). **Trailing stop cut from v1** — not in doc C, and it needs per-position high-water state no composed part carries; v1.1 with the algotrader position model extension.
- **Evaluation context is algotrader-owned, holdings-aware.** QuantOS's `StrategyContext` carries closes only — no positions — so exit rules ("sell what I hold when RSI > 70") cannot be expressed through the bare `Strategy` Protocol. The interpreter receives `DslContext(as_of, closes, holdings, entry_prices)` from the algotrader cycle/backtest loop and emits a `TargetWeights`-compatible target (reusing the quantos_core type and its validation). The bare-Protocol limitation and this design are recorded in ADR-049.
- **Validation:** JSON Schema + pydantic (`extra="forbid"`, fail-closed like `MomentumParams`), bounded parameter ranges (indicator periods capped ≤100 until the archive backfill lands — §3.5), max condition depth. The schema is the security boundary for user input.

### 3.5 Backtest service

New engine in `algotrader/backend/domain/backtest.py`, composed from QuantOS parts (second-engine decision recorded in ADR-046 — §2 row 1):

- Daily loop over trading days (`quantos_core/utils/trading_calendar.py`), adjusted closes from `BhavcopyPriceProvider` (validated, corporate-action-adjusted, fail-closed).
- Fills **T+1 at next session close** — reusing ADR-037 pure transitions (`fill_pending`, `queue_stop_losses`, `queue_rebalance`) plus one new algotrader-domain pure transition: **target-profit exit** (real, scheduled work in AT-003 — no composed part implements `target_pct`). Costs via the single `CostModel` port.
- **Data depth is a stated product constraint, not a footnote:** the bhavcopy archive floor is **2025-06-02** (280 sessions archived; provider fails closed before it). Usable backtest range ≈ archive minus indicator warm-up — hence the ≤100-period cap in §3.4. AT-003 includes a **backfill work item**: UDiFF format exists from July 2024 → backfill to ~2024-07 (~2 years total). Pre-UDiFF legacy-format parsing is a separately-decided extension, not assumed.
- **Universe:** v1 backtests run on index membership from the PIT store's latest snapshot (the store has days of history, not years — it accumulates forward). Results carry an explicit survivorship disclosure until PIT history covers the backtest range. No profit promises anywhere in copy (doc A rule).
- Metrics: CAGR, Sharpe, max drawdown, win rate, monthly returns, trade list — native formulas cited at definition site with hand-computed pinned tests (ADR-043 pattern; empyrical stays rejected).
- **Determinism is a product feature:** same DSL + same data range ⇒ byte-identical result, CI-gated.
- Runs as a Postgres-queue job; result rows + equity curve stored in Postgres; the submitted DSL document is snapshotted immutably on the backtest row (reproducibility without a versioning UI).

### 3.6 Multi-tenant paper trading

- **A new, small `dsl_cycle` orchestrator in `algotrader/backend/domain/` runs each tenant's day** — `paper.run_cycle` is NOT reused: it hardcodes the operator's momentum policy (Friday-only rebalance, forced full liquidation on bear regime, single scalar stop-loss, and a `market_uptrend` input that requires index data the bhavcopy path cannot supply per ADR-045, with yfinance quarantined per ADR-044). The DSL cycle composes the same ADR-037 pure transitions as the backtest loop, honors the DSL schedule (daily strategies trade daily), applies stop-loss and target exits, and has **no regime/^NSEI dependency**. Recorded in ADR-048.
- After market close each trading day: one snapshot job builds the day's close frame from bhavcopy (shared), then the paper worker fans out one `dsl_cycle` invocation per active paper deployment. A tenant's failure is caught, alerted, and never blocks the fan-out; per-invocation time limits + worker recycling bound hangs. This is a **recorded relaxation of doc D rule 1** (separate processes/queues per deployment) for the EOD paper path — ADR-048 states the accepted failure modes and the upgrade trigger; the live path gets full per-deployment process isolation (§3.7).
- Per-tenant state: `PostgresRepository[PortfolioState]` implementing the existing `Repository[T]` Protocol — `account_id = deployment_id`. The Blueprint's stated SQLite→Postgres trigger ("concurrent writers appear") is met on day one; ADR-048 records it.
- Per-tenant kill switch + platform-global kill switch per ADR-048 mechanics (§3.2), both fail-closed, checked inside every cycle and before every simulated order.
- Notifications: **in-app only** in MVP (fills, stop-outs, cycle failures on the dashboard). Email/SMS providers wait for user demand.
- Free-tier quotas (abuse control, not paywall): N backtests/day, M concurrent paper deployments — server-side; numbers set after the doc-B interviews.
- **The operator's validation account is untouched:** `paper_trader.py` and its scheduled task keep running exactly as-is; AlgoTrader tenants live in Postgres, not `data/paper_state.json`.

### 3.7 Live path (built last, hard-gated)

Gate to **start** this work package: lawyer yes + Dhan partnership signed. Gate to **ship**: paper multi-tenancy stable ≥4 weeks + reconciliation proven + product-path SEBI items closed + first CERT-In VAPT report + ISO 27001 per §2 row 8.

- `DhanAdapter` implements `OrderPlacer`/`AccountReader`; limit orders only (`LimitOrder` — market orders stay unrepresentable); NSE tick helpers reused; same contract tests as Zerodha/Paper adapters.
- **Order egress from a static IP whitelisted with Dhan** — live workers run only on the Mumbai VPS (or equivalent static-egress host), never PaaS.
- **Every order carries a strategy/Algo-ID tag field** through the order model → `DhanAdapter`, and the gate chain includes the Constitution's compliance gate (rejects untagged orders once registration status requires tags — Part V). What tagging Dhan requires for platform-originated user strategies is a named lawyer/Dhan-call question.
- Order path: DSL signals → per-tenant `CompositeGate` (tenant `KillSwitchGate` + platform `KillSwitchGate` + `PositionLimitGate` + new `RateCapGate` <10 orders/sec/user + compliance/tag gate + paid-subscription gate as a pre-trade check, not just UI) → `ExecutionEngine` (mandatory gate + append-only journal, per-tenant journal namespace) → `DhanAdapter`. No second path to a broker exists (ADR-036 rule inherited).
- **Per-deployment worker process** (doc D rule 1, honored in full where money moves).
- Credentials + broker sessions: ADR-050 (KMS day one, decrypt-only worker identity, fail-closed on expired sessions, re-auth UX per Dhan's token model).
- Daily reconciliation vs broker holdings/cash per tenant (shadow-compare pattern); divergence ⇒ tenant kill switch engaged + alert. Ambiguous fill ⇒ order UNKNOWN, tenant halted for that ticker until reconciled (Constitution Part V).
- Known upstream debt that must close before live ships (tracked, not silently inherited): write-ahead order-intent row (TD-013a), journal id scheme unsafe for concurrent engines (TD-013e), `get_logger` run_id bleed (TD-013c).

### 3.8 Billing

- Razorpay Subscriptions (UPI/cards/net-banking). Plans: Free (build/backtest/paper), Paid (live deploy) — price from the doc-B interviews.
- Webhook-driven subscription state in Postgres: signature verification, **event-id idempotency store, stale-transition rejection (timestamp/sequence), and periodic reconciliation against the Razorpay API** — webhook state alone never flips the live gate open.
- The "may this user deploy live?" check is a server-side pre-trade gate (§3.7) and an API authorization rule — never only a UI condition.
- Invoices from Razorpay's own artifacts; no invoice generation built.

### 3.9 Security & operations baseline

- Authn/authz/audit per ADR-047 (§3.2): tenant-scoped-by-construction queries, deny-by-default, JWT lifecycle with revocation, platform-wide append-only audit with 5-year retention.
- **Step-up 2FA (TOTP)** on broker-connect, credential changes, live deploy, kill-switch release (doc A §3.5 baseline; phone-OTP alone is SIM-swap-weak).
- OWASP Top 10 (incl. BOLA/object-level checks) pass before public exposure; rate limiting on all public routes; CSRF (SameSite + token), strict CORS, security headers.
- Secrets: host secret store / env injection at process start; nothing in git; customer broker credentials exclusively via ADR-050 KMS vault.
- Sentry with **PII scrubbing** (error-tracking data residency is a named lawyer question; self-hosted GlitchTip on the VPS is the fallback if the answer is strict). Structured JSON logs with run-id (reuse `quantos_core/utils/logging.py` pattern). Prometheus/Grafana deferred until there's traffic worth graphing.
- Analytics: PostHog (Master Prompt requires funnel instrumentation): signup funnel, builder events, backtest counts, paper→paid conversion, deploy failures. Minimal event set, no strategy content in events.
- Docker Compose on the Mumbai VPS + GitHub Actions CI (existing pipeline extended); images tagged by SHA, rollback = previous SHA. Kubernetes stays a Non-Goal until its ADR-026 trigger fires.
- New-code quality gate: mypy --strict + ruff on `algotrader/backend`; **coverage floor 90% on `algotrader/backend/domain`** (matches the Constitution's pure-math bar), 80% elsewhere in the backend.

## 4. Build plan — work packages

Sequenced so each WP ships something usable. Estimates deliberately omitted — solo + AI cadence makes them noise; sequence and gates are what matter. **AT-004 (builder UI — the product, biggest WP) starts the day AT-002's schema freezes and runs in parallel with AT-003** — the make-or-break usability learning must not wait behind backend plumbing.

| WP | Deliverable | Definition of Done |
|----|-------------|--------------------|
| AT-000 | ADR-046..051 filed; `algotrader/` skeleton; import-boundary gate extended (inbound ban repo-wide); CI job; docker-compose (Postgres, API, worker) | boundary test red if any non-algotrader tree imports algotrader; CI green |
| AT-001 | Auth + accounts: signup/login page (doc E page 1), Supabase phone-OTP, JWT verification + tenant-scoping middleware, TOTP step-up enrolment, user profile, sessions, platform audit-log table | new user signs up with mobile OTP in the browser, holds a session; step-up challenge fires on a protected action |
| AT-002 | **Strategy DSL v1 + interpreter**: schema (6 indicators + components, bounded params), pydantic validation, condition evaluator, holdings-aware `DslContext` evaluation, semantics doc | property tests + hand-computed pinned indicator tests + determinism test pass |
| AT-003 | **Backtest engine + jobs**: daily loop, T+1 fills, target-exit transition, costs, metrics, Postgres job queue + worker, results persistence + DSL snapshot per run, **bhavcopy backfill to ~2024-07** | golden-file backtest of a reference DSL strategy, byte-identical across runs; backtest over the full backfilled range passes the WP-020 `validate_close_frame` quality gate |
| AT-004 | **Builder UI** (parallel with AT-003): visual condition builder, indicator/component pickers, risk block with save-time validation, inline errors, save | a non-coder builds the reference strategy end-to-end in the browser |
| AT-005 | Backtest results UI: equity curve, metrics, monthly table, trade list, survivorship + data-range disclosures | AT-003 output rendered faithfully |
| AT-006 | Multi-tenant paper: `dsl_cycle` orchestrator, Postgres `Repository[T]`, per-tenant kill switch, EOD fan-out worker, portfolio/orders/P&L UI, in-app notifications | 2 tenants run divergent strategies 5 sessions with isolated state; a daily-schedule strategy demonstrably rebalances daily; kill switch halts one tenant without touching the other; cross-tenant access attempt is denied and audit-logged |
| AT-007 | Dashboard (doc E page 2): equity, day P&L, positions, recent orders, running deployments, logs, kill-switch button, **disabled "Deploy Live" button** (activates when gates clear) | every dashboard widget renders live tenant data; kill-switch button engages the tenant switch; Deploy Live button present and inert; with AT-001/004/005 done, doc E pages 1–4 all exist |
| AT-008 | Billing: Razorpay subscriptions, webhook idempotency + reconciliation, server-side paid gate, account + subscription page (doc E page 6) | test-mode upgrade/downgrade flips the live-deploy gate from the account page; replayed/stale webhook cannot re-open it |
| AT-009 | *(GATED: lawyer + Dhan partnership)* DhanAdapter + KMS credential vault + broker-connect UI with step-up 2FA (doc E page 5) | contract tests pass against Dhan sandbox; broker-connect flow completes in the browser with the step-up challenge firing; credentials never appear in any log; order egress pinned to the whitelisted static IP |
| AT-010 | *(GATED: §3.7 ship gate)* Live deploy: per-tenant gates + RateCapGate + tag/compliance gate, per-deployment worker processes, ExecutionEngine wiring, reconciliation job, deploy/stop UI | Master Prompt definition of done: signup → build → backtest → paper → subscribe → connect Dhan → deploy live → monitor → kill switch, without developer assistance |

Parallel tracks (operator, not code): lawyer call (agenda now includes: empanelment, data-redistribution rights for NSE-derived analytics, Dhan tagging requirements, error-tracking/SMS data residency, ISO-in-progress acceptability), Dhan partner-program application, Telegram audience build (doc B), ISO 27001 + VAPT vendor engagement.

## 5. Explicitly deferred

From the Master Prompt's own OUT list: marketplace/signals/copy/social/courses, multi-broker, options wizard, AI-generated strategies, native mobile app.
From §2 resolutions: simple options (row 6), ATR/daily VWAP/volume conditions + intraday/live-market data (row 2), email/password login (row 5), Redis/message broker (row 7).
From §3 scope cuts: email/SMS notifications, trailing stop, universe filter sub-language, `==` operator, strategy version-history UI (snapshot-per-backtest covers reproducibility), Prometheus/Grafana, per-customer risk-threshold tuning beyond the DSL risk block (ADR-025 collision — platform limits are fixed policy in ADR-048).

## 6. Operator decisions required at approval

1. **Ratify the A-gate narrowing (§2 row 3):** build AT-000..008 before the lawyer's empanelment answer, keeping AT-009/010 gated — or hold the whole build for the call. This is the biggest call in the doc.
2. **Ratify the options deferral (§2 row 6):** MVP = equity CNC only, overriding doc C's "equity + simple options".
3. **Supabase vs Firebase** for auth + Postgres (recommendation: Supabase, Mumbai region, one vendor for auth+DB).
4. **Hosting:** single Mumbai VPS + Docker Compose with static IP (recommendation) vs managed PaaS for the non-broker tier; frontend on Vercel until the lawyer says otherwise.
5. Free-tier quota numbers + paid price — after the doc-B interviews.
6. **Book the lawyer call** — it gates AT-009/010 and now carries five named questions (§4 parallel tracks). Unchanged as the #1 non-code action.
