"""The rule evaluator is the only thing standing between YAML and money."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from btcscalp.rules import MissingFeatureError, evaluate, evaluate_condition
from btcscalp.spec import Condition, RuleSet


@pytest.fixture()
def frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "close": [10.0, 11.0, 12.0, 11.5, 9.0],
            "ema9": [10.5, 10.8, 11.0, 11.8, 11.0],
            "atr14": [1.0, 1.0, 1.0, 1.0, 1.0],
            "flag": [0.0, 1.0, 0.0, 1.0, 0.0],
            "nan_col": [np.nan] * 5,
        },
        index=pd.date_range("2026-01-01", periods=5, freq="15min"),
    )


def cond(**kwargs) -> Condition:
    return Condition.from_obj(kwargs)


def test_comparison_operators(frame):
    assert evaluate_condition(cond(left="close", op="gt", right=11.0), frame).tolist() == [
        False,
        False,
        True,
        True,
        False,
    ]
    assert evaluate_condition(cond(left="close", op="lte", right=11.0), frame).tolist() == [
        True,
        True,
        False,
        False,
        True,
    ]


def test_cross_up_and_cross_down_need_a_real_crossing(frame):
    up = evaluate_condition(cond(left="close", op="cross_up", right="ema9"), frame)
    assert up.tolist() == [False, True, False, False, False]
    down = evaluate_condition(cond(left="close", op="cross_down", right="ema9"), frame)
    assert down.tolist() == [False, False, False, True, False]


def test_between_is_inclusive(frame):
    got = evaluate_condition(cond(left="close", op="between", right=[11.0, 12.0]), frame)
    assert got.tolist() == [False, True, True, True, False]


def test_shifted_operand_reads_the_previous_bar(frame):
    got = evaluate_condition(cond(left="flag[1]", op="eq", right=1.0), frame)
    assert got.tolist() == [False, False, True, False, True]


def test_near_atr_measures_distance_in_atr_units(frame):
    """``near_atr``: |close - level| <= right * ATR."""
    got = evaluate_condition(cond(left="ema9", op="near_atr", right=0.6), frame)
    assert got.tolist() == [True, True, False, True, False]


def test_rising_and_falling(frame):
    assert evaluate_condition(cond(left="close", op="rising"), frame).tolist() == [
        False,
        True,
        True,
        False,
        False,
    ]


def test_nan_never_produces_a_signal(frame):
    got = evaluate_condition(cond(left="nan_col", op="gt", right=0.0), frame)
    assert not got.any()


def test_all_any_none_blocks(frame):
    rules = RuleSet.from_obj(
        {
            "all": [{"left": "close", "op": "gt", "right": 9.5}],
            "any": [
                {"left": "flag", "op": "eq", "right": 1.0},
                {"left": "close", "op": "gt", "right": 11.9},
            ],
            "none": [{"left": "close", "op": "gt", "right": 11.4}],
        }
    )
    assert evaluate(rules, frame).tolist() == [False, True, False, False, False]


def test_missing_feature_raises_unless_optional(frame):
    hard = RuleSet.from_obj({"all": [{"left": "funding_rate_bp", "op": "gt", "right": 0}]})
    with pytest.raises(MissingFeatureError):
        evaluate(hard, frame)

    soft = RuleSet.from_obj(
        {"all": [{"left": "funding_rate_bp", "op": "gt", "right": 0, "optional": True}]}
    )
    skipped: set[str] = set()
    got = evaluate(soft, frame, skipped)
    assert got.all() and skipped == {"funding_rate_bp"}


def test_a_fully_skipped_none_block_does_not_veto_everything(frame):
    rules = RuleSet.from_obj(
        {
            "all": [{"left": "close", "op": "gt", "right": 9.5}],
            "none": [{"left": "oi_change_pct", "op": "lt", "right": 0, "optional": True}],
        }
    )
    assert evaluate(rules, frame).tolist() == [True, True, True, True, False]


def test_empty_ruleset_is_always_true(frame):
    assert evaluate(RuleSet.from_obj(None), frame).all()
