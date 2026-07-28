"use client";

import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuthedLoad } from "@/lib/api";
import { inr } from "@/lib/dsl";

type Deployment = {
  id: string;
  name: string;
  status: "active" | "stopped";
  capital: number;
  current_value: number;
  last_cycled: string | null;
  created_at: string;
};

const ERRORS = { failed: "Could not load your paper trading. Please refresh to try again." };

export default function DeploymentsPage() {
  const { data: deployments, error } = useAuthedLoad<Deployment[]>(
    "/backend/api/deployments",
    ERRORS,
  );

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
                        {pnl >= 0 ? "+" : "-"}₹{inr(Math.abs(pnl))}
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
