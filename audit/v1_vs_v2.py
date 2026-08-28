"""V1 vs V2: does widening the stop and cutting fee legs repair the cost drag?

V1 = the committed rule set, untouched.  The baseline is never modified in place,
     so the "before" picture stays auditable (brief section 29).
V2 = IDENTICAL entry and exit rules.  Only the cost-facing risk plumbing changes:
       * stop distance scaled by k -> fewer risk units per unit of notional
       * one target instead of two -> 2 fee legs instead of 3
       * leverage cap divided by k -> margin stays sane at the wider stop

Entry logic is deliberately untouched, so any change is attributable to the cost
structure alone.

Runs on SIMULATED data, so read the ``fee drag`` column - which is arithmetic and
transfers to real data - rather than the expectancy column, which cannot show edge
on a driftless random walk.

Usage:  BTCSCALP_ROOT=/tmp/src python audit/v1_vs_v2.py
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from _common import BASELINE_SEED, END, START, STRATEGY_DIR, TRADE_START

from btcscalp.engine import ExecConfig
from btcscalp.runner import load_dataset, run_all
from btcscalp.spec import Target, load_all

BASE_SPECS = load_all(STRATEGY_DIR)
CONFIG = ExecConfig(initial_equity=1000.0, taker_fee=0.0005, slippage=0.0002)
SEEDS = (BASELINE_SEED, 1, 7, 42, 99, 123, 777, 2024)

VARIANTS = (
    ("V1 BASELINE (untouched)", 1.0, False),
    ("V2a stop x2, 2 targets", 2.0, False),
    ("V2b stop x2, 1 target", 2.0, True),
    ("V2c stop x4, 1 target", 4.0, True),
    ("V2d stop x6, 1 target", 6.0, True),
)


def widen(specs, k: float, single_target: bool):
    """Scale every stop-distance knob by ``k`` and optionally collapse the targets."""
    out = []
    for spec in specs:
        risk = spec.risk
        changes = {
            "stop_atr_mult": risk.stop_atr_mult * k,
            "stop_percent": risk.stop_percent * k,
            "stop_buffer_atr": risk.stop_buffer_atr * k,
            "max_leverage": max(1.0, risk.max_leverage / k),
        }
        if single_target:
            changes["targets"] = (Target(2.0, 1.0),)
        out.append(dataclasses.replace(spec, risk=dataclasses.replace(risk, **changes)))
    return out


def run(specs, seed: int) -> pd.DataFrame | None:
    dataset = load_dataset(source="synthetic", start=START, end=END, seed=seed)
    trades: list[dict] = []
    for result in run_all(specs, dataset, config=CONFIG, trade_start=TRADE_START):
        trades.extend(result.trades)
    if not trades:
        return None
    frame = pd.DataFrame(trades)
    frame["risk_unit"] = frame.net_pnl / frame.r_multiple.replace(0, np.nan)
    return frame


def main() -> None:
    print("=" * 86)
    print(f"V1 vs V2 - averaged over {len(SEEDS)} independent simulated tapes, baseline costs")
    print("=" * 86)
    print(f"{'variant':<30}{'trades':>7}{'stop%':>8}{'fee drag R':>12}{'exp R':>9}{'win%':>7}{'PF':>7}")

    for label, k, single_target in VARIANTS:
        specs = BASE_SPECS if (k == 1.0 and not single_target) else widen(BASE_SPECS, k, single_target)
        tapes = 0
        n = fee_r = exp = winrate = stop_pct = won = lost = 0.0
        for seed in SEEDS:
            frame = run(specs, seed)
            if frame is None:
                continue
            tapes += 1
            n += len(frame)
            fee_r += (frame.fees / frame.risk_unit).mean()
            exp += frame.r_multiple.mean()
            winrate += (frame.net_pnl > 0).mean() * 100
            stop_pct += (100.0 / (frame.notional / frame.risk_unit)).mean()
            won += frame.loc[frame.net_pnl > 0, "net_pnl"].sum()
            lost += -frame.loc[frame.net_pnl <= 0, "net_pnl"].sum()
        profit_factor = won / lost if lost else np.nan
        print(
            f"{label:<30}{n / tapes:7.0f}{stop_pct / tapes:8.2f}{fee_r / tapes:12.3f}"
            f"{exp / tapes:+9.3f}{winrate / tapes:7.1f}{profit_factor:7.2f}"
        )

    print("-" * 86)
    print("Read: 'fee drag R' is the share of each trade's risk budget consumed by fees.")
    print("Expectancy stays near zero because the simulated tape is a driftless random")
    print("walk with no exploitable structure - it validates mechanics and costs, NOT edge.")


if __name__ == "__main__":
    main()
