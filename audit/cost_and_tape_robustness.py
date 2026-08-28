"""Robustness sweeps the single committed backtest run cannot answer.

A. COST SENSITIVITY - sweeping the taker fee to zero isolates the *gross* rule
   edge from the fee drag, answering "is the loss caused by the rules or by the
   cost structure?".
B. TAPE STABILITY - the committed report rests on ONE simulated path.  Re-running
   across independent seeds shows whether the verdict is a property of the rules
   or an artefact of one random walk.

IMPORTANT: exchange APIs are firewalled in this sandbox, so this runs on the
project's SIMULATED tape.  A driftless random walk contains no exploitable
structure, so these sweeps validate MECHANICS AND COSTS, not edge.  The
frictionless row is the control: it should land near 0.00 R, and if it does not,
the engine is manufacturing edge that is not there.

Usage:  BTCSCALP_ROOT=/tmp/src python audit/cost_and_tape_robustness.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from _common import BASELINE_SEED, END, START, STRATEGY_DIR, TRADE_START

from btcscalp.engine import ExecConfig
from btcscalp.runner import load_dataset, run_all
from btcscalp.spec import load_all

SPECS = load_all(STRATEGY_DIR)
SEEDS = (BASELINE_SEED, 1, 7, 42, 99, 123, 777, 2024, 5150, 8888, 31337, 65535)

# (taker_fee, slippage); the baseline pair is what the committed report used
COST_GRID = (
    (0.0000, 0.0000),  # frictionless control: pure rule edge
    (0.0000, 0.0002),  # slippage only
    (0.0002, 0.0002),  # maker-ish
    (0.0005, 0.0002),  # BASELINE - Binance USDS-M VIP0 taker
    (0.0005, 0.0005),  # stressed slippage
    (0.0010, 0.0010),  # severe stress
)
BASELINE_COSTS = (0.0005, 0.0002)


def run(seed: int, fee: float, slippage: float) -> pd.DataFrame:
    dataset = load_dataset(source="synthetic", start=START, end=END, seed=seed)
    config = ExecConfig(initial_equity=1000.0, taker_fee=fee, slippage=slippage)
    trades: list[dict] = []
    for result in run_all(SPECS, dataset, config=config, trade_start=TRADE_START):
        trades.extend(result.trades)
    return pd.DataFrame(trades)


def stats(trades: pd.DataFrame) -> dict[str, float]:
    if trades.empty:
        return {"n": 0, "winrate": np.nan, "expR": np.nan, "net": np.nan, "pf": np.nan}
    won = trades.loc[trades.net_pnl > 0, "net_pnl"].sum()
    lost = -trades.loc[trades.net_pnl <= 0, "net_pnl"].sum()
    return {
        "n": len(trades),
        "winrate": (trades.net_pnl > 0).mean() * 100,
        "expR": trades.r_multiple.mean(),
        "net": trades.net_pnl.sum(),
        "pf": won / lost if lost > 0 else np.inf,
    }


def main() -> None:
    print("=" * 78)
    print(f"A. COST SENSITIVITY  (seed {BASELINE_SEED}, the committed baseline tape)")
    print("=" * 78)
    header = f"{'taker fee':>10} {'slippage':>9} {'trades':>7} {'win%':>7}"
    print(f"{header} {'exp R':>8} {'net USDT':>10} {'PF':>6}")
    for fee, slippage in COST_GRID:
        s = stats(run(BASELINE_SEED, fee, slippage))
        tag = "  <-- V1 BASELINE" if (fee, slippage) == BASELINE_COSTS else ""
        print(
            f"{fee * 100:9.3f}% {slippage * 100:8.3f}% {s['n']:7.0f} {s['winrate']:6.1f}% "
            f"{s['expR']:+8.3f} {s['net']:+10.2f} {s['pf']:6.2f}{tag}"
        )

    print()
    print("=" * 78)
    print(f"B. TAPE STABILITY  (baseline costs, {len(SEEDS)} independent simulated tapes)")
    print("=" * 78)
    print(f"{'seed':>6} {'trades':>7} {'win%':>7} {'exp R':>8} {'net USDT':>10} {'PF':>6}")

    rows = []
    for seed in SEEDS:
        s = stats(run(seed, *BASELINE_COSTS))
        rows.append(s)
        print(
            f"{seed:6d} {s['n']:7.0f} {s['winrate']:6.1f}% {s['expR']:+8.3f} "
            f"{s['net']:+10.2f} {s['pf']:6.2f}"
        )

    exp = np.array([r["expR"] for r in rows])
    net = np.array([r["net"] for r in rows])
    n = np.array([r["n"] for r in rows], dtype=float)
    print("-" * 78)
    print(f"  mean expectancy {exp.mean():+.3f} R   std {exp.std(ddof=1):.3f}")
    print(f"  tapes with positive expectancy: {(exp > 0).sum()}/{len(exp)}")
    print(f"  mean net {net.mean():+.2f} USDT   best {net.max():+.2f}   worst {net.min():+.2f}")
    print(f"  mean trades per tape {n.mean():.0f} across all {len(SPECS)} strategies")
    print(f"  => mean trades PER STRATEGY per ~3 trading weeks: {n.mean() / len(SPECS):.1f}")


if __name__ == "__main__":
    main()
