"""Performance statistics for a set of trades."""

from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from .engine import BacktestResult


def max_drawdown(equity: pd.Series) -> tuple[float, float]:
    """Return (max drawdown in quote currency, max drawdown in percent)."""
    if equity.empty:
        return 0.0, 0.0
    peak = equity.cummax()
    drawdown = equity - peak
    dd_pct = (drawdown / peak.replace(0.0, np.nan)) * 100.0
    return float(drawdown.min()), float(dd_pct.min() if dd_pct.notna().any() else 0.0)


def _streak(values: list[bool]) -> int:
    best = current = 0
    for value in values:
        current = current + 1 if value else 0
        best = max(best, current)
    return best


def summarize(result: BacktestResult, initial_equity: float) -> dict:
    """Condense one backtest into the numbers a discretionary trader actually uses."""
    frame = result.trades_frame
    stats: dict[str, object] = {
        "strategy": result.strategy_id,
        "side": result.side,
        "timeframe": result.timeframe,
        "raw_signals": result.raw_signals,
        "signals": result.signals,
        "trades": int(len(frame)),
        "rejected_signals": int(sum(result.rejected.values())),
        "rejected_by_reason": {k: int(v) for k, v in sorted(result.rejected.items()) if v},
        "blocked_by_daily_loss": result.blocked_by_daily_loss,
        "inactive_filters": sorted(result.skipped_filters),
    }
    if frame.empty:
        stats.update(
            {
                "wins": 0,
                "losses": 0,
                "win_rate": 0.0,
                "net_pnl": 0.0,
                "return_pct": 0.0,
                "profit_factor": 0.0,
                "expectancy_r": 0.0,
                "avg_r": 0.0,
                "max_dd_pct": 0.0,
                "fees": 0.0,
                "funding": 0.0,
                "liquidations": 0,
                "avg_bars_held": 0.0,
                "avg_mfe_r": 0.0,
                "avg_mae_r": 0.0,
                "max_consecutive_losses": 0,
                "avg_gross_r": 0.0,
                "avg_cost_r": 0.0,
                "breakeven_win_rate": 0.0,
                "exit_reasons": {},
                "final_equity": round(initial_equity, 2),
            }
        )
        return stats

    net = frame["net_pnl"]
    wins = net[net > 0]
    losses = net[net <= 0]
    gross_profit = float(wins.sum())
    gross_loss = float(-losses.sum())
    dd_abs, dd_pct = max_drawdown(result.equity_curve)
    final_equity = float(frame["equity_after"].iloc[-1])
    # cost drag: how much of one R the round-trip fees and funding eat
    cost_r = float((frame["fees"] + frame["funding"]).div(frame["risk_amount"]).mean())
    gross_r = float(frame["gross_pnl"].div(frame["risk_amount"]).mean())
    avg_win_r = float(frame.loc[net > 0, "r_multiple"].mean()) if len(wins) else 0.0
    avg_loss_r = float(-frame.loc[net <= 0, "r_multiple"].mean()) if len(losses) else 0.0
    breakeven_wr = (
        100.0 * avg_loss_r / (avg_win_r + avg_loss_r) if (avg_win_r + avg_loss_r) > 0 else 0.0
    )

    stats.update(
        {
            "wins": int(len(wins)),
            "losses": int(len(losses)),
            "win_rate": round(100.0 * len(wins) / len(frame), 2),
            "net_pnl": round(float(net.sum()), 2),
            "return_pct": round(100.0 * (final_equity - initial_equity) / initial_equity, 2),
            "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss > 0 else float("inf"),
            "expectancy_r": round(float(frame["r_multiple"].mean()), 3),
            "avg_r": round(float(frame["r_multiple"].mean()), 3),
            "avg_win": round(float(wins.mean()), 2) if len(wins) else 0.0,
            "avg_loss": round(float(losses.mean()), 2) if len(losses) else 0.0,
            "best_trade": round(float(net.max()), 2),
            "worst_trade": round(float(net.min()), 2),
            "max_dd_abs": round(dd_abs, 2),
            "max_dd_pct": round(dd_pct, 2),
            "fees": round(float(frame["fees"].sum()), 2),
            "funding": round(float(frame["funding"].sum()), 2),
            "liquidations": int((frame["exit_reason"] == "liquidation").sum()),
            "avg_bars_held": round(float(frame["bars_held"].mean()), 1),
            "avg_leverage": round(float(frame["leverage"].mean()), 2),
            "avg_mfe_r": round(float(frame["mfe_r"].mean()), 2),
            "avg_mae_r": round(float(frame["mae_r"].mean()), 2),
            "max_consecutive_losses": _streak(list(net <= 0)),
            "avg_gross_r": round(gross_r, 3),
            "avg_cost_r": round(cost_r, 3),
            "breakeven_win_rate": round(breakeven_wr, 1),
            "exit_reasons": dict(Counter(frame["exit_reason"])),
            "final_equity": round(final_equity, 2),
        }
    )
    return stats


def portfolio_curve(results: list[BacktestResult], initial_equity: float) -> pd.Series:
    """Equity of a book that funds every strategy with its own ``initial_equity``.

    Each strategy is an independent account, so the starting capital of the book
    is ``initial_equity * number_of_strategies``; using a single account's equity
    as the base would report a meaningless drawdown percentage.
    """
    frames = [r.trades_frame for r in results if not r.trades_frame.empty]
    if not frames:
        return pd.Series(dtype=float)
    trades = pd.concat(frames).sort_values("exit_time")
    book = initial_equity * max(len(results), 1)
    return pd.Series(
        book + trades["net_pnl"].cumsum().to_numpy(),
        index=pd.DatetimeIndex(trades["exit_time"]),
    )
