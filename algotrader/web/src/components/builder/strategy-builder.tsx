"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { RulesSection } from "@/components/builder/rules-section";
import { authedFetch } from "@/lib/api";
import { capBreached, type StrategyDoc } from "@/lib/dsl";

// Translate pydantic error locations into the builder's own vocabulary.
function friendlyError(loc: (string | number)[], msg: string): string {
  const parts = loc.filter((p) => p !== "body" && p !== "doc");
  const section =
    parts[0] === "entry"
      ? "Buy rules"
      : parts[0] === "exit"
        ? "Sell rules"
        : parts[0] === "risk"
          ? "Protect my money"
          : parts[0] === "schedule"
            ? "When to trade"
            : parts[0] === "name"
              ? "Strategy name"
              : "Strategy";
  const ruleIndex = parts.find((p) => typeof p === "number");
  const where = typeof ruleIndex === "number" ? `${section}, rule ${ruleIndex + 1}` : section;
  return `${where}: ${msg.replace(/^Value error,\s*/, "")}`;
}

const WEEKDAYS = ["MON", "TUE", "WED", "THU", "FRI"] as const;
const DAY_LABEL: Record<(typeof WEEKDAYS)[number], string> = {
  MON: "Mon",
  TUE: "Tue",
  WED: "Wed",
  THU: "Thu",
  FRI: "Fri",
};

