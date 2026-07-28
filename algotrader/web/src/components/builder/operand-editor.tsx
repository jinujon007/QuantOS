"use client";

import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { INDICATOR_INFO, type IndicatorType, type Operand } from "@/lib/dsl";

type OperandKind = "price" | "indicator" | "number";

function kindOf(operand: Operand): OperandKind {
  if ("price" in operand) return "price";
  if ("indicator" in operand) return "indicator";
  return "number";
}

export function OperandEditor({
  operand,
  onChange,
  allowNumber,
  idPrefix,
}: {
  operand: Operand;
  onChange: (next: Operand) => void;
  allowNumber: boolean;
  idPrefix: string;
}) {
  const kind = kindOf(operand);
  const indicator = "indicator" in operand ? operand.indicator : null;
  const info = indicator ? INDICATOR_INFO[indicator.type] : null;

  function setKind(next: OperandKind) {
    if (next === "price") onChange({ price: true });
    else if (next === "number") onChange({ value: 0 });
    else onChange({ indicator: { type: "RSI", period: 14 } });
  }

  function setType(type: IndicatorType) {
    const components = INDICATOR_INFO[type].components;
    onChange({
      indicator: {
        type,
        period: indicator?.period ?? 14,
        ...(components ? { component: components[0].value } : {}),
      },
    });
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select value={kind} onValueChange={(v) => setKind(v as OperandKind)}>
        <SelectTrigger className="w-32" aria-label="What to compare">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="price">Price</SelectItem>
          <SelectItem value="indicator">Indicator</SelectItem>
          {allowNumber && <SelectItem value="number">Number</SelectItem>}
        </SelectContent>
      </Select>

      {kind === "number" && allowNumber && "value" in operand && (
        <Input
          id={`${idPrefix}-value`}
          aria-label="Number"
          type="number"
          className="w-24"
          value={Number.isFinite(operand.value) ? operand.value : 0}
          onChange={(e) => onChange({ value: Number(e.target.value) || 0 })}
        />
      )}

      {kind === "indicator" && indicator && (
        <>
          <Select value={indicator.type} onValueChange={(v) => setType(v as IndicatorType)}>
            <SelectTrigger className="w-56" aria-label="Indicator">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {(Object.keys(INDICATOR_INFO) as IndicatorType[]).map((t) => (
                <SelectItem key={t} value={t}>
                  {INDICATOR_INFO[t].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {indicator.type === "MACD" ? (
            <span className="text-sm text-muted-foreground">standard 12/26/9</span>
          ) : (
            <label className="flex items-center gap-1 text-sm text-muted-foreground">
              over
              <Input
                aria-label="Days"
                type="number"
                min={2}
                max={100}
                className="w-18"
                value={indicator.period}
                onChange={(e) =>
                  onChange({
                    indicator: { ...indicator, period: Number(e.target.value) || 0 },
                  })
                }
                onBlur={() =>
                  // Clamp to the server schema's 2-100 on blur (not per
                  // keystroke — that makes normal typing impossible).
                  onChange({
                    indicator: {
                      ...indicator,
                      period: Math.min(100, Math.max(2, indicator.period || 2)),
                    },
                  })
                }
              />
              days
            </label>
          )}
          {info?.blurb && (
            <p className="w-full text-xs text-muted-foreground">{info.blurb}</p>
          )}
          {info?.components && (
            <Select
              value={indicator.component}
              onValueChange={(v) =>
                onChange({
                  indicator: { ...indicator, component: v as NonNullable<typeof indicator.component> },
                })
              }
            >
              <SelectTrigger className="w-36" aria-label="Which part">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {info.components.map((c) => (
                  <SelectItem key={c.value} value={c.value}>
                    {c.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </>
      )}
    </div>
  );
}
