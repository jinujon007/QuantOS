"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { authedFetch } from "@/lib/api";
import { groupConditions, type StrategyRecord } from "@/lib/dsl";

export default function StrategiesPage() {
  const router = useRouter();
  const [strategies, setStrategies] = useState<StrategyRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<StrategyRecord | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await authedFetch("/backend/api/strategies");
        if (cancelled) return;
        if (!response) {
          router.replace("/login");
          return;
        }
        if (!response.ok) {
          setError("Could not load your strategies. Please refresh to try again.");
          return;
        }
        setStrategies(await response.json());
      } catch {
        if (!cancelled) setError("Could not reach AlgoTrader. Check your connection and refresh.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function confirmDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      const response = await authedFetch(`/backend/api/strategies/${pendingDelete.id}`, {
        method: "DELETE",
      });
      if (!response) {
        router.replace("/login");
        return;
      }
      if (!response.ok) {
        toast.error("Could not delete the strategy.");
        return;
      }
      setStrategies((list) => (list ?? []).filter((s) => s.id !== pendingDelete.id));
      setPendingDelete(null);
      toast.success("Strategy deleted.");
    } catch {
      toast.error("Could not reach AlgoTrader. Check your connection and try again.");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-4xl px-6 py-10">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Your strategies</h1>
          <p className="text-sm text-muted-foreground">
            Build your rules by clicking, then backtest them on real past data.
          </p>
        </div>
        <Button asChild>
          <Link href="/strategies/new">New strategy</Link>
        </Button>
      </div>

      {error && (
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
      )}

      {!error && strategies === null && (
        <p className="text-sm text-muted-foreground">Loading your strategies…</p>
      )}

      {strategies !== null && strategies.length === 0 && (
        <Card className="mx-auto max-w-md text-center">
          <CardHeader>
            <CardTitle>Build your first strategy</CardTitle>
            <CardDescription>
              Pick your buy and sell rules by clicking — no code needed. You can
              backtest it on two years of real NSE data right after.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <Link href="/strategies/new">Start building</Link>
            </Button>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {(strategies ?? []).map((strategy) => (
          <Card key={strategy.id}>
            <CardHeader>
              <CardTitle className="text-base">{strategy.name}</CardTitle>
              <CardDescription>
                {groupConditions(strategy.doc.entry).length} buy rule(s) ·{" "}
                {groupConditions(strategy.doc.exit).length} sell rule(s) ·{" "}
                <Badge variant="secondary">{strategy.doc.universe.index}</Badge>
              </CardDescription>
            </CardHeader>
            <CardContent className="flex gap-2">
              <Button asChild size="sm">
                <Link href={`/strategies/${strategy.id}/backtest`}>Backtest</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link href={`/strategies/${strategy.id}/edit`}>Edit</Link>
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setPendingDelete(strategy)}
              >
                Delete
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>

      <Dialog open={pendingDelete !== null} onOpenChange={(open) => !open && setPendingDelete(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete “{pendingDelete?.name}”?</DialogTitle>
            <DialogDescription>
              This permanently removes the strategy. Backtests you already ran keep
              their own copy of the rules.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setPendingDelete(null)} disabled={deleting}>
              Keep it
            </Button>
            <Button variant="destructive" onClick={() => void confirmDelete()} disabled={deleting}>
              {deleting ? "Deleting…" : "Delete"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  );
}
