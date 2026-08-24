"""Indicator maths and - more importantly - indicator causality."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from btcscalp import indicators as ind


def test_sma_and_ema_match_reference():
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    assert ind.sma(series, 3).tolist()[2:] == [2.0, 3.0, 4.0]
    ema = ind.ema(series, 3)
    # pandas ewm(adjust=False): 1, 1.5, 2.25, 3.125, 4.0625
    assert ema.iloc[-1] == pytest.approx(4.0625)


def test_rsi_is_100_for_a_pure_uptrend_and_0_for_a_downtrend():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert ind.rsi(up, 14).iloc[-1] == pytest.approx(100.0)
    down = pd.Series(np.arange(60, 1, -1, dtype=float))
    assert ind.rsi(down, 14).iloc[-1] == pytest.approx(0.0)


def test_atr_of_constant_range_equals_that_range():
    n = 50
    frame = pd.DataFrame(
        {
            "open": [100.0] * n,
            "high": [101.0] * n,
            "low": [99.0] * n,
            "close": [100.0] * n,
            "volume": [1.0] * n,
        },
        index=pd.date_range("2026-01-01", periods=n, freq="5min", tz=None),
    )
    assert ind.atr(frame, 14).iloc[-1] == pytest.approx(2.0)


def test_bollinger_midline_is_the_sma():
    series = pd.Series(np.random.default_rng(0).normal(100, 2, 100))
    upper, mid, lower = ind.bollinger(series, 20, 2.0)
    pd.testing.assert_series_equal(mid, ind.sma(series, 20), check_names=False)
    assert (upper.dropna() > lower.dropna()).all()


def test_swing_pivots_never_reference_a_future_bar(sample):
    """The published pivot must sit at least ``right`` bars in the past."""
    piv = ind.swing_pivots(sample, left=3, right=3)
    known = piv.dropna(subset=["pivot_high", "pivot_high_idx"])
    positions = np.arange(len(sample))[piv["pivot_high"].notna().to_numpy()]
    idx = known["pivot_high_idx"].to_numpy()
    assert (idx <= positions - 3).all()
    # and the published price really is that bar's high
    highs = sample["high"].to_numpy()
    assert np.allclose(known["pivot_high"].to_numpy(), highs[idx.astype(int)])


def test_swing_pivot_series_is_causal_under_truncation(sample):
    """Re-computing on a shorter slice must not change past values."""
    full = ind.swing_pivots(sample, left=3, right=3)
    cut = len(sample) // 2
    part = ind.swing_pivots(sample.iloc[:cut], left=3, right=3)
    pd.testing.assert_frame_equal(full.iloc[:cut], part)


def test_session_vwap_resets_every_utc_day(sample):
    vwap = ind.session_vwap(sample)
    first_bar = sample.index[sample.index.hour.astype(int) == 0]
    first_bar = [t for t in first_bar if t.minute == 0][1]
    row = sample.loc[first_bar]
    typical = (row["high"] + row["low"] + row["close"]) / 3.0
    assert vwap.loc[first_bar] == pytest.approx(typical)


def test_classic_pivots_use_the_previous_day_only(sample):
    piv = ind.classic_pivots(sample)
    day = pd.Timestamp("2026-01-05")
    prev = sample.loc["2026-01-04"]
    expected = (prev["high"].max() + prev["low"].min() + prev["close"].iloc[-1]) / 3.0
    assert piv.loc[day + pd.Timedelta(hours=12), "pivot_p"] == pytest.approx(expected)


def test_fib_levels_bracket_the_leg(sample):
    fib = ind.fib_levels(ind.swing_pivots(sample, left=3, right=3))
    valid = fib.dropna(subset=["fib_leg_high", "fib_leg_low", "fib_618"])
    assert not valid.empty
    inside = (valid["fib_618"] >= valid["fib_leg_low"]) & (
        valid["fib_618"] <= valid["fib_leg_high"]
    )
    assert inside.all()


def test_supertrend_direction_is_only_plus_or_minus_one(sample):
    _, direction = ind.supertrend(sample, 10, 3.0)
    assert set(direction.dropna().unique()) <= {-1.0, 1.0}
