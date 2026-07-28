"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { StrategyBuilder } from "@/components/builder/strategy-builder";
import { authedFetch } from "@/lib/api";
import type { StrategyRecord } from "@/lib/dsl";

export default function EditStrategyPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const [record, setRecord] = useState<StrategyRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await authedFetch(`/backend/api/strategies/${id}`);
        if (cancelled) return;
        if (!response) {
          router.replace("/login");
          return;
        }
        if (response.status === 404) {
          setError("This strategy does not exist (or is not yours).");
          return;
        }
        if (!response.ok) {
          setError("Could not load the strategy. Please refresh to try again.");
          return;
        }
        setRecord(await response.json());
      } catch {
        if (!cancelled) setError("Could not reach AlgoTrader. Check your connection and refresh.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id, router]);

  if (error) {
    return (
      <main className="mx-auto max-w-3xl px-6 py-10">
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
        <Link href="/strategies" className="mt-3 inline-block text-sm underline">
          Back to your strategies
        </Link>
      </main>
    );
  }
  if (!record) {
    return (
      <main className="mx-auto max-w-3xl px-6 py-10">
        <p className="text-sm text-muted-foreground">Loading strategy…</p>
      </main>
    );
  }
  return <StrategyBuilder initialDoc={record.doc} strategyId={record.id} />;
}
