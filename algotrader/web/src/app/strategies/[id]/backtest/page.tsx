"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authedFetch } from "@/lib/api";
import type { StrategyRecord } from "@/lib/dsl";

const ARCHIVE_FLOOR = "2024-07-01";

type RunSummary = {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  start_date: string;
  end_date: string;
  requested_at: string;
  metrics: { total_return_pct?: number } | null;
};

function yesterdayISO(): string {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  return d.toISOString().slice(0, 10);
}

export default function BacktestRequestPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [strategy, setStrategy] = useState<StrategyRecord | null>(null);
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [startDate, setStartDate] = useState(ARCHIVE_FLOOR);
  const [endDate, setEndDate] = useState(yesterdayISO());
  const [capital, setCapital] = useState(100000);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [sRes, rRes] = await Promise.all([
          authedFetch(`/backend/api/strategies/${id}`),
          authedFetch(`/backend/api/backtests?strategy_id=${id}`),
        ]);
        if (cancelled) return;
        if (!sRes || !rRes) {
          router.replace("/login");
          return;
        }
        if (sRes.status === 404) {
          setError("This strategy does not exist (or is not yours).");
          return;
        }
        if (!sRes.ok || !rRes.ok) {
          setError("Could not load the strategy. Please refresh to try again.");
          return;
        }
        setStrategy(await sRes.json());
        setRuns(await rRes.json());
      } catch {
        if (!cancelled) setError("Could not reach AlgoTrader. Check your connection and refresh.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      const response = await authedFetch("/backend/api/backtests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          strategy_id: id,
          start_date: startDate,
          end_date: endDate,
          initial_capital: capital,
        }),
      });
      if (!response) {
        router.replace("/login");
        return;
      }
      if (response.status === 422) {
        const detail = (await response.json()).detail;
        toast.error(typeof detail === "string" ? detail : "Please check the dates and amount.");
        return;
      }
      if (!response.ok) {
        toast.error("Could not start the backtest. Please try again.");
        return;
      }
      const created = await response.json();
      router.push(`/backtests/${created.id}`);
    } catch {
      toast.error("Could not reach AlgoTrader. Check your connection and try again.");
    } finally {
      setSubmitting(false);
    }
  }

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

  return (
    <main className="mx-auto grid w-full max-w-2xl gap-8 px-6 py-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          {strategy ? `Backtest “${strategy.name}”` : "Backtest"}
        </h1>
        <p className="text-sm text-muted-foreground">
          Test your rules on real past NSE data. Nothing is traded.
        </p>
      </div>

      <Card>
        <CardContent className="pt-6">
          <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-2">
              <Label htmlFor="start">From</Label>
              <Input
                id="start"
                type="date"
                min={ARCHIVE_FLOOR}
                max={yesterdayISO()}
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                required
              />
              <p className="text-xs text-muted-foreground">
                Price history starts {ARCHIVE_FLOOR}.
              </p>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="end">To</Label>
              <Input
                id="end"
                type="date"
                min={startDate}
                max={yesterdayISO()}
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                required
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="capital">Starting money (₹)</Label>
              <Input
                id="capital"
                type="number"
                min={10000}
                max={10000000}
                step={10000}
                value={capital}
                onChange={(e) => setCapital(Number(e.target.value) || 0)}
                onBlur={() =>
                  setCapital(Math.min(10000000, Math.max(10000, capital || 10000)))
                }
                required
              />
            </div>
            <div className="flex items-end">
              <Button type="submit" disabled={submitting || !strategy}>
                {submitting ? "Starting…" : "Run backtest"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <section aria-label="Previous runs" className="grid gap-3">
        <h2 className="text-lg font-medium">Previous runs</h2>
        {runs === null && <p className="text-sm text-muted-foreground">Loading…</p>}
        {runs !== null && runs.length === 0 && (
          <p className="text-sm text-muted-foreground">
            No backtests yet — run your first one above.
          </p>
        )}
        {(runs ?? []).map((run) => (
          <Link key={run.id} href={`/backtests/${run.id}`}>
            <Card className="transition-colors hover:bg-muted/50">
              <CardHeader className="py-4">
                <CardTitle className="flex items-center justify-between text-sm font-normal">
                  <span>
                    {run.start_date} → {run.end_date}
                  </span>
                  <span className="flex items-center gap-2">
                    {run.status === "done" && run.metrics?.total_return_pct !== undefined && (
                      <span className="tabular-nums">
                        {run.metrics.total_return_pct >= 0 ? "+" : ""}
                        {run.metrics.total_return_pct.toFixed(1)}%
                      </span>
                    )}
                    <Badge variant={run.status === "failed" ? "destructive" : "secondary"}>
                      {run.status}
                    </Badge>
                  </span>
                </CardTitle>
                <CardDescription>
                  requested {new Date(run.requested_at).toLocaleString()}
                </CardDescription>
              </CardHeader>
            </Card>
          </Link>
        ))}
      </section>
    </main>
  );
}
