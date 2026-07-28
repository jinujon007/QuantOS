"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { authedFetch } from "@/lib/api";

type Detail = {
  id: string;
  name: string;
  status: "active" | "stopped";
  capital: number;
  current_value: number;
  last_cycled: string | null;
  cash: number;
  positions: { ticker: string; shares: number; entry_price: number }[];
  pending_orders: { side: string; ticker: string; reason: string; queued_on: string }[];
  equity: [string, number][];
  events: { at: string; kind: string; detail: Record<string, unknown> }[];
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

function eventLine(event: Detail["events"][number]): string {
  const d = event.detail;
  switch (event.kind) {
    case "fill":
      return `${d.side} ${d.ticker} @ ₹${Number(d.price).toFixed(2)} (${REASON_LABEL[String(d.reason)] ?? d.reason})`;
    case "cycle":
      return `Day closed — portfolio ₹${inr(Number(d.value))}`;
    case "halt":
      return `Halted: ${d.reason}`;
    case "error":
      return "Problem running your strategy — we're looking into it.";
    default:
      return event.kind;
  }
}

export default function DeploymentDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmStop, setConfirmStop] = useState(false);
  const [stopping, setStopping] = useState(false);

  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await authedFetch(`/backend/api/deployments/${id}`);
        if (cancelled) return;
        if (!response) {
          router.replace("/login");
          return;
        }
        if (response.status === 404) {
          setError("This deployment does not exist (or is not yours).");
          return;
        }
        if (!response.ok) {
          setError("Could not load this deployment. Please refresh to try again.");
          return;
        }
        setDetail(await response.json());
      } catch {
        if (!cancelled) setError("Could not reach AlgoTrader. Check your connection and refresh.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id, router, refreshKey]);

  async function stop() {
    setStopping(true);
    try {
      const response = await authedFetch(`/backend/api/deployments/${id}/stop`, {
        method: "POST",
      });
      if (!response) {
        router.replace("/login");
        return;
      }
      if (!response.ok) {
        toast.error("Could not stop the strategy. Please try again.");
        return;
      }
      toast.success("Strategy stopped. No further orders will be placed.");
      setConfirmStop(false);
      setRefreshKey((k) => k + 1);
    } catch {
      toast.error("Could not reach AlgoTrader. Check your connection and try again.");
    } finally {
      setStopping(false);
    }
  }

  if (error) {
    return (
      <main className="mx-auto max-w-2xl px-6 py-10">
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
        <Link href="/deployments" className="mt-3 inline-block text-sm underline">
          Back to paper trading
        </Link>
      </main>
    );
  }
  if (!detail) {
    return (
      <main className="mx-auto max-w-4xl px-6 py-10">
        <p className="text-sm text-muted-foreground">Loading…</p>
      </main>
    );
  }

  const pnl = detail.current_value - detail.capital;
  const equityData = detail.equity.map(([date, value]) => ({ date, value }));

  return (
    <main className="mx-auto grid w-full max-w-4xl gap-8 px-6 py-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
            {detail.name}
            <Badge variant={detail.status === "active" ? "default" : "secondary"}>
              {detail.status}
            </Badge>
          </h1>
          <p className="text-sm text-muted-foreground">
            {detail.last_cycled
              ? `Updated after the ${detail.last_cycled} close`
              : "Waiting for the first market close — your first update lands then."}
          </p>
        </div>
        {detail.status === "active" && (
          <Button variant="destructive" onClick={() => setConfirmStop(true)}>
            Stop strategy
          </Button>
        )}
      </div>

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Card>
          <CardHeader className="p-4">
            <p className="text-sm text-muted-foreground">Portfolio value</p>
            <CardTitle className="text-xl tabular-nums">₹{inr(detail.current_value)}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="p-4">
            <p className="text-sm text-muted-foreground">Profit / loss</p>
            <CardTitle className="text-xl tabular-nums">
              {pnl >= 0 ? "+" : "-"}₹{inr(Math.abs(pnl))}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="p-4">
            <p className="text-sm text-muted-foreground">Cash</p>
            <CardTitle className="text-xl tabular-nums">₹{inr(detail.cash)}</CardTitle>
          </CardHeader>
        </Card>
      </section>

      {equityData.length >= 2 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Portfolio value over time</CardTitle>
          </CardHeader>
          <CardContent>
            <ChartContainer config={chartConfig} className="h-56 w-full">
              <LineChart data={equityData} margin={{ left: 12, right: 12 }}>
                <CartesianGrid vertical={false} strokeOpacity={0.35} />
                <XAxis dataKey="date" tickLine={false} axisLine={false} minTickGap={48} />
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
      )}

      <div className="grid gap-8 md:grid-cols-2">
        <section aria-label="Holdings">
          <h2 className="mb-3 text-lg font-medium">Holdings ({detail.positions.length})</h2>
          {detail.positions.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Nothing held right now — your rules decide when to buy.
            </p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1.5 font-normal">Stock</th>
                  <th className="py-1.5 text-right font-normal">Shares</th>
                  <th className="py-1.5 text-right font-normal">Bought at</th>
                </tr>
              </thead>
              <tbody>
                {detail.positions.map((position) => (
                  <tr key={position.ticker} className="border-b last:border-0">
                    <td className="py-1.5">{position.ticker}</td>
                    <td className="py-1.5 text-right tabular-nums">
                      {position.shares.toFixed(2)}
                    </td>
                    <td className="py-1.5 text-right tabular-nums">
                      ₹{position.entry_price.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {detail.pending_orders.length > 0 && (
            <>
              <h3 className="mb-2 mt-4 text-sm font-medium">
                Queued for the next close ({detail.pending_orders.length})
              </h3>
              <ul className="grid gap-1 text-sm text-muted-foreground">
                {detail.pending_orders.map((order, i) => (
                  <li key={i}>
                    {order.side} {order.ticker} ({REASON_LABEL[order.reason] ?? order.reason})
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section aria-label="Activity">
          <h2 className="mb-3 text-lg font-medium">Activity</h2>
          {detail.events.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Activity appears here after each market close.
            </p>
          ) : (
            <ul className="grid max-h-96 gap-2 overflow-y-auto text-sm">
              {detail.events.map((event, i) => (
                <li key={i} className="rounded-lg border p-2">
                  <p>{eventLine(event)}</p>
                  <p className="text-xs text-muted-foreground">
                    {new Date(event.at).toLocaleString()}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <Dialog open={confirmStop} onOpenChange={setConfirmStop}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Stop “{detail.name}”?</DialogTitle>
            <DialogDescription>
              The strategy stops immediately and places no further paper orders. Your
              history stays visible. This cannot be undone — deploy again to restart.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmStop(false)} disabled={stopping}>
              Keep running
            </Button>
            <Button variant="destructive" onClick={() => void stop()} disabled={stopping}>
              {stopping ? "Stopping…" : "Stop now"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  );
}
