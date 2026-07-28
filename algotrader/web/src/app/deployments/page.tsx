"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { authedFetch } from "@/lib/api";

type Deployment = {
  id: string;
  name: string;
  status: "active" | "stopped";
  capital: number;
  current_value: number;
  last_cycled: string | null;
  created_at: string;
};

function inr(value: number): string {
  return value.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

export default function DeploymentsPage() {
  const router = useRouter();
  const [deployments, setDeployments] = useState<Deployment[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await authedFetch("/backend/api/deployments");
        if (cancelled) return;
        if (!response) {
          router.replace("/login");
          return;
        }
        if (!response.ok) {
          setError("Could not load your paper trading. Please refresh to try again.");
          return;
        }
        setDeployments(await response.json());
      } catch {
        if (!cancelled) setError("Could not reach AlgoTrader. Check your connection and refresh.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [router]);

  return (
    <main className="mx-auto w-full max-w-4xl px-6 py-10">
      <div className="mb-8">
        <h1 className="text-2xl font-semibold tracking-tight">Paper trading</h1>
        <p className="text-sm text-muted-foreground">
          Your strategies running on live market data with practice money — no real
          trades.
        </p>
      </div>

      {error && (
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
      )}
      {!error && deployments === null && (
        <p className="text-sm text-muted-foreground">Loading…</p>
      )}

      {deployments !== null && deployments.length === 0 && (
        <Card className="mx-auto max-w-md text-center">
          <CardHeader>
            <CardTitle>Nothing running yet</CardTitle>
            <CardDescription>
              Backtest a strategy first, then start paper trading it from the results
              page.
            </CardDescription>
            <Button asChild className="mx-auto mt-2 w-fit">
              <Link href="/strategies">Go to your strategies</Link>
            </Button>
          </CardHeader>
        </Card>
      )}

      <div className="grid gap-4">
        {(deployments ?? []).map((deployment) => {
          const pnl = deployment.current_value - deployment.capital;
          return (
            <Link key={deployment.id} href={`/deployments/${deployment.id}`}>
              <Card className="transition-colors hover:bg-muted/50">
                <CardHeader className="flex-row items-center justify-between space-y-0">
                  <div>
                    <CardTitle className="text-base">{deployment.name}</CardTitle>
                    <CardDescription>
                      {deployment.last_cycled
                        ? `last updated ${deployment.last_cycled}`
                        : "waiting for the first market close"}
                    </CardDescription>
                  </div>
                  <div className="flex items-center gap-3 text-right">
                    <div>
                      <p className="tabular-nums font-medium">₹{inr(deployment.current_value)}</p>
                      <p className="text-xs tabular-nums text-muted-foreground">
                        {pnl >= 0 ? "+" : "−"}₹{inr(Math.abs(pnl))}
                      </p>
                    </div>
                    <Badge variant={deployment.status === "active" ? "default" : "secondary"}>
                      {deployment.status}
                    </Badge>
                  </div>
                </CardHeader>
              </Card>
            </Link>
          );
        })}
      </div>
    </main>
  );
}
