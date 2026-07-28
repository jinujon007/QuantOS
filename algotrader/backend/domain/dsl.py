"""Strategy DSL v1 schema (AT-002, ADR-049).

The schema IS the security boundary for user input: pydantic
``extra="forbid"`` everywhere, bounded parameter ranges, and cross-field
rules (component selectors, series-only crossovers, the ADR-048
single-name cap). Anything outside the documented v1 surface fails
validation — never a silent default.

Exact evaluation semantics: docs/algotrader_venture/G-dsl-semantics-v1.md.
"""

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator
from pydantic_core.core_schema import SerializerFunctionWrapHandler

SINGLE_NAME_CAP = 0.15  # platform policy, ADR-048 — not user-tunable

_MULTI_OUTPUT_COMPONENTS: dict[str, frozenset[str]] = {
    "MACD": frozenset({"line", "signal", "histogram"}),
    "BOLLINGER": frozenset({"upper", "middle", "lower"}),
    "DONCHIAN": frozenset({"upper", "lower"}),
}
_SINGLE_OUTPUT = frozenset({"SMA", "EMA", "RSI"})


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


Period = Annotated[int, Field(ge=2, le=100)]


class IndicatorSpec(_Frozen):
    type: Literal["SMA", "EMA", "RSI", "MACD", "BOLLINGER", "DONCHIAN"]
    period: Period
    component: Literal["line", "signal", "histogram", "upper", "middle", "lower"] | None = None
    # MACD extras (ignored-forbidden for others via validator):
    fast: Period | None = None
    slow: Period | None = None
    signal_period: Period | None = None
    # Bollinger width:
    std_mult: Annotated[float, Field(ge=1.0, le=3.0)] | None = None

    @model_validator(mode="after")
    def _component_rules(self) -> "IndicatorSpec":
        allowed = _MULTI_OUTPUT_COMPONENTS.get(self.type)
        if allowed is None:
            if self.component is not None:
                raise ValueError(f"{self.type} has a single output; 'component' not allowed")
        else:
            if self.component is None or self.component not in allowed:
                raise ValueError(f"{self.type} requires 'component' in {sorted(allowed)}")
        if self.type != "MACD" and (self.fast or self.slow or self.signal_period):
            raise ValueError("fast/slow/signal_period only apply to MACD")
        if self.type != "BOLLINGER" and self.std_mult is not None:
            raise ValueError("std_mult only applies to BOLLINGER")
        return self


class IndicatorOperand(_Frozen):
    indicator: IndicatorSpec


class PriceOperand(_Frozen):
    price: Literal[True]


class ConstOperand(_Frozen):
    value: float


Operand = Union[IndicatorOperand, PriceOperand, ConstOperand]

SeriesOp = Literal["crossover", "crossunder"]
CompareOp = Literal[">", "<", ">=", "<="]


class Condition(_Frozen):
    left: Operand
    op: Literal["crossover", "crossunder", ">", "<", ">=", "<="]
    right: Operand

    @model_validator(mode="after")
    def _operand_rules(self) -> "Condition":
        if isinstance(self.left, ConstOperand):
            raise ValueError("left operand must be an indicator or price series")
        if self.op in ("crossover", "crossunder") and isinstance(self.right, ConstOperand):
            raise ValueError(f"{self.op} requires series operands on both sides")
        return self


class ConditionGroup(_Frozen):
    all: tuple[Condition, ...] | None = Field(default=None, min_length=1, max_length=10)
    any: tuple[Condition, ...] | None = Field(default=None, min_length=1, max_length=10)

    @model_validator(mode="after")
    def _exactly_one_mode(self) -> "ConditionGroup":
        if (self.all is None) == (self.any is None):
            raise ValueError("condition group requires exactly one of 'all' or 'any'")
        return self

    @model_serializer(mode="wrap")
    def _only_the_chosen_mode(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Consumers discriminate this union by key presence ("all" in group),
        # so the unused mode must be absent, not null.
        dumped: dict[str, Any] = handler(self)
        return {key: value for key, value in dumped.items() if value is not None}

    @property
    def conditions(self) -> tuple[Condition, ...]:
        chosen = self.all if self.all is not None else self.any
        assert chosen is not None  # _exactly_one_mode guarantees it
        return chosen

    @property
    def mode(self) -> Literal["all", "any"]:
        return "all" if self.all is not None else "any"


class PositionSizing(_Frozen):
    method: Literal["equal_weight"]
    max_positions: Annotated[int, Field(ge=1, le=20)]


class RiskBlock(_Frozen):
    stop_loss_pct: Annotated[float, Field(gt=0.0, le=0.5)]
    target_pct: Annotated[float, Field(gt=0.0, le=1.0)] | None = None
    position_sizing: PositionSizing
    max_deployed_pct: Annotated[float, Field(gt=0.0, le=1.0)]

    @model_validator(mode="after")
    def _single_name_cap(self) -> "RiskBlock":
        per_name = self.max_deployed_pct / self.position_sizing.max_positions
        if per_name > SINGLE_NAME_CAP + 1e-9:
            raise ValueError(
                f"equal weight {per_name:.1%} per name exceeds the platform "
                f"single-name cap of {SINGLE_NAME_CAP:.0%} (ADR-048): raise "
                "max_positions or lower max_deployed_pct"
            )
        return self


class Universe(_Frozen):
    source: Literal["pit_index"]
    index: Literal["NIFTY50", "NIFTY100", "NIFTY500"]


Weekday = Literal["MON", "TUE", "WED", "THU", "FRI"]


class Schedule(_Frozen):
    frequency: Literal["daily", "weekly"]
    days: tuple[Weekday, ...] = Field(min_length=1, max_length=5)


class StrategyDoc(_Frozen):
    dsl_version: Literal["1.0"]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    universe: Universe
    entry: ConditionGroup
    exit: ConditionGroup
    risk: RiskBlock
    schedule: Schedule
