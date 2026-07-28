"use client";

import { StrategyBuilder } from "@/components/builder/strategy-builder";
import { defaultDoc } from "@/lib/dsl";

export default function NewStrategyPage() {
  return <StrategyBuilder initialDoc={defaultDoc()} />;
}
