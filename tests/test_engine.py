"""Execution mechanics: fills, stops, targets, costs, leverage and liquidation.

Every test uses a hand-built tape so the expected numbers can be worked out on
paper - the point is to catch a silently wrong backtest, which is the classic
way a strategy pack becomes dangerous.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from btcscalp.engine import ExecConfig, backtest_strategy
from btcscalp.spec import StrategySpec

FREE = ExecConfig(  # cost-free account: makes the arithmetic exact
    taker_fee=0.0,
    slippage=0.0,
    funding_rate=0.0,
    warmup_bars=1,
    max_daily_loss_pct=0.0,
)


def tape(closes: list[float], highs=None, lows=None, start="2026-03-02 00:00") -> pd.DataFrame:
    n = len(closes)
    index = pd.date_range(start, periods=n, freq="5min")
    close = np.array(closes, dtype=float)
    open_ = np.concatenate([[close[0]], close[:-1]])
    high = np.array(highs, dtype=float) if highs else np.maximum(open_, close)
    low = np.array(lows, dtype=float) if lows else np.minimum(open_, close)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": np.ones(n)},
        index=index,
    )


def features_from(frame: pd.DataFrame, atr: float = 100.0, signal_at: int = 2) -> pd.DataFrame:
    out = frame.copy()
    out["atr14"] = atr
    out["go"] = 0.0
    out.iloc[signal_at, out.columns.get_loc("go")] = 1.0
    out["stay"] = 0.0
    return out


def spec_from(**overrides) -> StrategySpec:
    obj = {
        "id": "T1",
        "side": "long",
        "timeframe": "5min",
        "entry": {"all": [{"left": "go", "op": "eq", "right": 1.0}]},
        "exit": {"any": [{"left": "stay", "op": "eq", "right": 1.0}]},
        "risk": {
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 2.0, "portion": 1.0}],
            "time_stop_bars": 0,
            "max_leverage": 50,
            "risk_pct": 1.0,
        },
    }
    obj.update(overrides)
    return StrategySpec.from_obj(obj)


def test_entry_is_filled_at_the_next_bar_open_never_the_signal_close():
    frame = tape([100_000, 100_100, 100_200, 100_500, 100_900, 101_400])
    feats = features_from(frame, signal_at=2)
    result = backtest_strategy(spec_from(), feats, frame, config=FREE)
    trade = result.trades[0]
    assert trade["signal_time"] == frame.index[2]
    assert trade["entry_time"] == frame.index[3]
    assert trade["entry_price"] == pytest.approx(frame["open"].iloc[3])


def test_a_stop_out_costs_exactly_one_r_without_fees():
    # entry ~100_200, ATR 100 -> stop at 100_100; bar 4 trades down to 100_000
    frame = tape(
        [100_000, 100_100, 100_200, 100_250, 100_050, 100_050],
        highs=[100_050, 100_150, 100_250, 100_300, 100_260, 100_100],
        lows=[99_950, 100_050, 100_150, 100_200, 100_000, 100_000],
    )
    feats = features_from(frame, signal_at=2)
    result = backtest_strategy(spec_from(), feats, frame, config=FREE)
    trade = result.trades[0]
    assert trade["exit_reason"] == "stop"
    assert trade["r_multiple"] == pytest.approx(-1.0, abs=1e-3)


def test_a_target_pays_exactly_its_r_multiple_without_fees():
    frame = tape(
        [100_000, 100_100, 100_200, 100_250, 100_450, 100_500],
        highs=[100_050, 100_150, 100_250, 100_300, 100_460, 100_520],
        lows=[99_950, 100_050, 100_150, 100_200, 100_240, 100_400],
    )
    feats = features_from(frame, signal_at=2)
    result = backtest_strategy(spec_from(), feats, frame, config=FREE)
    trade = result.trades[0]
    assert trade["exit_reason"] == "target1"
    assert trade["r_multiple"] == pytest.approx(2.0, abs=1e-3)


def test_when_stop_and_target_share_a_bar_the_stop_is_assumed_first():
    frame = tape(
        [100_000, 100_100, 100_200, 100_250, 100_300, 100_300],
        highs=[100_050, 100_150, 100_250, 100_300, 100_600, 100_400],
        lows=[99_950, 100_050, 100_150, 100_200, 100_000, 100_200],
    )
    feats = features_from(frame, signal_at=2)
    result = backtest_strategy(spec_from(), feats, frame, config=FREE)
    assert result.trades[0]["exit_reason"] == "stop"


def test_position_size_is_capped_by_the_leverage_limit():
    frame = tape([100_000] * 3 + [100_010] * 12)
    feats = features_from(frame, atr=10.0, signal_at=2)  # 0.01% stop -> huge size
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 2.0, "portion": 1.0}],
            "time_stop_bars": 4,
            "max_leverage": 10,
            "risk_pct": 2.0,
        }
    )
    result = backtest_strategy(spec, feats, frame, config=FREE)
    trade = result.trades[0]
    assert trade["size_capped"] is True
    assert trade["notional"] <= FREE.initial_equity * 10 * FREE.margin_allocation + 1e-6
    assert trade["leverage"] <= 10


def test_longs_pay_funding_and_shorts_receive_it():
    closes = [100_000 + 5 * i for i in range(140)]  # crosses 08:00 UTC
    frame = tape(closes, start="2026-03-02 06:00")
    feats = features_from(frame, atr=500.0, signal_at=2)
    config = ExecConfig(
        taker_fee=0.0, slippage=0.0, funding_rate=0.001, warmup_bars=1, max_daily_loss_pct=0.0
    )
    risk = {
        "stop_type": "atr",
        "stop_atr_mult": 5.0,
        "targets": [{"r": 50.0, "portion": 1.0}],
        "time_stop_bars": 60,
        "max_leverage": 20,
        "risk_pct": 1.0,
    }
    long_trade = backtest_strategy(spec_from(risk=risk), feats, frame, config=config).trades[0]
    short_trade = backtest_strategy(
        spec_from(side="short", risk=risk), feats, frame, config=config
    ).trades[0]
    assert long_trade["funding"] > 0  # a long pays when funding is positive
    assert short_trade["funding"] < 0  # a short is credited


def test_liquidation_fires_before_a_far_away_stop():
    # 20x leverage -> liquidation about 5% below entry; the stop sits 10% away
    closes = [100_000, 100_000, 100_000, 100_000, 90_000, 90_000]
    frame = tape(
        closes,
        highs=[100_100] * 4 + [100_000, 90_100],
        lows=[99_900] * 4 + [89_000, 89_900],
    )
    feats = features_from(frame, atr=10_000.0, signal_at=2)
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 2.0, "portion": 1.0}],
            "time_stop_bars": 0,
            "max_leverage": 20,
            "risk_pct": 90.0,
        }
    )
    result = backtest_strategy(spec, feats, frame, config=FREE)
    trade = result.trades[0]
    assert trade["exit_reason"] == "liquidation"
    assert trade["liq_price"] < trade["entry_price"]
    assert trade["liq_price"] > trade["stop_price"]


def test_partial_targets_split_the_position_and_move_the_stop_to_breakeven():
    frame = tape(
        [100_000, 100_100, 100_200, 100_250, 100_400, 100_260, 100_240],
        highs=[100_050, 100_150, 100_250, 100_300, 100_420, 100_400, 100_260],
        lows=[99_950, 100_050, 100_150, 100_200, 100_240, 100_150, 100_100],
    )
    feats = features_from(frame, signal_at=2)
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 1.0, "portion": 0.5}, {"r": 3.0, "portion": 0.5}],
            "breakeven_at_r": 1.0,
            "time_stop_bars": 0,
            "max_leverage": 50,
            "risk_pct": 1.0,
        }
    )
    trade = backtest_strategy(spec, feats, frame, config=FREE).trades[0]
    assert trade["exit_reason"] == "breakeven_stop"
    # +1R on half, flat on the other half
    assert trade["r_multiple"] == pytest.approx(0.5, abs=0.02)


def test_time_stop_closes_the_trade_and_the_next_signal_can_still_fire():
    frame = tape([100_000 + i for i in range(12)])
    feats = features_from(frame, atr=1000.0, signal_at=2)
    feats.iloc[7, feats.columns.get_loc("go")] = 1.0
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 50.0, "portion": 1.0}],
            "time_stop_bars": 2,
            "max_leverage": 5,
            "risk_pct": 1.0,
        }
    )
    result = backtest_strategy(spec, feats, frame, config=FREE)
    assert [t["exit_reason"] for t in result.trades] == ["time_stop", "time_stop"]
    assert result.trades[0]["exit_time"] <= result.trades[1]["entry_time"]


def test_only_one_position_at_a_time():
    frame = tape([100_000 + i for i in range(40)])
    feats = features_from(frame, atr=500.0, signal_at=2)
    feats["go"] = 1.0  # signal on every single bar
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 50.0, "portion": 1.0}],
            "time_stop_bars": 5,
            "max_leverage": 5,
            "risk_pct": 1.0,
        }
    )
    trades = backtest_strategy(spec, feats, frame, config=FREE).trades
    for previous, nxt in zip(trades, trades[1:]):
        assert previous["exit_time"] <= nxt["entry_time"]


def test_daily_loss_circuit_breaker_stops_the_bleeding():
    # a tape that only falls: every trade is stopped out for -1R = -2% of equity
    frame = tape([100_000 - 400 * i for i in range(40)])
    feats = features_from(frame, atr=200.0, signal_at=2)
    feats["go"] = 1.0
    config = ExecConfig(
        taker_fee=0.0, slippage=0.0, funding_rate=0.0, warmup_bars=1, max_daily_loss_pct=3.0
    )
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 2.0, "portion": 1.0}],
            "time_stop_bars": 3,
            "max_leverage": 20,
            "risk_pct": 2.0,
        }
    )
    result = backtest_strategy(spec, feats, frame, config=config)
    assert result.blocked_by_daily_loss > 0
    # -2% per stop-out, breaker at -3%: the second loss must be the last trade
    assert len(result.trades) == 2


def test_short_side_mirrors_the_long_side():
    frame = tape(
        [100_000, 99_900, 99_800, 99_750, 99_550, 99_500],
        highs=[100_050, 99_950, 99_850, 99_800, 99_760, 99_600],
        lows=[99_950, 99_850, 99_750, 99_700, 99_540, 99_480],
    )
    feats = features_from(frame, signal_at=2)
    trade = backtest_strategy(spec_from(side="short"), feats, frame, config=FREE).trades[0]
    assert trade["exit_reason"] == "target1"
    assert trade["r_multiple"] == pytest.approx(2.0, abs=1e-3)
    assert trade["stop_price"] > trade["entry_price"]


def test_mfe_and_mae_are_measured_in_the_trade_direction_for_shorts():
    # short from 99_800 (ATR 100 -> 1R = 100): the high 99_880 is 0.8R against the
    # trade, the low 99_540 is 2.6R in its favour.  Reading those two the wrong way
    # round makes every short look like it never went into profit.
    frame = tape(
        [100_000, 99_900, 99_800, 99_850, 99_550, 99_500],
        highs=[100_050, 99_950, 99_850, 99_880, 99_860, 99_600],
        lows=[99_950, 99_850, 99_750, 99_800, 99_540, 99_480],
    )
    feats = features_from(frame, signal_at=2)
    trade = backtest_strategy(spec_from(side="short"), feats, frame, config=FREE).trades[0]
    assert trade["entry_price"] == pytest.approx(99_800)
    assert trade["mfe_r"] == pytest.approx(2.6, abs=1e-3)
    assert trade["mae_r"] == pytest.approx(-0.8, abs=1e-3)
    assert trade["mfe_r"] >= trade["r_multiple"] > 0 > trade["mae_r"]


def test_the_signal_ledger_accounts_for_every_eligible_signal():
    frame = tape([100_000 + 20 * i for i in range(20)])
    feats = features_from(frame, atr=200.0, signal_at=2)
    feats["go"] = 1.0  # a signal on every single bar
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 2.0, "portion": 1.0}],
            "time_stop_bars": 3,
            "max_leverage": 10,
            "risk_pct": 1.0,
        }
    )
    result = backtest_strategy(spec, feats, frame, config=FREE)
    assert result.signals == len(feats)
    # nothing may silently disappear: eligible == executed + rejected
    assert result.signals == len(result.trades) + sum(result.rejected.values())
    assert result.rejected["warmup"] == 1  # bar 0 is inside the warm-up
    assert result.rejected["position_open"] > 0  # signals that fired mid-trade


def test_a_signal_on_the_last_bar_has_no_next_open_to_fill_at():
    frame = tape([100_000, 100_100, 100_200, 100_300])
    feats = features_from(frame, signal_at=3)
    result = backtest_strategy(spec_from(), feats, frame, config=FREE)
    assert result.trades == []
    assert result.signals == 1
    assert result.rejected["no_execution_bar"] == 1


def test_costs_are_always_charged_on_a_realistic_config():
    frame = tape([100_000 + 20 * i for i in range(30)])
    feats = features_from(frame, atr=200.0, signal_at=2)
    spec = spec_from(
        risk={
            "stop_type": "atr",
            "stop_atr_mult": 1.0,
            "targets": [{"r": 2.0, "portion": 1.0}],
            "time_stop_bars": 6,
            "max_leverage": 10,
            "risk_pct": 2.0,
        }
    )
    trade = backtest_strategy(spec, feats, frame, config=ExecConfig(warmup_bars=1)).trades[0]
    assert trade["fees"] > 0
    assert trade["net_pnl"] < trade["gross_pnl"]
