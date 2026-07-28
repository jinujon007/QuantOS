---
type: adr
number: 049
date: 2026-07-28
status: accepted (2026-07-28)
supersedes: none
---

# ADR-049 — Strategy DSL v1: Versioned JSON Document, Deterministic Interpreter

## Decision

1. **A strategy is a versioned JSON document (`dsl_version: "1.0"`), never
   code.** The builder outputs the document; a pure, deterministic
   interpreter in `algotrader/backend/domain/` evaluates it. No user code
   execution ever — there is no sandboxing problem because there is
   nothing to sandbox.
2. **Indicator set v1 (6, all close-computable — F §2 row 2):** SMA, EMA,
   RSI, MACD, Bollinger Bands, Donchian channel, **all computed on
   adjusted closes only** and labelled "close-based". The bhavcopy parser
   keeps close/prev_close/volume, and `BhavcopyPriceProvider` /
   `StrategyContext` serve close frames only — O/H/L, ATR, daily VWAP,
   and volume conditions are v1.1 behind an explicit data-path work item
   (extend parsing + CA adjustment + validation, surface an adjusted
   volume series). Multi-output indicators take a **mandatory
   `component` key**: `MACD: line|signal|histogram`;
   `BOLLINGER: upper|middle|lower`; `DONCHIAN: upper|lower` — doc C's
   "breakout" = `close > DONCHIAN(20).upper`, provably expressible.
   Indicators are pure functions in
   `algotrader/backend/domain/indicators.py`, `as_of`-parameterized, no
   I/O (pattern: `quantos_core/factors/momentum.py`).
3. **Conditions:** `crossover`, `crossunder`, `>`, `<`, `>=`, `<=`
   between indicator/price/constant operands, combined under `all`/`any`
   blocks in `entry`/`exit`. Cut from v1: `==` (floats), volume operands,
   and the universe filter sub-language — **universe = PIT index choice
   only** (`{"source": "pit_index", "index": ...}`). Schedule block:
   trading-day filters only (daily frequency + weekday list).
4. **Risk block:** `stop_loss_pct`, `target_pct`, equal-weight sizing
   with schema-bounded `max_positions` (bounded so equal weight can never
   exceed the platform single-name limit, ADR-048; builder validates the
   conflict at save time), and `max_deployed_pct`. Sizing divides
   deployable capital by **`(1 + buy cost rate)`** so the last position
   is never dropped for cost headroom — the TD-017 lesson, documented in
   the semantics doc. **Trailing stop is cut from v1**: it needs
   per-position high-water state no composed part carries; v1.1 with the
   algotrader position model extension.
5. **The evaluation context is algotrader-owned and holdings-aware.**
   `quantos_core/strategies/base.py`'s `StrategyContext` carries closes
   only — no positions — so exit rules ("sell what I hold when RSI > 70")
   cannot run through the bare `Strategy` Protocol. The interpreter
   receives `DslContext(as_of, closes, holdings, entry_prices)` from the
   algotrader cycle/backtest loop and emits a `TargetWeights`-compatible
   target, **reusing the quantos_core type and its validation**
   (stance rules, positive weights, sum ≤ 1.0).
6. **Semantics doc with pinned tests (ADR-043 discipline):** every
   operator and indicator gets its exact definition written at one
   definition site, with hand-computed values pinned by test — the
   `tools/paper_metrics.py` template. **Determinism is a product
   feature:** same DSL document + same data range ⇒ byte-identical
   result, CI-gated.
7. **Schema validation is the security boundary for user input:** JSON
   Schema + pydantic with `extra="forbid"` (fail-closed like
   `MomentumParams`), bounded parameter ranges (indicator periods capped
   ≤100 until the archive backfill to ~2024-07 lands — F §3.5), and a
   max condition depth.

## Normative example (F §3.4)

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

## Alternatives considered

- **User-supplied Python (sandboxed).** Rejected: sandboxing user code
  on a money-adjacent platform is an unbounded security project; a
  closed JSON vocabulary makes the entire input surface schema-checkable.
- **Reuse the bare `Strategy` Protocol as the contract.** Rejected:
  `StrategyContext` has no holdings, so exits are inexpressible; wrapping
  the DSL behind it would smuggle state through a side channel.
- **Serve O/H/L/volume now for the full Master-Prompt indicator list.**
  Rejected: that is a QuantOS data-path change (parse + adjust +
  validate) out of MVP scope — deferred to v1.1 per F §2 row 2.

## Consequences

- The DSL document is the single builder-to-engine contract; it is
  snapshotted immutably on every backtest row (F §3.5), so reproducibility
  needs no versioning UI.
- Any new indicator, operand type, or risk feature requires a
  `dsl_version` bump plus semantics-doc + pinned-test additions before
  the schema admits it.
- Interpreter output stays plug-compatible with everything downstream of
  `TargetWeights` (ADR-037 transitions, gates, engines) without touching
  quantos_core.
