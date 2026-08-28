"""Why 0/20 strategies reach the 100-trade floor: rigid AND-conjunction collapse.

Each strategy ANDs 4-10 conditions.  Individually each condition is common; their
conjunction is not.  This measures the collapse per strategy and estimates what a
weighted-confluence gate would do to the signal rate.

The current YAML schema has no ``weight`` or ``min_confluence`` field, so V1
cannot express such a gate at all: every condition is implicitly weight 1 and
mandatory.  The ``>=75%`` / ``>=85%`` columns below are therefore a measurement of
available opportunity, not of a mode the engine can currently run.

Usage:  BTCSCALP_ROOT=/tmp/src python audit/conjunction_collapse.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from _common import BASELINE_SEED, END, START, STRATEGY_DIR

from btcscalp.rules import MissingFeatureError, evaluate, evaluate_condition
from btcscalp.runner import build_feature_cache, load_dataset, normalise_timeframe
from btcscalp.spec import load_all

GATES = (0.75, 0.85)


def main() -> None:
    dataset = load_dataset(source="synthetic", start=START, end=END, seed=BASELINE_SEED)
    specs = load_all(STRATEGY_DIR)
    cache = build_feature_cache(dataset.frame, [s.timeframe for s in specs])

    print("=" * 92)
    print("CONJUNCTION COLLAPSE - strict AND (V1) vs a weighted confluence gate")
    print("=" * 92)
    print(
        f"{'ID':5}{'n_and':>6}{'min p':>8}{'max p':>8}{'indep':>9}"
        f"{'AND obs':>9}{'>=75%':>8}{'>=85%':>8}{'x more':>8}"
    )

    rows = []
    for spec in specs:
        features = cache[normalise_timeframe(spec.timeframe)]
        evaluated, probabilities = [], []
        for condition in spec.entry.all:
            try:
                series = evaluate_condition(condition, features)
            except MissingFeatureError:
                # optional derivatives filter (funding / OI), absent from OHLCV-only data
                continue
            evaluated.append(series.to_numpy())
            probabilities.append(float(series.mean()))
        if not evaluated:
            continue

        satisfied = np.vstack(evaluated).mean(axis=0)  # share of conditions true, per bar
        strict = int(evaluate(spec.entry, features, set()).sum())
        gate_counts = [int((satisfied >= g).sum()) for g in GATES]
        independent = float(np.prod(probabilities)) * len(features)
        ratio = gate_counts[0] / strict if strict else np.inf

        rows.append((spec.id, strict, *gate_counts))
        print(
            f"{spec.id:5}{len(evaluated):6d}{min(probabilities):8.3f}{max(probabilities):8.3f}"
            f"{independent:9.1f}{strict:9d}{gate_counts[0]:8d}{gate_counts[1]:8d}{ratio:8.1f}"
        )

    frame = pd.DataFrame(rows, columns=["id", "strict", "g75", "g85"])
    strict_total = int(frame.strict.sum())
    print("-" * 92)
    print(f"  total strict-AND signal bars      : {strict_total:6d}")
    print(
        f"  total bars at >=75% of conditions : {frame.g75.sum():6d}"
        f"  ({frame.g75.sum() / max(strict_total, 1):.0f}x more opportunity)"
    )
    print(f"  total bars at >=85% of conditions : {frame.g85.sum():6d}")
    print(f"  strategies with <10 strict signals: {(frame.strict < 10).sum()}/{len(frame)}")
    print()
    print("  Note: with only 4-6 AND-conditions, '>=85%' rounds back to 'all of them',")
    print("  which is why it tracks the strict column.  >=75% is the meaningful gate.")


if __name__ == "__main__":
    main()
