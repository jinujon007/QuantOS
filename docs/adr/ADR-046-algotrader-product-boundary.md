---
type: adr
number: 046
date: 2026-07-28
status: accepted  # Accepted (2026-07-28) — filed at AT-000 build start per F §3.2
supersedes: none
---

# ADR-046 — AlgoTrader Product Boundary

## Status

Accepted (2026-07-28)

## Context

The AlgoTrader commercial product (venture docs A–E, technical design
F) is built as a consumer of quantos_core — never a modification of it
(doc D + Constitution). Four boundary questions must be settled before
the first product commit: where the code lives, what may import what,
how a second backtest engine coexists with ADR-021's frozen
`momentum_backtest.py`, and how background jobs run without violating
the Constitution's message-bus Non-Goal. Source of truth: F §2 rows
1/7, §3.1, §3.2, §3.9.

## Decision

1. **Home: `algotrader/` top-level sibling directory in this repo.**
   Same leaf-consumer pattern as `api/`, `research/`, `tools/`
   (ADR-031). Monorepo, not a separate repo: quantos_core is not
   published as a package, one operator, one CI — ADR-002 (one repo)
   is respected and extended, not reversed.

2. **Import-matrix extension.** Outbound: `algotrader` may import
   quantos_core **public surfaces**, its own code, and third-party
   dependencies — nothing else. Inbound ban is **repo-wide**: nothing
   outside `algotrader/` — any tree, including `quantos_core/`,
   `api/`, `research/`, `tools/`, `tests/quantos_core/` — may import
   `algotrader`. Enforced two ways: a new
   `tests/algotrader/test_import_boundaries.py` for the outbound
   matrix, and `"algotrader"` added to `FORBIDDEN_TOP_LEVEL` in
   `tests/quantos_core/test_import_boundaries.py` for the inbound ban.

3. **Second backtest engine, recorded against ADR-021.** The frozen
   engine (`momentum_backtest.py`) is retained untouched — ADR-021
   stands; behavioral edits would restart the 13-week validation
   clock. A new engine is built anyway because no reusable engine
   exists: the frozen script is the only backtester, and it is
   unmodifiable (module-level constants, yfinance cache) — F §2 row 1.
   The new engine (`algotrader/backend/domain/backtest.py`)
   **composes** quantos_core parts: `BhavcopyPriceProvider` (adjusted,
   validated, fail-closed closes — ADR-045), the ADR-037 accounting
   pure transitions, and the single `CostModel` port. No math is
   duplicated; this is the sanctioned consumer pattern (ADR-031/034),
   not a fork.

4. **Jobs: Postgres-backed queue, inside the message-bus Non-Goal.**
   A `jobs` table claimed via `SELECT … FOR UPDATE SKIP LOCKED` with a
   worker poll loop. No Redis, no broker — the Constitution's "no
   message broker" Non-Goal is honored, not reversed; MVP load
   (backtest requests + one nightly fan-out) meets no reversal trigger
   (F §2 row 7). Stated upgrade trigger: sustained queue depth or
   sub-minute latency needs → revisit with its own future ADR.

5. **Coverage floor:** 90% lines on `algotrader/backend/domain`
   (matches the Constitution's pure-math bar), 80% elsewhere in
   `algotrader/backend`.

## Consequences

- AT-000 ships the skeleton, the extended boundary tests, and CI: the
  boundary test goes red if any non-algotrader tree imports
  `algotrader`.
- quantos_core's frozen surfaces and the operator's validation loop
  (`paper_trader.py`, `momentum_backtest.py`) are structurally
  unreachable from product code changes — the product cannot restart
  the validation clock.
- One less service and credential store in MVP ops (no Redis); the
  cost is polling latency, acceptable for EOD-cadence work.
- Backtest correctness inherits quantos_core's tested parts; only
  algotrader-domain additions (DSL loop, target-profit exit) need new
  pinned tests under the 90% floor.