export function StrategyBuilder({
  initialDoc,
  strategyId,
}: {
  initialDoc: StrategyDoc;
  strategyId?: string;
}) {
  const router = useRouter();
  const [doc, setDoc] = useState<StrategyDoc>(initialDoc);
  const [saving, setSaving] = useState(false);
  const [serverErrors, setServerErrors] = useState<string[]>([]);

  const maxPositions = Math.max(1, doc.risk.position_sizing.max_positions || 1);
  const capProblem = capBreached(doc.risk.max_deployed_pct, maxPositions);
  const perName = doc.risk.max_deployed_pct / maxPositions;

  function patch(next: Partial<StrategyDoc>) {
    setDoc((d) => ({ ...d, ...next }));
  }

  function patchRisk(next: Partial<StrategyDoc["risk"]>) {
    setDoc((d) => ({ ...d, risk: { ...d.risk, ...next } }));
  }

  async function save() {
    setSaving(true);
    setServerErrors([]);
    try {
      const response = await authedFetch(
        strategyId ? `/backend/api/strategies/${strategyId}` : "/backend/api/strategies",
        {
          method: strategyId ? "PUT" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ doc }),
        },
      );
      if (!response) {
        router.replace("/login");
        return;
      }
      if (response.status === 422) {
        const detail: { loc?: (string | number)[]; msg?: string }[] = (
          await response.json()
        ).detail;
        setServerErrors(detail.map((e) => friendlyError(e.loc ?? [], e.msg ?? "invalid")));
        toast.error("A few things need fixing before this can be saved.");
        return;
      }
      if (!response.ok) {
        toast.error("Could not save the strategy. Please try again.");
        return;
      }
      toast.success(strategyId ? "Strategy updated." : "Strategy saved.");
      router.push("/strategies");
    } catch {
      toast.error("Could not reach AlgoTrader. Check your connection and try again.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      className="mx-auto grid w-full max-w-3xl gap-8 px-6 py-10"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <div className="grid gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">
          {strategyId ? "Edit strategy" : "New strategy"}
        </h1>
        <p className="text-sm text-muted-foreground">
          Describe when to buy, when to sell, and how much to risk. No code — just
          rules.
        </p>
      </div>

      <div className="grid gap-2">
        <Label htmlFor="name">Strategy name</Label>
        <Input
          id="name"
          value={doc.name}
          maxLength={80}
          required
          placeholder="e.g. RSI dip buyer"
          onChange={(e) => patch({ name: e.target.value })}
        />
      </div>

      <div className="grid gap-2">
        <Label>Stocks to consider</Label>
        <Select
          value={doc.universe.index}
          onValueChange={(index) =>
            patch({
              universe: { source: "pit_index", index: index as StrategyDoc["universe"]["index"] },
            })
          }
        >
          <SelectTrigger className="w-56" aria-label="Stocks to consider">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="NIFTY50">Nifty 50 (largest companies)</SelectItem>
            <SelectItem value="NIFTY100">Nifty 100</SelectItem>
            <SelectItem value="NIFTY500">Nifty 500 (broad market)</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <Separator />

      <RulesSection
        title="Buy when"
        hint="A stock is bought when these rules line up."
        group={doc.entry}
        onChange={(entry) => patch({ entry })}
        idPrefix="entry"
      />

      <RulesSection
        title="Sell when"
        hint="A stock you hold is sold when this happens."
        group={doc.exit}
        onChange={(exit) => patch({ exit })}
        idPrefix="exit"
      />

      <Separator />

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Protect my money</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div className="grid gap-2">
            <Label htmlFor="stop">Stop loss (%)</Label>
            <Input
              id="stop"
              type="number"
              min={0.5}
              max={50}
              step={0.5}
              value={Math.round(doc.risk.stop_loss_pct * 1000) / 10}
              onChange={(e) => patchRisk({ stop_loss_pct: (Number(e.target.value) || 0) / 100 })}
              onBlur={() =>
                patchRisk({
                  stop_loss_pct:
                    Math.min(50, Math.max(0.5, doc.risk.stop_loss_pct * 100 || 0.5)) / 100,
                })
              }
            />
            <p className="text-xs text-muted-foreground">
              Sell automatically if a stock falls this far below what you paid.
            </p>
          </div>
          <div className="grid gap-2">
            <Label htmlFor="target">Target profit (%, optional)</Label>
            <Input
              id="target"
              type="number"
              min={0}
              max={100}
              step={0.5}
              value={doc.risk.target_pct === null ? "" : Math.round(doc.risk.target_pct * 1000) / 10}
              placeholder="none"
              onChange={(e) => {
                const raw = Number(e.target.value);
                patchRisk({
                  // 0/empty means "no target" — the server forbids 0.
                  target_pct:
                    e.target.value === "" || raw <= 0
                      ? null
                      : Math.min(100, raw) / 100,
                });
              }}
            />
            <p className="text-xs text-muted-foreground">
              Book profits automatically at this gain. Leave empty to skip.
            </p>
          </div>
          <div className="grid gap-2">
            <Label htmlFor="maxpos">Most stocks at once</Label>
            <Input
              id="maxpos"
              type="number"
              min={1}
              max={20}
              value={doc.risk.position_sizing.max_positions}
              onChange={(e) =>
                patchRisk({
                  position_sizing: {
                    method: "equal_weight",
                    max_positions: Number(e.target.value) || 0,
                  },
                })
              }
              onBlur={() =>
                patchRisk({
                  position_sizing: {
                    method: "equal_weight",
                    max_positions: Math.min(
                      20,
                      Math.max(1, doc.risk.position_sizing.max_positions || 1),
                    ),
                  },
                })
              }
            />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="deployed">Money to invest (%)</Label>
            <Input
              id="deployed"
              type="number"
              min={1}
              max={100}
              value={Math.round(doc.risk.max_deployed_pct * 100)}
              onChange={(e) => patchRisk({ max_deployed_pct: (Number(e.target.value) || 0) / 100 })}
              onBlur={() =>
                patchRisk({
                  max_deployed_pct:
                    Math.min(100, Math.max(1, doc.risk.max_deployed_pct * 100 || 1)) / 100,
                })
              }
            />
            <p className="text-xs text-muted-foreground">
              The rest stays as cash. Money is split equally across stocks.
            </p>
          </div>
          {capProblem && (
            <p className="text-sm text-destructive sm:col-span-2" role="alert">
              With these numbers, each stock would get {(perName * 100).toFixed(0)}% of
              your money — the platform caps any single stock at 15%. Add more stocks
              or invest a smaller share.
            </p>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-2">
        <Label>When to check the rules</Label>
        <div className="flex flex-wrap items-center gap-2">
          <Select
            value={doc.schedule.frequency}
            onValueChange={(frequency) =>
              patch({
                schedule: { ...doc.schedule, frequency: frequency as "daily" | "weekly" },
              })
            }
          >
            <SelectTrigger className="w-40" aria-label="How often">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="daily">Every trading day</SelectItem>
              <SelectItem value="weekly">Once a week</SelectItem>
            </SelectContent>
          </Select>
          <div className="flex gap-1" role="group" aria-label="Trading days">
            {WEEKDAYS.map((day) => {
              const active = doc.schedule.days.includes(day);
              return (
                <Button
                  key={day}
                  type="button"
                  size="sm"
                  variant={active ? "default" : "outline"}
                  aria-pressed={active}
                  onClick={() => {
                    const days = active
                      ? doc.schedule.days.filter((d) => d !== day)
                      : [...doc.schedule.days, day].sort(
                          (a, b) => WEEKDAYS.indexOf(a) - WEEKDAYS.indexOf(b),
                        );
                    if (days.length > 0) patch({ schedule: { ...doc.schedule, days } });
                    else toast.error("Keep at least one trading day selected.");
                  }}
                >
                  {DAY_LABEL[day]}
                </Button>
              );
            })}
          </div>
        </div>
        <p className="text-xs text-muted-foreground">
          {doc.schedule.frequency === "weekly"
            ? "Runs once a week, on the last selected day. Rules are checked after the market closes; orders go in at the next close."
            : "Rules are checked after the market closes; orders go in at the next close."}
        </p>
      </div>

      {serverErrors.length > 0 && (
        <div className="rounded-lg border border-destructive/50 p-3" role="alert">
          <p className="text-sm font-medium text-destructive">Please fix:</p>
          <ul className="mt-1 list-inside list-disc text-sm text-destructive">
            {serverErrors.map((error, i) => (
              <li key={i}>{error}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex gap-3">
        <Button type="submit" disabled={saving || capProblem || doc.name.trim() === ""}>
          {saving ? "Saving…" : strategyId ? "Save changes" : "Save strategy"}
        </Button>
        <Button type="button" variant="outline" onClick={() => router.push("/strategies")}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
