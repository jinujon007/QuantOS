// TypeScript mirror of the DSL v1 document (algotrader/backend/domain/dsl.py).
// The server schema is the only real validator — these types shape the
// builder UI and its client-side hints; the backend re-validates everything.

export type IndicatorType = "SMA" | "EMA" | "RSI" | "MACD" | "BOLLINGER" | "DONCHIAN";
export type Component = "line" | "signal" | "histogram" | "upper" | "middle" | "lower";
export type Op = "crossover" | "crossunder" | ">" | "<" | ">=" | "<=";

// std_mult (Bollinger width) and MACD fast/slow/signal_period exist in the
// server schema but are deliberately not exposed in the v1 builder — the
// server defaults (2.0 and 12/26/9) apply.
export type IndicatorSpec = {
  type: IndicatorType;
  period: number;
  component?: Component;
};

export type Operand =
  | { indicator: IndicatorSpec }
  | { price: true }
  | { value: number };

export type Condition = { left: Operand; op: Op; right: Operand };

export type ConditionGroup = { all: Condition[] } | { any: Condition[] };

export type StrategyDoc = {
  dsl_version: "1.0";
  name: string;
  universe: { source: "pit_index"; index: "NIFTY50" | "NIFTY100" | "NIFTY500" };
  entry: ConditionGroup;
  exit: ConditionGroup;
  risk: {
    stop_loss_pct: number;
    target_pct: number | null;
    position_sizing: { method: "equal_weight"; max_positions: number };
    max_deployed_pct: number;
  };
  schedule: {
    frequency: "daily" | "weekly";
    days: ("MON" | "TUE" | "WED" | "THU" | "FRI")[];
  };
};

export type StrategyRecord = {
  id: string;
  name: string;
  doc: StrategyDoc;
  created_at: string;
  updated_at: string;
};

// Plain-language surface — no jargon reaches the user unexplained.
export const INDICATOR_INFO: Record<
  IndicatorType,
  { label: string; blurb: string; components?: { value: Component; label: string }[] }
> = {
  SMA: { label: "Average price (SMA)", blurb: "Average closing price over the last N days." },
  EMA: {
    label: "Fast average (EMA)",
    blurb: "Like the average price, but reacts faster to recent moves.",
  },
  RSI: {
    label: "Momentum meter (RSI)",
    blurb: "0–100. Low means oversold (beaten down), high means overbought.",
  },
  MACD: {
    label: "Trend-shift detector (MACD)",
    blurb: "Compares fast and slow averages to spot trend changes.",
    components: [
      { value: "line", label: "MACD line" },
      { value: "signal", label: "Signal line" },
      { value: "histogram", label: "Histogram" },
    ],
  },
  BOLLINGER: {
    label: "Price channel (Bollinger)",
    blurb: "A band around the average price; touching a band can signal stretch.",
    components: [
      { value: "upper", label: "Upper band" },
      { value: "middle", label: "Middle" },
      { value: "lower", label: "Lower band" },
    ],
  },
  DONCHIAN: {
    label: "Breakout channel (Donchian)",
    blurb: "The highest and lowest prices of recent days — classic breakout signal.",
    components: [
      { value: "upper", label: "Recent high" },
      { value: "lower", label: "Recent low" },
    ],
  },
};

export const REASON_LABEL: Record<string, string> = {
  stop_loss: "stop loss",
  target: "target hit",
  rebalance_exit: "sell rule",
  rebalance_entry: "buy rule",
  bear_market_exit: "exit all",
};

// Indian digit grouping (1,00,000) — rupee amounts are always whole.
export function inr(value: number): string {
  return value.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

export const OP_INFO: { value: Op; label: string }[] = [
  { value: "crossover", label: "crosses above" },
  { value: "crossunder", label: "crosses below" },
  { value: ">", label: "is above" },
  { value: "<", label: "is below" },
  { value: ">=", label: "is at least" },
  { value: "<=", label: "is at most" },
];

export const SINGLE_NAME_CAP = 0.15; // deliberate mirror of ADR-048 (server re-validates)

export function capBreached(maxDeployedPct: number, maxPositions: number): boolean {
  return maxDeployedPct / maxPositions > SINGLE_NAME_CAP + 1e-9;
}

export function emptyCondition(): Condition {
  return {
    left: { indicator: { type: "RSI", period: 14 } },
    op: "<",
    right: { value: 30 },
  };
}

export function defaultDoc(): StrategyDoc {
  return {
    dsl_version: "1.0",
    name: "",
    universe: { source: "pit_index", index: "NIFTY500" },
    entry: { all: [emptyCondition()] },
    exit: { any: [{ left: { indicator: { type: "RSI", period: 14 } }, op: ">", right: { value: 70 } }] },
    risk: {
      stop_loss_pct: 0.05,
      target_pct: null,
      position_sizing: { method: "equal_weight", max_positions: 10 },
      max_deployed_pct: 1.0,
    },
    schedule: { frequency: "daily", days: ["MON", "TUE", "WED", "THU", "FRI"] },
  };
}

// Tolerate a null-valued unused mode: the server omits it, but rows written
// before that fix still carry {"all": null, "any": [...]}.
export function groupConditions(group: ConditionGroup): Condition[] {
  const g = group as { all?: Condition[] | null; any?: Condition[] | null };
  return g.all ?? g.any ?? [];
}

export function groupMode(group: ConditionGroup): "all" | "any" {
  const g = group as { all?: Condition[] | null };
  return g.all ? "all" : "any";
}

export function makeGroup(mode: "all" | "any", conditions: Condition[]): ConditionGroup {
  return mode === "all" ? { all: conditions } : { any: conditions };
}
