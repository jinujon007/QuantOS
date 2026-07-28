# G — Strategy DSL v1: Exact Semantics

**Status:** Normative (ADR-049). Every rule here is pinned by a hand-computed test in `tests/algotrader/test_indicators.py`, `test_dsl_schema.py`, or `test_dsl_eval.py`. A semantics change is a `dsl_version` bump, never a silent edit.
**Data:** all indicators compute on **corporate-action-adjusted daily closes** (BhavcopyPriceProvider). O/H/L, volume, intraday: not in v1 (F §2 row 2).

## 1. Indicators

| Indicator | Definition | Components | Warm when |
|-----------|------------|------------|-----------|
| SMA(p) | rolling mean of last p closes | — | p closes |
| EMA(p) | exponential mean, α = 2/(p+1), seeded at first close (`adjust=False`) | — | p closes (NaN before, even though the recursion starts earlier) |
| RSI(p) | Wilder: gains/losses = ±clipped close deltas; averages smoothed with α = 1/p seeded at first delta; RSI = 100·g/(g+l); **all-loss-free window ⇒ 100 exactly** | — | p+1 closes (p deltas) |
| MACD(fast, slow, signal) | line = EMA(fast) − EMA(slow); signal = EMA(signal) of the warm line; histogram = line − signal. Defaults 12/26/9 when unset | `line`, `signal`, `histogram` (mandatory) | slow closes (line); slow+signal−1 (signal/histogram) |
| BOLLINGER(p, std_mult) | middle = SMA(p); bands = middle ± std_mult·σ where σ is **population** std (ddof=0) of the window. Default std_mult 2.0 | `upper`, `middle`, `lower` (mandatory) | p closes |
| DONCHIAN(p) | max/min of the **prior** p closes (window shifted by 1 bar) — `close > DONCHIAN(p).upper` is a true breakout, never a self-comparison | `upper`, `lower` (mandatory) | p+1 closes |

Parameter bounds: every period 2–100 (until the bhavcopy backfill lands, F §3.5); std_mult 1.0–3.0.

## 2. Conditions

- Operands: indicator, `price` (the adjusted close itself), or a constant. Left side must be a series (indicator/price).
- Comparison ops `>` `<` `>=` `<=`: evaluated at the as_of bar. Strict — a value exactly equal to the threshold does not fire `>` or `<`. There is no `==` in v1.
- `crossover`: fires iff `prev_left ≤ prev_right` AND `left > right` on the as_of bar (strictly crossed on this bar). `crossunder` mirrors it. Both sides must be series.
- **NaN rule (fail-closed):** if any operand value involved — current, or previous for cross ops — is NaN (warm-up, missing data), the condition is **False**. No signal on insufficient data, ever.
- Groups: `all` (AND) or `any` (OR) over 1–10 conditions; exactly one mode; no nesting in v1.

## 3. Selection & sizing (per evaluation)

1. **Kept:** current holdings whose **exit** group is NOT satisfied, alphabetical. A holding is never force-sold because `max_positions` was lowered — kept holdings may exceed the cap (weights just shrink).
2. **Entries:** non-held tickers whose **entry** group IS satisfied fill remaining `max_positions` slots in **alphabetical ticker order** (deterministic tiebreak).
3. **Weights:** equal weight = `min((max_deployed_pct / (1 + buy_cost_rate)) / n_selected, 15%)` — the buy-side cost headroom means the debit including costs equals deployable capital, so the last order is never dropped for insufficient cash (the TD-017 lesson). The per-name clamp is the ADR-048 platform cap: dividing by `n_selected` alone breaches it whenever fewer tickers signal than there are slots (one candidate ⇒ ~100% in one name), so the unallocated remainder stays in cash. *(Revised 2026-07-28 — the original rule divided by `n_selected` unconditionally, which contradicted the ADR-048 claim that schema bounds make the cap unbreachable.)*
4. **Stance:** selected nonempty ⇒ `rebalance`; empty with positions held ⇒ `cash` (liquidate); empty with nothing held ⇒ `hold` (do nothing).
5. Platform cap (ADR-048): the schema rejects any doc where `max_deployed_pct / max_positions > 15%`.

Stop-loss (`stop_loss_pct` below entry) and target (`target_pct` above entry) execute in the cycle/backtest transitions (AT-003/AT-006), not in this evaluator — they act on the book, not on signals.

## 4. Schedule

`frequency: daily` evaluates every listed trading day; `weekly` evaluates on the last listed day of each ISO week that is a trading day. Days ⊆ MON–FRI. Intraday timing does not exist in v1 — evaluation is EOD, orders fill T+1 at next session close.
