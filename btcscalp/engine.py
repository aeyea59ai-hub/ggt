"""Execution engine for leveraged BTC perpetual intraday strategies.

Modelling choices (all deliberately conservative - a backtest that flatters the
strategy is worse than useless):

* **Signals are evaluated on a closed bar, filled at the *open of the next bar*.**
  No strategy can act on a price it could not have seen.
* **Exits are resolved on the finest available timeframe.**  A 15-minute strategy
  has its stop/target path replayed over the underlying 5-minute bars, which
  removes most of the "did the stop or the target hit first?" ambiguity.
* **If both the stop and the target sit inside the same fine bar, the stop wins.**
* **Costs are always charged:** taker fee on entry and on every exit, slippage on
  market orders, and perpetual funding every 8 hours while the position is open.
* **Liquidation is simulated** on isolated margin with a maintenance-margin rate,
  because with leverage the liquidation price - not the stop - is often the real
  risk.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import rules as rule_engine
from .spec import StrategySpec

FUNDING_HOURS = (0, 8, 16)


@dataclass
class ExecConfig:
    """Account and cost assumptions. Defaults ~ Binance USDⓈ-M retail (VIP 0)."""

    initial_equity: float = 1000.0
    taker_fee: float = 0.0005  # 0.05 % per side, market order
    slippage: float = 0.0002  # 0.02 % adverse on market orders
    weekend_slippage_mult: float = 2.0  # weekend books are 2-4x thinner
    funding_rate: float = 0.0001  # 0.01 % per 8 h, the usual clamp/neutral value
    maintenance_margin_rate: float = 0.004  # 0.4 % - Binance BTCUSDT tier 1
    margin_allocation: float = 0.90  # max share of equity locked as margin
    max_daily_loss_pct: float = 6.0  # circuit breaker, 0 disables
    warmup_bars: int = 200
    min_notional: float = 5.0
    risk_pct_override: float | None = None
    leverage_override: float | None = None


@dataclass
class BacktestResult:
    """Trades plus the full signal ledger: raw -> eligible -> rejected -> executed.

    ``signals`` counts the *eligible* signals (rule conditions true inside the
    strategy's own session and the requested trading window).  Every eligible
    signal that did not become a trade is booked in ``rejected`` under the reason
    it was dropped, so ``signals == len(trades) + sum(rejected.values())`` always
    holds and no signal can quietly disappear.
    """

    strategy_id: str
    side: str
    timeframe: str
    trades: list[dict] = field(default_factory=list)
    equity_curve: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    signals: int = 0
    raw_signals: int = 0
    skipped_filters: set[str] = field(default_factory=set)
    rejected: Counter = field(default_factory=Counter)

    @property
    def trades_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.trades)

    @property
    def blocked_by_daily_loss(self) -> int:
        return int(self.rejected["daily_loss_limit"])


def _tf_bar_bounds(base_index: pd.DatetimeIndex, tf_index: pd.DatetimeIndex) -> np.ndarray:
    """Map every timeframe bar to its [start, end) slice of base bars."""
    starts = np.searchsorted(base_index.values, tf_index.values, side="left")
    ends = np.append(starts[1:], len(base_index))
    return np.column_stack([starts, ends])


def _slippage_at(ts: pd.Timestamp, config: ExecConfig) -> float:
    """Slippage is materially worse on weekends: institutional desks step away."""
    return config.slippage * (config.weekend_slippage_mult if ts.dayofweek >= 5 else 1.0)


def _initial_stop(spec: StrategySpec, features: pd.DataFrame, i: int, entry: float) -> float:
    risk = spec.risk
    atr = float(features["atr14"].iat[i])
    if not np.isfinite(atr) or atr <= 0:
        return float("nan")
    if risk.stop_type == "atr":
        distance = risk.stop_atr_mult * atr
        return entry - distance if spec.side == "long" else entry + distance
    if risk.stop_type == "percent":
        distance = entry * risk.stop_percent / 100.0
        return entry - distance if spec.side == "long" else entry + distance
    if risk.stop_type == "level":
        # e.g. a Fibonacci invalidation: stop just beyond the 0.786 retracement
        if risk.stop_level not in features.columns:
            return float("nan")
        level = float(features[risk.stop_level].iat[i])
        buffer_ = risk.stop_buffer_atr * atr
        return level - buffer_ if spec.side == "long" else level + buffer_
    if risk.stop_type == "swing":
        window = slice(max(0, i - risk.stop_lookback + 1), i + 1)
        buffer_ = risk.stop_buffer_atr * atr
        if spec.side == "long":
            return float(features["low"].iloc[window].min()) - buffer_
        return float(features["high"].iloc[window].max()) + buffer_
    raise ValueError(f"unsupported stop_type {risk.stop_type!r}")


def backtest_strategy(
    spec: StrategySpec,
    features: pd.DataFrame,
    base: pd.DataFrame,
    config: ExecConfig | None = None,
    trade_start: pd.Timestamp | None = None,
) -> BacktestResult:
    """Run one strategy over one dataset and return its trades and equity curve."""
    config = config or ExecConfig()
    result = BacktestResult(spec.id, spec.side, spec.timeframe)

    entries = rule_engine.evaluate(spec.entry, features, result.skipped_filters)
    exits = (
        rule_engine.evaluate(spec.exit_rules, features, result.skipped_filters)
        if not spec.exit_rules.is_empty()
        else pd.Series(False, index=features.index)
    )

    hours = set(spec.hours_utc)
    days = set(spec.days)
    session_ok = pd.Series(
        [(ts.hour in hours) and (ts.dayofweek in days) for ts in features.index],
        index=features.index,
    )
    tradable = entries & session_ok
    if trade_start is not None:
        tradable &= features.index >= trade_start
    result.raw_signals = int(entries.sum())
    result.signals = int(tradable.sum())

    bounds = _tf_bar_bounds(base.index, features.index)
    base_open = base["open"].to_numpy(dtype=float)
    base_high = base["high"].to_numpy(dtype=float)
    base_low = base["low"].to_numpy(dtype=float)
    base_close = base["close"].to_numpy(dtype=float)
    base_index = base.index
    n_base = len(base_index)
    n_tf = len(features)

    tradable_a = tradable.to_numpy()
    exits_a = exits.to_numpy()
    atr_a = features["atr14"].to_numpy(dtype=float)

    direction = spec.direction
    risk = spec.risk
    fee = config.taker_fee
    mmr = config.maintenance_margin_rate
    risk_pct = config.risk_pct_override if config.risk_pct_override is not None else risk.risk_pct
    max_leverage = (
        config.leverage_override if config.leverage_override is not None else risk.max_leverage
    )

    equity = config.initial_equity
    equity_points: list[tuple[pd.Timestamp, float]] = [(features.index[0], equity)]
    day_start_equity: dict[pd.Timestamp, float] = {}
    day_pnl: dict[pd.Timestamp, float] = {}

    i = max(config.warmup_bars, 1)
    # signals inside the indicator warm-up window were never actionable
    result.rejected["warmup"] += int(tradable_a[:i].sum())
    while i < n_tf:
        if not tradable_a[i]:
            i += 1
            continue

        day = features.index[i].normalize()
        day_start_equity.setdefault(day, equity)
        if config.max_daily_loss_pct > 0:
            loss_limit = -abs(config.max_daily_loss_pct) / 100.0 * day_start_equity[day]
            if day_pnl.get(day, 0.0) <= loss_limit:
                result.rejected["daily_loss_limit"] += 1
                i += 1
                continue

        entry_bar = i + 1
        if entry_bar >= n_tf or int(bounds[entry_bar, 0]) >= n_base:
            # the signal closed on the last bar: there is no next open to fill at
            result.rejected["no_execution_bar"] += 1
            i += 1
            continue
        b_entry = int(bounds[entry_bar, 0])
        raw_entry = base_open[b_entry]
        entry_slip = _slippage_at(base_index[b_entry], config)
        entry_price = (
            raw_entry * (1 + entry_slip) if direction > 0 else raw_entry * (1 - entry_slip)
        )

        stop = _initial_stop(spec, features, i, entry_price)
        stop_distance = (entry_price - stop) * direction
        if not np.isfinite(stop_distance) or stop_distance <= 0:
            result.rejected["invalid_stop"] += 1
            i += 1
            continue

        risk_amount = equity * risk_pct / 100.0
        qty = risk_amount / stop_distance
        notional = qty * entry_price
        max_notional = equity * max_leverage * config.margin_allocation
        size_capped = notional > max_notional
        if size_capped:
            qty = max_notional / entry_price
            notional = qty * entry_price
        if notional < config.min_notional:
            result.rejected["below_min_notional"] += 1
            i += 1
            continue

        leverage = min(
            max_leverage, max(1.0, np.ceil(notional / (equity * config.margin_allocation)))
        )
        margin = notional / leverage
        # isolated margin: liquidation when margin - loss <= MMR * notional
        liq_price = (
            entry_price * (1 - 1 / leverage) / (1 - mmr)
            if direction > 0
            else entry_price * (1 + 1 / leverage) / (1 + mmr)
        )

        targets = [
            (entry_price + direction * t.r * stop_distance, t.portion, t.r) for t in risk.targets
        ]
        target_idx = 0
        remaining = qty
        realized = 0.0
        fees_paid = qty * entry_price * fee
        funding_paid = 0.0
        mfe = 0.0
        mae = 0.0
        exit_price = float("nan")
        exit_reason = "open"
        exit_ts = base_index[-1]
        exit_tf_bar = n_tf - 1
        stop_moved_to_be = False
        atr_at_entry = atr_a[i]

        tf_j = entry_bar
        while tf_j < n_tf and remaining > 0:
            b0, b1 = int(bounds[tf_j, 0]), int(bounds[tf_j, 1])
            b0 = max(b0, b_entry)
            for b in range(b0, min(b1, n_base)):
                ts = base_index[b]
                if ts.hour in FUNDING_HOURS and ts.minute == 0 and b > b_entry:
                    funding_paid += remaining * base_close[b] * config.funding_rate * direction

                # direction-adjusted PnL per unit at the bar's extremes: for a long
                # the high is the favourable side, for a short it is the low
                excursion_up = (base_high[b] - entry_price) * direction
                excursion_dn = (base_low[b] - entry_price) * direction
                mfe = max(mfe, excursion_up if direction > 0 else excursion_dn)
                mae = min(mae, excursion_dn if direction > 0 else excursion_up)

                hit_liq = base_low[b] <= liq_price if direction > 0 else base_high[b] >= liq_price
                if hit_liq:
                    exit_price = liq_price
                    realized += remaining * (exit_price - entry_price) * direction
                    fees_paid += remaining * exit_price * fee
                    remaining = 0.0
                    exit_reason = "liquidation"
                    exit_ts, exit_tf_bar = ts, tf_j
                    break

                hit_stop = base_low[b] <= stop if direction > 0 else base_high[b] >= stop
                if hit_stop:
                    # conservative: a stop that gaps through is filled with slippage
                    bar_slip = _slippage_at(ts, config)
                    exit_price = (
                        stop * (1 - bar_slip) if direction > 0 else stop * (1 + bar_slip)
                    )
                    realized += remaining * (exit_price - entry_price) * direction
                    fees_paid += remaining * exit_price * fee
                    remaining = 0.0
                    exit_reason = "stop" if not stop_moved_to_be else "breakeven_stop"
                    exit_ts, exit_tf_bar = ts, tf_j
                    break

                while target_idx < len(targets) and remaining > 0:
                    level, portion, r_mult = targets[target_idx]
                    reached = base_high[b] >= level if direction > 0 else base_low[b] <= level
                    if not reached:
                        break
                    part = min(remaining, qty * portion)
                    realized += part * (level - entry_price) * direction
                    fees_paid += part * level * fee
                    remaining -= part
                    target_idx += 1
                    exit_price = level
                    exit_ts, exit_tf_bar = ts, tf_j
                    exit_reason = f"target{target_idx}"
                    if risk.breakeven_at_r is not None and r_mult >= risk.breakeven_at_r:
                        stop = entry_price
                        stop_moved_to_be = True
                if remaining <= 1e-12:
                    break

            if remaining <= 1e-12:
                break

            # ---- end of the timeframe bar: manage the position -------------
            close_px = features["close"].iat[tf_j]
            open_r = (close_px - entry_price) * direction / stop_distance
            if risk.breakeven_at_r is not None and open_r >= risk.breakeven_at_r:
                if direction > 0:
                    stop = max(stop, entry_price)
                else:
                    stop = min(stop, entry_price)
                stop_moved_to_be = True
            if risk.trail_atr_mult is not None and open_r >= risk.trail_activate_r:
                atr_now = atr_a[tf_j]
                if np.isfinite(atr_now):
                    trail = (
                        close_px - risk.trail_atr_mult * atr_now
                        if direction > 0
                        else close_px + risk.trail_atr_mult * atr_now
                    )
                    stop = max(stop, trail) if direction > 0 else min(stop, trail)

            bars_held = tf_j - entry_bar + 1
            want_exit = bool(exits_a[tf_j]) or (
                risk.time_stop_bars > 0 and bars_held >= risk.time_stop_bars
            )
            if want_exit:
                b_next = int(bounds[tf_j, 1])
                if b_next < n_base:
                    raw = base_open[b_next]
                    exit_slip = _slippage_at(base_index[b_next], config)
                    exit_price = (
                        raw * (1 - exit_slip) if direction > 0 else raw * (1 + exit_slip)
                    )
                    exit_ts = base_index[b_next]
                else:
                    exit_price = base_close[-1]
                    exit_ts = base_index[-1]
                realized += remaining * (exit_price - entry_price) * direction
                fees_paid += remaining * exit_price * fee
                remaining = 0.0
                exit_reason = "signal_exit" if bool(exits_a[tf_j]) else "time_stop"
                exit_tf_bar = tf_j
                break

            tf_j += 1

        if remaining > 1e-12:  # dataset ended with the position still open
            exit_price = base_close[-1]
            realized += remaining * (exit_price - entry_price) * direction
            fees_paid += remaining * exit_price * fee
            exit_ts = base_index[-1]
            exit_tf_bar = n_tf - 1
            exit_reason = "end_of_data"
            remaining = 0.0

        net = realized - fees_paid - funding_paid
        equity += net
        day_pnl[day] = day_pnl.get(day, 0.0) + net
        equity_points.append((exit_ts, equity))

        result.trades.append(
            {
                "strategy": spec.id,
                "side": spec.side,
                "timeframe": spec.timeframe,
                "signal_time": features.index[i],
                "entry_time": base_index[b_entry],
                "exit_time": exit_ts,
                "entry_price": round(entry_price, 2),
                "stop_price": round(_initial_stop(spec, features, i, entry_price), 2),
                "final_stop": round(stop, 2),
                "exit_price": round(float(exit_price), 2),
                "liq_price": round(liq_price, 2),
                "qty": round(qty, 6),
                "notional": round(notional, 2),
                "leverage": round(float(leverage), 2),
                "margin": round(margin, 2),
                "risk_amount": round(min(risk_amount, qty * stop_distance), 2),
                "atr_at_entry": round(float(atr_at_entry), 2),
                "size_capped": bool(size_capped),
                "gross_pnl": round(realized, 4),
                "fees": round(fees_paid, 4),
                "funding": round(funding_paid, 4),
                "net_pnl": round(net, 4),
                "r_multiple": round(net / (qty * stop_distance), 3)
                if qty * stop_distance
                else 0.0,
                "mfe_r": round(mfe / stop_distance, 3),
                "mae_r": round(mae / stop_distance, 3),
                "bars_held": int(exit_tf_bar - entry_bar + 1),
                "exit_reason": exit_reason,
                "equity_after": round(equity, 2),
            }
        )

        next_i = max(exit_tf_bar + 1, entry_bar + 1)
        # eligible signals that fired while this trade was still running
        result.rejected["position_open"] += int(tradable_a[i + 1 : next_i].sum())
        i = next_i

    curve = pd.Series(
        [v for _, v in equity_points], index=pd.DatetimeIndex([t for t, _ in equity_points])
    )
    result.equity_curve = curve[~curve.index.duplicated(keep="last")]
    return result
