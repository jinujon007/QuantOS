"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { authedFetch } from "@/lib/api";

type Dashboard = {
  totals: { active_value: number; active_capital: number; pnl: number; active_count: number };
  deployments: {
    id: string;
    name: string;
    status: "active" | "stopped";
    capital: number;
    current_value: number;
    last_cycled: string | null;
  }[];
  events: {
    at: string;
    kind: string;
    detail: Record<string, unknown>;
    deployment_id: string;
    deployment_name: string;
  }[];
};

function inr(value: number): string {
  return value.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

function eventLine(event: Dashboard["events"][number]): string {
  const d = event.detail;
  switch (event.kind) {
    case "fill":
      return `${event.deployment_name}: ${d.side} ${d.ticker} @ ₹${Number(d.price).toFixed(2)}`;
    case "cycle":
      return `${event.deployment_name}: day closed at ₹${inr(Number(d.value))}`;
    case "halt":
      return `${event.deployment_name}: ${d.reason === "stopped by user" ? "stopped by you" : "halted"}`;
    case "error":
      return `${event.deployment_name}: problem running the strategy`;
    default:
      return `${event.deployment_name}: ${event.kind}`;
  }
}

export default function DashboardPage() {
  const router = useRouter();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await authedFetch("/backend/api/dashboard");
        if (cancelled) return;
        if (!response) {
          router.replace("/login");
          return;
        }
        if (!response.ok) {
          setError("Could not load your dashboard. Please refresh to try again.");
          return;
        }
        setData(await response.json());
      } catch {
        if (!cancelled) setError("Could not reach AlgoTrader. Check your connection and refresh.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [router]);

  if (error) {
    return (
      <main className="mx-auto max-w-2xl px-6 py-10">
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
      </main>
    );
  }
  if (!data) {
    return (
      <main className="mx-auto max-w-4xl px-6 py-10">
        <p className="text-sm text-muted-foreground">Loading your dashboard…</p>
      </main>
    );
  }

  const { totals } = data;

  return (
    <main className="mx-auto grid w-full max-w-4xl gap-8 px-6 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <Button asChild variant="outline">
          <Link href="/strategies">Your strategies</Link>
        </Button>
      </div>

      {data.deployments.length === 0 ? (
        <Card className="mx-auto max-w-md text-center">
          <CardHeader>
            <CardTitle>Welcome to AlgoTrader</CardTitle>
            <CardDescription>
              Build a strategy, backtest it on two years of NSE data, then paper trade
              it with practice money — all without code.
            </CardDescription>
            <Button asChild className="mx-auto mt-2 w-fit">
              <Link href="/strategies/new">Build your first strategy</Link>
            </Button>
          </CardHeader>
        </Card>
      ) : (
        <>
          <section className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Card>
              <CardHeader className="p-4">
                <p className="text-sm text-muted-foreground">Paper portfolio</p>
                <CardTitle className="text-xl tabular-nums">
                  ₹{inr(totals.active_value)}
                </CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="p-4">
                <p className="text-sm text-muted-foreground">Profit / loss</p>
                <CardTitle className="text-xl tabular-nums">
                  {totals.pnl >= 0 ? "+" : "-"}₹{inr(Math.abs(totals.pnl))}
                </CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="p-4">
                <p className="text-sm text-muted-foreground">Running strategies</p>
                <CardTitle className="text-xl tabular-nums">{totals.active_count}</CardTitle>
              </CardHeader>
            </Card>
          </section>

          <section aria-label="Paper trading" className="grid gap-3">
            <h2 className="text-lg font-medium">Paper trading</h2>
            {data.deployments.map((deployment) => {
              const pnl = deployment.current_value - deployment.capital;
              return (
                <Link key={deployment.id} href={`/deployments/${deployment.id}`}>
                  <Card className="transition-colors hover:bg-muted/50">
                    <CardHeader className="flex-row items-center justify-between space-y-0 py-4">
                      <div>
                        <CardTitle className="text-sm font-medium">{deployment.name}</CardTitle>
                        <CardDescription>
                          {deployment.last_cycled
                            ? `updated ${deployment.last_cycled}`
                            : "waiting for the first close"}
                        </CardDescription>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="tabular-nums text-sm">
                          ₹{inr(deployment.current_value)}{" "}
                          <span className="text-xs text-muted-foreground">
                            ({pnl >= 0 ? "+" : "-"}₹{inr(Math.abs(pnl))})
                          </span>
                        </span>
                        <Badge variant={deployment.status === "active" ? "default" : "secondary"}>
                          {deployment.status}
                        </Badge>
                      </div>
                    </CardHeader>
                  </Card>
                </Link>
              );
            })}
          </section>

          <section aria-label="Recent activity" className="grid gap-2">
            <h2 className="text-lg font-medium">Recent activity</h2>
            {data.events.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Activity appears here after each market close.
              </p>
            ) : (
              <ul className="grid gap-2 text-sm">
                {data.events.map((event, i) => (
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
        </>
      )}
    </main>
  );
}
