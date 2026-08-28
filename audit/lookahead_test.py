"""Look-ahead audit: truncation invariance of every feature and every entry signal.

Principle: a causal pipeline must produce the same value for bar ``t`` whether it
is fed ``data[0:t+1]`` or ``data[0:N]`` with ``N >> t``.  Any column whose value at
``t`` changes once *future* bars are appended is contaminated by look-ahead bias.

Only the END of the dataset is truncated, never the start, so indicator warm-up is
identical between the two runs and cannot itself cause a mismatch.

Usage:  BTCSCALP_ROOT=/tmp/src python audit/lookahead_test.py
"""

from __future__ import annotations

import numpy as np

from _common import BASELINE_SEED, END, START, STRATEGY_DIR  # noqa: F401

from btcscalp import rules as rule_engine
from btcscalp.data import resample_ohlcv, synthetic_ohlcv
from btcscalp.features import build_features
from btcscalp.runner import build_feature_cache, higher_timeframe, normalise_timeframe
from btcscalp.spec import load_all

BASE = synthetic_ohlcv(START, END, "5min", seed=BASELINE_SEED, start_price=60000.0)
SPECS = load_all(STRATEGY_DIR)
CUTS = (0.55, 0.70, 0.85)

# The final bars of a truncated run are legitimately unknowable (a fractal pivot
# needs `right` future bars; a resampled bar needs its window to close).  Compare
# only bars that are strictly interior to both runs.
GUARD_TF_BARS = 12


def _source(base, tf: str):
    return base if tf == "5min" else resample_ohlcv(base, tf)


def compare_features(tf: str) -> dict[str, int]:
    """Return ``{column: worst mismatch count}`` for one timeframe."""
    htf = higher_timeframe(tf)
    full = build_features(_source(BASE, tf), htf=htf)

    bad: dict[str, int] = {}
    for frac in CUTS:
        part = build_features(_source(BASE.iloc[: int(len(BASE) * frac)], tf), htf=htf)
        if len(part) <= GUARD_TF_BARS:
            continue
        overlap = part.index[:-GUARD_TF_BARS]
        a, b = full.loc[overlap], part.loc[overlap]
        for col in a.columns:
            x = a[col].to_numpy(dtype=float)
            y = b[col].to_numpy(dtype=float)
            diff = ~np.isclose(x, y, rtol=1e-9, atol=1e-9, equal_nan=True)
            if diff.any():
                bad[col] = max(bad.get(col, 0), int(diff.sum()))
    return bad


def compare_signals() -> dict[str, int]:
    """Return ``{strategy_id: worst mismatch count}`` over entry-signal series."""
    timeframes = [s.timeframe for s in SPECS]
    full_cache = build_feature_cache(BASE, timeframes)

    bad: dict[str, int] = {}
    for frac in CUTS:
        part_cache = build_feature_cache(BASE.iloc[: int(len(BASE) * frac)], timeframes)
        for spec in SPECS:
            tf = normalise_timeframe(spec.timeframe)
            full, part = full_cache[tf], part_cache[tf]
            if len(part) <= GUARD_TF_BARS:
                continue
            overlap = part.index[:-GUARD_TF_BARS]
            a = rule_engine.evaluate(spec.entry, full, set()).loc[overlap].to_numpy()
            b = rule_engine.evaluate(spec.entry, part, set()).loc[overlap].to_numpy()
            mismatch = int((a != b).sum())
            if mismatch:
                bad[spec.id] = max(bad.get(spec.id, 0), mismatch)
    return bad


def main() -> int:
    print(f"dataset: {len(BASE)} 5m bars  {BASE.index[0]} .. {BASE.index[-1]}")
    print(f"cuts: {list(CUTS)}   guard band: {GUARD_TF_BARS} timeframe bars\n")

    leaked = False
    print("=== FEATURE-LEVEL TRUNCATION INVARIANCE ===")
    for tf in ("5min", "15min", "1h"):
        bad = compare_features(tf)
        if bad:
            leaked = True
            print(f"  {tf}: {len(bad)} LEAKY column(s)")
            for col, n in sorted(bad.items(), key=lambda kv: -kv[1]):
                print(f"      LEAK  {col:28} {n} bars differ")
        else:
            print(f"  {tf}: all columns causal (0 mismatches)")

    print("\n=== STRATEGY ENTRY-SIGNAL TRUNCATION INVARIANCE ===")
    bad_signals = compare_signals()
    if bad_signals:
        leaked = True
        for sid, n in sorted(bad_signals.items()):
            print(f"      LEAK  {sid}: {n} signal bars differ")
    else:
        print(f"  all {len(SPECS)} strategies: entry signals identical (0 mismatches)")

    print("\nRESULT:", "LOOK-AHEAD DETECTED" if leaked else "NO LOOK-AHEAD DETECTED")
    return 1 if leaked else 0


if __name__ == "__main__":
    raise SystemExit(main())
