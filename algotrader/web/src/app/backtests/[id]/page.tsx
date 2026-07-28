"use client";

import { use, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import { authedFetch } from "@/lib/api";

type Trade = {
  date: string;
  side: string;
  ticker: string;
  shares: number;
  price: number;
  reason: string;
};

type Detail = {
  id: string;
  strategy_id: string | null;
  strategy_name: string | null;
  status: "queued" | "running" | "done" | "failed";
  start_date: string;
  end_date: string;
  initial_capital: number;
  metrics: Record<string, number> | null;
  equity: [string, number][] | null;
  trades: Trade[] | null;
  error: string | null;
};

const chartConfig = {
  value: { label: "Portfolio value", color: "var(--chart-1)" },
} satisfies ChartConfig;

const REASON_LABEL: Record<string, string> = {
  stop_loss: "stop loss",
  target: "target hit",
  rebalance_exit: "sell rule",
  rebalance_entry: "buy rule",
  bear_market_exit: "exit all",
};

function inr(value: number): string {
  return value.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

export default function BacktestResultPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deploying, setDeploying] = useState(false);

  async function paperTrade() {
    if (!detail?.strategy_id) return;
    setDeploying(true);
    try {
      const response = await authedFetch("/backend/api/deployments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          strategy_id: detail.strategy_id,
          capital: detail.initial_capital,
        }),
      });
      if (!response) {
        router.replace("/login");
        return;
      }
      if (!response.ok) {
        toast.error("Could not start paper trading. Please try again.");
        return;
      }
      const created = await response.json();
      toast.success("Paper trading started — first update after the next market close.");
      router.push(`/deployments/${created.id}`);
    } catch {
      toast.error("Could not reach AlgoTrader. Check your connection and try again.");
    } finally {
      setDeploying(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    async function poll() {
      try {
        const response = await authedFetch(`/backend/api/backtests/${id}`);
        if (cancelled) return;
        if (!response) {
          router.replace("/login");
          return;
        }
        if (response.status === 404) {
          setError("This backtest does not exist (or is not yours).");
          return;
        }
        if (!response.ok) {
          setError("Could not load the backtest. Please refresh to try again.");
          return;
        }
        const data: Detail = await response.json();
        setDetail(data);
        if (data.status === "queued" || data.status === "running") {
          timer = setTimeout(poll, 2500);
        }
      } catch {
        if (!cancelled) setError("Could not reach AlgoTrader. Check your connection and refresh.");
      }
    }

    void poll();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [id, router]);

  const equityData = useMemo(
    () => (detail?.equity ?? []).map(([date, value]) => ({ date, value })),
    [detail?.equity],
  );

  const monthly = useMemo(() => {
    const points = detail?.equity ?? [];
    const lastOfMonth = new Map<string, number>();
    for (const [date, value] of points) lastOfMonth.set(date.slice(0, 7), value);
    const months = [...lastOfMonth.entries()];
    const rows: { month: string; returnPct: number }[] = [];
    for (let i = 1; i < months.length; i++) {
      rows.push({
        month: months[i][0],
        returnPct: (months[i][1] / months[i - 1][1] - 1) * 100,
      });
    }
    return rows;
  }, [detail?.equity]);

  if (error) {
    return (
      <main className="mx-auto max-w-2xl px-6 py-10">
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
        <Link href="/strategies" className="mt-3 inline-block text-sm underline">
          Back to your strategies
        </Link>
      </main>
    );
  }

  if (!detail) {
    return (
      <main className="mx-auto max-w-4xl px-6 py-10">
        <p className="text-sm text-muted-foreground">Loading backtest…</p>
      </main>
    );
  }

  if (detail.status === "queued" || detail.status === "running") {
    return (
      <main className="mx-auto grid max-w-2xl gap-4 px-6 py-10 text-center">
        <h1 className="text-xl font-semibold">Running your backtest…</h1>
        <p className="text-sm text-muted-foreground">
          Testing “{detail.strategy_name}” on {detail.start_date} → {detail.end_date}. This
          usually takes under a minute — the page updates by itself.
        </p>
        <div className="mx-auto h-1.5 w-48 overflow-hidden rounded bg-muted">
          <div className="h-full w-1/3 animate-pulse rounded bg-primary" />
        </div>
      </main>
    );
  }

  if (detail.status === "failed") {
    return (
      <main className="mx-auto grid max-w-2xl gap-3 px-6 py-10">
        <h1 className="text-xl font-semibold">This backtest could not finish</h1>
        <p className="text-sm text-muted-foreground">
          Something went wrong on our side while running your rules. Your strategy is fine.
        </p>
        {detail.strategy_id && (
          <Link href={`/strategies/${detail.strategy_id}/backtest`} className="text-sm underline">
            Try again
          </Link>
        )}
      </main>
    );
  }

  const metrics = detail.metrics ?? {};
  const tiles: { label: string; value: string; hint?: string }[] = [
    {
      label: "Total return",
      value: `${(metrics.total_return_pct ?? 0) >= 0 ? "+" : ""}${(metrics.total_return_pct ?? 0).toFixed(1)}%`,
    },
    { label: "CAGR", value: `${(metrics.cagr_pct ?? 0).toFixed(1)}%`, hint: "yearly growth rate" },
    { label: "Sharpe", value: (metrics.sharpe ?? 0).toFixed(2), hint: "return per unit of risk" },
    {
      label: "Max drawdown",
      value: `${(metrics.max_drawdown_pct ?? 0).toFixed(1)}%`,
      hint: "worst peak-to-trough dip",
    },
    { label: "Win rate", value: `${(metrics.win_rate_pct ?? 0).toFixed(0)}%` },
    { label: "Trades", value: `${metrics.num_trades ?? 0}` },
    { label: "Final value", value: `₹${inr(metrics.final_value ?? 0)}` },
  ];

  return (
    <main className="mx-auto grid w-full max-w-4xl gap-8 px-6 py-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            {detail.strategy_name ?? "Backtest"} — results
          </h1>
          <p className="text-sm text-muted-foreground">
            {detail.start_date} → {detail.end_date}, starting with ₹{inr(detail.initial_capital)}
          </p>
        </div>
        {detail.strategy_id && (
          <Button onClick={() => void paperTrade()} disabled={deploying}>
            {deploying ? "Starting…" : "Paper trade this strategy"}
          </Button>
        )}
      </div>

      <section aria-label="Key metrics" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {tiles.map((tile) => (
          <Card key={tile.label}>
            <CardHeader className="p-4 pb-1">
              <CardDescription>{tile.label}</CardDescription>
              <CardTitle className="text-xl tabular-nums">{tile.value}</CardTitle>
            </CardHeader>
            {tile.hint && (
              <CardContent className="p-4 pt-0 text-xs text-muted-foreground">
                {tile.hint}
              </CardContent>
            )}
          </Card>
        ))}
      </section>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Portfolio value over time</CardTitle>
        </CardHeader>
        <CardContent>
          <ChartContainer config={chartConfig} className="h-72 w-full">
            <LineChart data={equityData} margin={{ left: 12, right: 12 }}>
              <CartesianGrid vertical={false} strokeOpacity={0.35} />
              <XAxis
                dataKey="date"
                tickLine={false}
                axisLine={false}
                minTickGap={48}
                tickFormatter={(d: string) => d.slice(0, 7)}
              />
              <YAxis
                tickLine={false}
                axisLine={false}
                width={72}
                tickFormatter={(v: number) => `₹${inr(v)}`}
              />
              <ChartTooltip
                cursor={{ strokeDasharray: "3 3" }}
                content={<ChartTooltipContent formatter={(v) => `₹${inr(Number(v))}`} />}
              />
              <Line
                dataKey="value"
                type="monotone"
                stroke="var(--color-value)"
                strokeWidth={2}
                dot={false}
              />
            </LineChart>
          </ChartContainer>
        </CardContent>
      </Card>

      <div className="grid gap-8 md:grid-cols-2">
        <section aria-label="Monthly returns">
          <h2 className="mb-3 text-lg font-medium">Monthly returns</h2>
          {monthly.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              The test window is shorter than two month-ends.
            </p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1.5 font-normal">Month</th>
                  <th className="py-1.5 text-right font-normal">Return</th>
                </tr>
              </thead>
              <tbody>
                {monthly.map((row) => (
                  <tr key={row.month} className="border-b last:border-0">
                    <td className="py-1.5">{row.month}</td>
                    <td className="py-1.5 text-right tabular-nums">
                      {row.returnPct >= 0 ? "+" : ""}
                      {row.returnPct.toFixed(2)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <section aria-label="Trades">
          <h2 className="mb-3 text-lg font-medium">Trades ({detail.trades?.length ?? 0})</h2>
          {(detail.trades?.length ?? 0) === 0 ? (
            <p className="text-sm text-muted-foreground">
              Your rules never triggered in this window — try a longer range or looser rules.
            </p>
          ) : (
            <div className="max-h-96 overflow-y-auto rounded-lg border">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-background">
                  <tr className="border-b text-left text-muted-foreground">
                    <th className="p-2 font-normal">Date</th>
                    <th className="p-2 font-normal">Side</th>
                    <th className="p-2 font-normal">Stock</th>
                    <th className="p-2 text-right font-normal">Price</th>
                    <th className="p-2 font-normal">Why</th>
                  </tr>
                </thead>
                <tbody>
                  {(detail.trades ?? []).map((trade, i) => (
                    <tr key={i} className="border-b last:border-0">
                      <td className="p-2 whitespace-nowrap">{trade.date}</td>
                      <td className="p-2">{trade.side}</td>
                      <td className="p-2">{trade.ticker}</td>
                      <td className="p-2 text-right tabular-nums">₹{trade.price.toFixed(2)}</td>
                      <td className="p-2">{REASON_LABEL[trade.reason] ?? trade.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <footer className="rounded-lg border bg-muted/30 p-4 text-xs text-muted-foreground">
        <p className="font-medium">How to read this</p>
        <ul className="mt-1 list-inside list-disc space-y-0.5">
          <li>Prices are official NSE end-of-day closes, adjusted for bonuses and splits; history starts 2024-07-01.</li>
          <li>The stock list is today&apos;s Nifty 500 — companies that left the index earlier are not simulated (this can flatter results).</li>
          <li>Costs use delivery (CNC) brokerage economics; orders fill at the next session&apos;s close.</li>
          <li>Past results never guarantee future returns.</li>
        </ul>
      </footer>
    </main>
  );
}
