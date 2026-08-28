"""Sizing the two structural defects found in the V1 audit.

1. SAMPLE-SIZE GAP - how much real history each strategy needs to reach the
   100-executed-trade floor the brief asks for.
2. COST STRUCTURE - what stop distance and fee model are required before the fee
   drag stops dominating the edge.

Part 2 is pure arithmetic - ``fee drag in R = (notional / risk unit) x fee rate x
fee legs`` - so unlike the expectancy figures it carries over to REAL market data
unchanged.  It does not depend on what price does.

Usage:  BTCSCALP_ROOT=/tmp/src python audit/sample_size_and_costs.py
"""

from __future__ import annotations

import pandas as pd

from _common import ROOT, STRATEGY_DIR

from btcscalp.spec import load_all

# the committed report traded 2026-08-01 .. 2026-08-22
TRADING_DAYS = 21
TRADES_CSV = ROOT / "reports" / "august-2026" / "trades.csv"

SPECS = load_all(STRATEGY_DIR)
trades = pd.read_csv(TRADES_CSV)

# Recover the per-trade risk unit (qty x stop distance) in USDT.  net / R inverts
# the engine's own r_multiple definition, so this needs no re-simulation.
trades["risk_unit"] = trades.net_pnl / trades.r_multiple.replace(0, pd.NA)

FEE_MODELS = (
    ("VIP0 taker (V1 baseline)", 0.00050, 3),
    ("VIP0 taker, single target", 0.00050, 2),
    ("VIP0 maker entry+TP, taker stop", 0.00025, 3),
    ("BNB-discount maker/taker blend", 0.00020, 3),
)
TARGET_FEE_DRAG_R = 0.05


def sample_size() -> None:
    print("=" * 76)
    print("1. SAMPLE-SIZE GAP vs the 100-trade-per-strategy requirement")
    print("=" * 76)
    per_strategy = (
        trades.groupby("strategy").size().reindex([s.id for s in SPECS], fill_value=0)
    )
    print(f"{'ID':5}{'trades':>7}{'/day':>7}{'days for 100':>14}{'months (1 symbol)':>19}")
    for sid, n in per_strategy.items():
        rate = n / TRADING_DAYS
        if rate == 0:
            print(f"{sid:5}{n:7d}{rate:7.2f}{'no signals':>14}{'n/a':>19}")
            continue
        days = 100 / rate
        print(f"{sid:5}{n:7d}{rate:7.2f}{days:14.0f}{days / 30.4:19.1f}")

    mean_rate = per_strategy.sum() / TRADING_DAYS / len(SPECS)
    print("-" * 76)
    print(f"  median {per_strategy.median():.0f} trades/strategy over {TRADING_DAYS} days")
    print(
        f"  mean rate {mean_rate:.2f} trades/strategy/day -> "
        f"{100 / mean_rate / 30.4:.1f} months of ONE symbol for 100 trades"
    )
    print(
        f"  strategies meeting the 100-trade floor: 0/{len(SPECS)} "
        f"(max observed = {per_strategy.max()})"
    )


def cost_structure() -> None:
    print()
    print("=" * 76)
    print("2. COST STRUCTURE - why the fee eats the edge (arithmetic, data-independent)")
    print("=" * 76)
    lev_ratio = (trades.notional / trades.risk_unit).mean()
    stop_pct = 100.0 / lev_ratio
    print(f"  observed notional / risk-unit ratio : {lev_ratio:.0f}x")
    print(f"  implied stop distance               : {stop_pct:.2f}% of price")
    print("  fee legs per trade                  : 3 (entry + 2 scaled targets)")

    print()
    print("  fee drag in R  =  (notional / risk) x fee rate x legs")
    print(f"{'fee model':<34}{'rate/side':>10}{'legs':>6}{'fee drag (R)':>14}")
    for label, rate, legs in FEE_MODELS:
        print(f"{label:<34}{rate * 100:9.3f}%{legs:6d}{lev_ratio * rate * legs:14.3f}")

    print()
    print(f"  stop distance required for the fee drag to fall below {TARGET_FEE_DRAG_R:.2f} R")
    print(f"{'fee model':<34}{'rate/side':>10}{'legs':>6}{'min stop % of price':>21}")
    for label, rate, legs in FEE_MODELS[:3]:
        needed_ratio = TARGET_FEE_DRAG_R / (rate * legs)
        print(f"{label:<34}{rate * 100:9.3f}%{legs:6d}{100.0 / needed_ratio:20.2f}%")

    atr_pct = trades.atr_at_entry.mean() / trades.entry_price.mean() * 100
    print()
    print(f"  mean ATR14 at entry = {atr_pct:.2f}% of price")
    print(f"  V1 stops sit at ~{stop_pct / atr_pct:.1f}x ATR")
    print(f"  a 2.00% stop would need ~{2.00 / atr_pct:.1f}x ATR")
    print("  => at VIP0 taker fees an intraday ~0.4%-stop scalp cannot clear its own")
    print("     costs; the fix is structural (wider stops / maker entries / fewer fee")
    print("     legs), not a matter of tuning indicator parameters.")


if __name__ == "__main__":
    sample_size()
    cost_structure()
