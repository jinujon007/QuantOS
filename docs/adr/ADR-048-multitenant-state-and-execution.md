---
type: adr
number: 048
date: 2026-07-28
status: accepted  # Accepted (2026-07-28) — live-path provisions activate at AT-010
supersedes: none
---

# ADR-048 — Multi-Tenant State & Execution

## Decision

Scope per venture doc F §3.2: multi-tenant state and execution for the
AlgoTrader product — Postgres `Repository[T]`, per-tenant `PortfolioState`
keyspace, per-tenant + platform-global kill switches in every gate stack,
the algotrader DSL cycle and its relationship to `paper.run_cycle` (not
reused — reasons recorded), worker isolation (paper shared pool as a
recorded deviation from doc D rule 1; live per-deployment process), and
platform tenant-account limits fixed once here.

1. **Tenant state: Postgres implementations of the existing
   `Repository[T]` Protocol.** `PostgresRepository[PortfolioState]` with a
   per-tenant keyspace, `account_id = deployment_id` (the parameter
   `paper.run_cycle` already threads through). The Blueprint's stated
   SQLite→Postgres trigger — "concurrent writers appear" — is met on day
   one of multi-tenancy; recorded here so the migration needs no further
   ADR. The operator's book is untouched: `paper_trader.py` keeps its
   JSON store (`data/paper_state.json`) exactly as-is.
2. **Per-tenant kill switch = one `KillSwitchState` row per tenant
   keyspace via a tenant-scoped Repository.** The existing `KillSwitch`
   class hardcodes `_SWITCH_ID = "global"`, so namespacing lives in the
   repository keyspace, NOT in the class — one `KillSwitch` instance per
   tenant, each wrapping a repository scoped to that tenant's keyspace.
   The row is **created at deployment provisioning**, which changes the
   absence semantics deliberately: `is_engaged()` maps
   `EntityNotFoundError` to False ("never engaged yet"), which is correct
   pre-provisioning but a silent disengage after it — so the tenant-scoped
   repository surfaces a missing row for a provisioned tenant as a
   `StorageError`-class failure, which `is_engaged()` already treats as
   engaged (unreadable = blocked, Constitution Part V zero-exception
   fail-closed). A **separate platform-global switch instance** (its own
   keyspace) halts every tenant at once. Both switches sit in every gate
   stack — checked at the top of every `dsl_cycle` run and before every
   simulated or live order (paper via the cycle, live via tenant +
   platform `KillSwitchGate` in the per-tenant `CompositeGate`, §3.7).
3. **The algotrader DSL cycle: `quantos_core.paper.run_cycle` is NOT
   reused.** It hardcodes the operator's momentum policy: Friday-only
   rebalance with weekend catch-up (`last_rebalance_date` vs. computed
   last Friday), forced full liquidation on a confirmed bear regime
   (`queue_cash_exit`), a single scalar `stop_loss_pct` parameter, and a
   `market_uptrend` input requiring index data (^NSEI) the bhavcopy path
   cannot supply per ADR-045, with the yfinance path quarantined per
   ADR-044. A DSL strategy trading daily under its own risk block cannot
   be expressed through it. Instead, a new small `dsl_cycle` orchestrator
   in `algotrader/backend/domain/` composes the same ADR-037 pure
   transitions (`fill_pending`, `queue_stop_losses`, `queue_rebalance`)
   plus one new algotrader-owned pure transition for the target-profit
   exit (`target_pct` — no composed part implements it; AT-003 work). It
   honors the DSL schedule block, applies stop-loss and target exits, and
   has **no regime/^NSEI dependency**. It preserves `run_cycle`'s
   load-bearing ordering: kill switches → same-day idempotence guard →
   T+1 fills persisted before slow work → exits → scheduled entries →
   persist.
4. **Worker isolation.** Paper: a **shared worker pool** with
   per-invocation time limits and worker recycling runs the nightly EOD
   fan-out (one `dsl_cycle` per active deployment). This is a **recorded
   deviation from doc D rule 1** ("one user's crash/error must never
   affect another's trades" — separate processes/queues per deployment).
   Accepted failure modes: a poison-pill deployment or hang can consume a
   worker slot and **delay co-tenants' EOD cycles** — it can never corrupt
   their state (per-tenant keyspaces; a tenant failure is caught, alerted,
   and never blocks the fan-out). Acceptable because paper cycles are
   EOD-batch with a whole night of slack, not intraday. **Upgrade
   trigger:** the fan-out failing to complete before the next session's
   open, or any incident where one tenant's hang materially delays
   others' cycles ⇒ move paper to per-deployment queues. Live: **full
   per-deployment worker process** — doc D rule 1 honored in full where
   money moves; activates at AT-010.
5. **Platform tenant-account limits are fixed platform policy, recorded
   once here — NOT per-customer-tunable.** Single-name exposure cap
   (enforced by `PositionLimitGate` per tenant) and the per-user rate cap
   of <10 orders/sec (`RateCapGate`, the SEBI-derived legal rule from doc
   A/D). Because these are product policy in this ADR and not tunable
   thresholds, **ADR-025's threshold governance for the operator's book
   is untouched** — Part V config-default governance continues to apply
   only there. The DSL's `max_positions` is schema-bounded so equal-weight
   sizing can never exceed the platform single-name limit, and the builder
   validates the conflict at save time (F-review finding, doc F §3.4).

## Consequences

- Tenant isolation is structural at the state layer (keyspaces) from day
  one; process-level isolation is graded by stakes — batch paper shares,
  live money does not.
- A provisioning bug that skips kill-switch row creation now fails
  closed and loud (StorageError-class alarm) instead of trading with a
  silently absent switch.
- `paper.run_cycle`, the momentum strategy, and the operator's validation
  account are untouched; `dsl_cycle` is additive in `algotrader/`, so
  reverting is deleting the product tree (ADR-046 boundary).
- Changing a platform tenant limit is a product-policy amendment to this
  ADR, not an ADR-025 threshold change.
