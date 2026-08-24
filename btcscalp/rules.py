"""Rule evaluation: turn a :class:`~btcscalp.spec.RuleSet` into a boolean series.

The evaluator is deliberately tiny and closed: there is no ``eval``, only a fixed
set of comparison operators over named feature columns.  A condition whose value
is NaN (indicator still warming up) evaluates to False.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .spec import Condition, RuleSet

_REF_RE = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?:\[(?P<shift>\d+)\])?$")


class MissingFeatureError(KeyError):
    """Raised when a mandatory rule references a column that does not exist."""


def resolve(value, features: pd.DataFrame) -> pd.Series:
    """Resolve a YAML operand to a series: a number, or ``feature`` / ``feature[k]``."""
    if isinstance(value, bool):
        return pd.Series(float(value), index=features.index)
    if isinstance(value, (int, float, np.integer, np.floating)):
        return pd.Series(float(value), index=features.index)
    if not isinstance(value, str):
        raise TypeError(f"operand must be a number or feature name, got {value!r}")
    match = _REF_RE.match(value.strip())
    if not match:
        raise ValueError(f"invalid feature reference: {value!r}")
    name = match.group("name")
    if name not in features.columns:
        raise MissingFeatureError(name)
    series = features[name].astype(float)
    shift = match.group("shift")
    return series.shift(int(shift)) if shift else series


def _condition_available(cond: Condition, features: pd.DataFrame) -> tuple[bool, str | None]:
    names = [cond.left]
    if isinstance(cond.right, str):
        names.append(cond.right)
    elif isinstance(cond.right, (list, tuple)):
        names.extend(v for v in cond.right if isinstance(v, str))
    for raw in names:
        match = _REF_RE.match(str(raw).strip())
        if match and match.group("name") not in features.columns:
            return False, match.group("name")
    return True, None


def evaluate_condition(cond: Condition, features: pd.DataFrame) -> pd.Series:
    left = resolve(cond.left, features)
    op = cond.op

    if op in {"gt", "gte", "lt", "lte", "eq", "ne"}:
        right = resolve(cond.right, features)
        result = {
            "gt": left > right,
            "gte": left >= right,
            "lt": left < right,
            "lte": left <= right,
            "eq": np.isclose(left, right),
            "ne": ~np.isclose(left, right),
        }[op]
        valid = left.notna() & right.notna()
        return pd.Series(np.asarray(result), index=features.index) & valid

    if op in {"cross_up", "cross_down"}:
        right = resolve(cond.right, features)
        prev_left, prev_right = left.shift(1), right.shift(1)
        if op == "cross_up":
            result = (left > right) & (prev_left <= prev_right)
        else:
            result = (left < right) & (prev_left >= prev_right)
        valid = left.notna() & right.notna() & prev_left.notna() & prev_right.notna()
        return result & valid

    if op == "between":
        if not isinstance(cond.right, (list, tuple)) or len(cond.right) != 2:
            raise ValueError("'between' needs right: [low, high]")
        low = resolve(cond.right[0], features)
        high = resolve(cond.right[1], features)
        lo = pd.concat([low, high], axis=1).min(axis=1)
        hi = pd.concat([low, high], axis=1).max(axis=1)
        return (left >= lo) & (left <= hi) & left.notna() & lo.notna() & hi.notna()

    if op == "touch":
        # the level sits inside this bar's range -> price actually traded there
        bar_low, bar_high = features["low"], features["high"]
        return (bar_low <= left) & (left <= bar_high) & left.notna()

    if op == "near_atr":
        distance = float(cond.right)
        gap = (features["close"] - left).abs()
        return (gap <= distance * features["atr14"]) & left.notna() & features["atr14"].notna()

    if op in {"rising", "falling"}:
        lookback = int(cond.right if cond.right is not None else 1)
        prev = left.shift(lookback)
        result = left > prev if op == "rising" else left < prev
        return result & left.notna() & prev.notna()

    raise ValueError(f"unhandled op {op!r}")


def evaluate(
    rules: RuleSet, features: pd.DataFrame, skipped: set[str] | None = None
) -> pd.Series:
    """Evaluate ``all`` / ``any`` / ``none`` blocks into a single boolean series.

    Conditions flagged ``optional: true`` whose feature is absent (e.g. funding
    rate when the CSV has no funding column) are skipped and recorded in
    ``skipped`` so the report can disclose that the filter was inactive.
    """
    index = features.index
    if rules.is_empty():
        return pd.Series(True, index=index)

    def block(conditions, mode: str) -> pd.Series | None:
        """None means "every condition was skipped" -> the block is inactive."""
        series: list[pd.Series] = []
        for cond in conditions:
            available, missing = _condition_available(cond, features)
            if not available:
                if cond.optional:
                    if skipped is not None and missing:
                        skipped.add(missing)
                    continue
                raise MissingFeatureError(
                    f"rule '{cond.describe()}' needs missing feature '{missing}'"
                )
            series.append(evaluate_condition(cond, features))
        if not series:
            return None
        stacked = pd.concat(series, axis=1)
        return stacked.all(axis=1) if mode == "all" else stacked.any(axis=1)

    out = pd.Series(True, index=index)
    for conditions, mode, negate in (
        (rules.all, "all", False),
        (rules.any, "any", False),
        (rules.none, "any", True),
    ):
        if not conditions:
            continue
        evaluated = block(conditions, mode)
        if evaluated is None:
            continue
        out &= ~evaluated if negate else evaluated
    return out.fillna(False).astype(bool)
