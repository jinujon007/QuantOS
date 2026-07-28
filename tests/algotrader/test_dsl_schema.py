"""DSL v1 schema — the security boundary for user input (AT-002, ADR-049).

Fail-closed: anything outside the documented v1 surface is a
ValidationError, never a silent default.
"""

import pytest
from pydantic import ValidationError

from algotrader.backend.domain.dsl import StrategyDoc

VALID: dict[str, object] = {
    "dsl_version": "1.0",
    "name": "RSI dip buyer",
    "universe": {"source": "pit_index", "index": "NIFTY500"},
    "entry": {
        "all": [
            {
                "left": {"indicator": {"type": "RSI", "period": 14}},
                "op": "<",
                "right": {"value": 30},
            },
            {
                "left": {"indicator": {"type": "SMA", "period": 50}},
                "op": "crossover",
                "right": {"indicator": {"type": "SMA", "period": 100}},
            },
        ]
    },
    "exit": {
        "any": [
            {
                "left": {"indicator": {"type": "RSI", "period": 14}},
                "op": ">",
                "right": {"value": 70},
            }
        ]
    },
    "risk": {
        "stop_loss_pct": 0.05,
        "target_pct": 0.15,
        "position_sizing": {"method": "equal_weight", "max_positions": 10},
        "max_deployed_pct": 1.0,
    },
    "schedule": {"frequency": "daily", "days": ["MON", "TUE", "WED", "THU", "FRI"]},
}


def _mutate(**overrides: object) -> dict[str, object]:
    import copy

    doc = copy.deepcopy(VALID)
    doc.update(overrides)
    return doc


def test_valid_document_parses() -> None:
    doc = StrategyDoc.model_validate(VALID)
    assert doc.name == "RSI dip buyer"
    assert doc.risk.position_sizing.max_positions == 10


def test_extra_field_rejected() -> None:
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(_mutate(surprise="field"))


def test_period_bounds_enforced() -> None:
    for bad_period in (1, 101):
        doc = _mutate(
            entry={
                "all": [
                    {
                        "left": {"indicator": {"type": "SMA", "period": bad_period}},
                        "op": ">",
                        "right": {"value": 1},
                    }
                ]
            }
        )
        with pytest.raises(ValidationError):
            StrategyDoc.model_validate(doc)


def test_multi_output_indicator_requires_component() -> None:
    doc = _mutate(
        entry={
            "all": [
                {
                    "left": {"price": True},
                    "op": ">",
                    "right": {"indicator": {"type": "DONCHIAN", "period": 20}},
                }
            ]
        }
    )
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(doc)
    doc = _mutate(
        entry={
            "all": [
                {
                    "left": {"price": True},
                    "op": ">",
                    "right": {"indicator": {"type": "DONCHIAN", "period": 20, "component": "upper"}},
                }
            ]
        }
    )
    assert StrategyDoc.model_validate(doc)


def test_single_output_indicator_rejects_component() -> None:
    doc = _mutate(
        entry={
            "all": [
                {
                    "left": {"indicator": {"type": "RSI", "period": 14, "component": "upper"}},
                    "op": "<",
                    "right": {"value": 30},
                }
            ]
        }
    )
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(doc)


def test_equality_operator_rejected() -> None:
    doc = _mutate(
        entry={
            "all": [
                {
                    "left": {"indicator": {"type": "RSI", "period": 14}},
                    "op": "==",
                    "right": {"value": 30},
                }
            ]
        }
    )
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(doc)


def test_crossover_requires_series_operands() -> None:
    doc = _mutate(
        entry={
            "all": [
                {
                    "left": {"indicator": {"type": "SMA", "period": 10}},
                    "op": "crossover",
                    "right": {"value": 100},
                }
            ]
        }
    )
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(doc)


def test_single_name_cap_enforced() -> None:
    # ADR-048: max_deployed_pct / max_positions must not exceed 0.15.
    doc = _mutate(
        risk={
            "stop_loss_pct": 0.05,
            "target_pct": None,
            "position_sizing": {"method": "equal_weight", "max_positions": 5},
            "max_deployed_pct": 1.0,
        }
    )
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(doc)
    # 5 positions is fine when only 60% is deployed (0.6/5 = 12% < 15%).
    doc = _mutate(
        risk={
            "stop_loss_pct": 0.05,
            "target_pct": None,
            "position_sizing": {"method": "equal_weight", "max_positions": 5},
            "max_deployed_pct": 0.6,
        }
    )
    assert StrategyDoc.model_validate(doc)


def test_empty_condition_group_rejected() -> None:
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(_mutate(entry={"all": []}))


def test_group_requires_exactly_one_mode() -> None:
    entry = {
        "all": [VALID["exit"]["any"][0]],  # type: ignore[index]
        "any": [VALID["exit"]["any"][0]],  # type: ignore[index]
    }
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(_mutate(entry=entry))


def test_schedule_days_validated() -> None:
    with pytest.raises(ValidationError):
        StrategyDoc.model_validate(_mutate(schedule={"frequency": "daily", "days": ["MON", "SAT"]}))


def test_round_trip_is_stable() -> None:
    doc = StrategyDoc.model_validate(VALID)
    again = StrategyDoc.model_validate(doc.model_dump())
    assert again == doc


def test_condition_group_dumps_exactly_one_mode_key() -> None:
    # The web client discriminates the group union by key presence
    # ("all" in group) — a null-valued sibling key breaks every consumer.
    doc = StrategyDoc.model_validate(VALID)
    dumped = doc.model_dump(mode="json")
    assert set(dumped["entry"].keys()) == {"all"}
    assert set(dumped["exit"].keys()) == {"any"}
