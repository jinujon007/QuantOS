"use client";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { OperandEditor } from "@/components/builder/operand-editor";
import {
  emptyCondition,
  groupConditions,
  groupMode,
  makeGroup,
  OP_INFO,
  type Condition,
  type ConditionGroup,
  type Op,
} from "@/lib/dsl";

export function RulesSection({
  title,
  hint,
  group,
  onChange,
  idPrefix,
}: {
  title: string;
  hint: string;
  group: ConditionGroup;
  onChange: (next: ConditionGroup) => void;
  idPrefix: string;
}) {
  const conditions = groupConditions(group);
  const mode = groupMode(group);

  function setCondition(index: number, next: Condition) {
    const list = conditions.slice();
    list[index] = next;
    onChange(makeGroup(mode, list));
  }

  return (
    <section aria-label={title} className="grid gap-3">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-medium">{title}</h2>
          <p className="text-sm text-muted-foreground">{hint}</p>
        </div>
        {conditions.length > 1 && (
          <Select value={mode} onValueChange={(v) => onChange(makeGroup(v as "all" | "any", conditions))}>
            <SelectTrigger className="w-40" aria-label={`${title}: match`}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All rules match</SelectItem>
              <SelectItem value="any">Any rule matches</SelectItem>
            </SelectContent>
          </Select>
        )}
      </div>

      {conditions.map((condition, index) => (
        <div
          key={index}
          className="flex flex-wrap items-center gap-2 rounded-lg border p-3"
        >
          <OperandEditor
            operand={condition.left}
            onChange={(left) => setCondition(index, { ...condition, left })}
            allowNumber={false}
            idPrefix={`${idPrefix}-${index}-left`}
          />
          <Select
            value={condition.op}
            onValueChange={(op) => {
              const next: Condition = { ...condition, op: op as Op };
              // Cross ops compare two series — a leftover number operand
              // would be rejected by the server schema; swap it for Price.
              if ((op === "crossover" || op === "crossunder") && "value" in next.right) {
                next.right = { price: true };
              }
              setCondition(index, next);
            }}
          >
            <SelectTrigger className="w-40" aria-label="Comparison">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {OP_INFO.map((op) => (
                <SelectItem key={op.value} value={op.value}>
                  {op.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <OperandEditor
            operand={condition.right}
            onChange={(right) => setCondition(index, { ...condition, right })}
            allowNumber={condition.op !== "crossover" && condition.op !== "crossunder"}
            idPrefix={`${idPrefix}-${index}-right`}
          />
          {conditions.length > 1 && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label="Remove rule"
              className="ml-auto"
              onClick={() =>
                onChange(makeGroup(mode, conditions.filter((_, i) => i !== index)))
              }
            >
              Remove
            </Button>
          )}
        </div>
      ))}

      {conditions.length < 10 && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="w-fit"
          onClick={() => onChange(makeGroup(mode, [...conditions, emptyCondition()]))}
        >
          + Add rule
        </Button>
      )}
    </section>
  );
}
