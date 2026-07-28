"use client";

import { use } from "react";
import Link from "next/link";
import { StrategyBuilder } from "@/components/builder/strategy-builder";
import { useAuthedLoad } from "@/lib/api";
import type { StrategyRecord } from "@/lib/dsl";

const ERRORS = {
  404: "This strategy does not exist (or is not yours).",
  failed: "Could not load the strategy. Please refresh to try again.",
};

export default function EditStrategyPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { data: record, error } = useAuthedLoad<StrategyRecord>(
    `/backend/api/strategies/${id}`,
    ERRORS,
  );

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
