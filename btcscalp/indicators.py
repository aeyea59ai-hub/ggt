"""Causal technical indicators.

Every function here is *causal*: the value at bar ``t`` only uses information that
was available at the close of bar ``t``.  Indicators that need future bars to be
confirmed (swing pivots / fractals) are explicitly delayed by their confirmation
window, which is the single most common source of look-ahead bias in retail
backtests.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = [
    "sma",
    "ema",
    "rsi",
    "true_range",
    "atr",
    "macd",
    "bollinger",
    "keltner",
    "adx",
    "stoch_rsi",
    "obv",
    "supertrend",
    "session_vwap",
    "rolling_rank",
    "zscore",
    "swing_pivots",
    "fib_levels",
    "classic_pivots",
]


def sma(series: pd.Series, length: int) -> pd.Series:
    return series.rolling(length, min_periods=length).mean()


def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False, min_periods=length).mean()


def rsi(close: pd.Series, length: int = 14) -> pd.Series:
    """Wilder's RSI."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / length, adjust=False, min_periods=length).mean()
    avg_loss = loss.ewm(alpha=1.0 / length, adjust=False, min_periods=length).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100.0 - (100.0 / (1.0 + rs))
    # avg_loss == 0 -> pure uptrend -> RSI 100 (and the mirror case -> 0)
    out = out.where(~((avg_loss == 0) & (avg_gain > 0)), 100.0)
    out = out.where(~((avg_gain == 0) & (avg_loss > 0)), 0.0)
    return out


def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift(1)
    ranges = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
    """Wilder's ATR."""
    tr = true_range(df)
    return tr.ewm(alpha=1.0 / length, adjust=False, min_periods=length).mean()


def macd(
    close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[pd.Series, pd.Series, pd.Series]:
    macd_line = ema(close, fast) - ema(close, slow)
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return macd_line, signal_line, macd_line - signal_line


def bollinger(
    close: pd.Series, length: int = 20, mult: float = 2.0
) -> tuple[pd.Series, pd.Series, pd.Series]:
    mid = sma(close, length)
    dev = close.rolling(length, min_periods=length).std(ddof=0)
    return mid + mult * dev, mid, mid - mult * dev


def keltner(
    df: pd.DataFrame, length: int = 20, mult: float = 1.5, atr_length: int = 20
) -> tuple[pd.Series, pd.Series, pd.Series]:
    mid = ema(df["close"], length)
    rng = atr(df, atr_length)
    return mid + mult * rng, mid, mid - mult * rng


def adx(df: pd.DataFrame, length: int = 14) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Wilder's ADX / +DI / -DI."""
    up_move = df["high"].diff()
    down_move = -df["low"].diff()
    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=df.index
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=df.index
    )
    tr = true_range(df)
    alpha = 1.0 / length
    atr_w = tr.ewm(alpha=alpha, adjust=False, min_periods=length).mean()
    plus_di = 100.0 * plus_dm.ewm(alpha=alpha, adjust=False, min_periods=length).mean() / atr_w
    minus_di = 100.0 * minus_dm.ewm(alpha=alpha, adjust=False, min_periods=length).mean() / atr_w
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)
    adx_line = dx.ewm(alpha=alpha, adjust=False, min_periods=length).mean()
    return adx_line, plus_di, minus_di


def stoch_rsi(
    close: pd.Series, rsi_length: int = 14, stoch_length: int = 14, k: int = 3, d: int = 3
) -> tuple[pd.Series, pd.Series]:
    r = rsi(close, rsi_length)
    lowest = r.rolling(stoch_length, min_periods=stoch_length).min()
    highest = r.rolling(stoch_length, min_periods=stoch_length).max()
    raw = 100.0 * (r - lowest) / (highest - lowest).replace(0.0, np.nan)
    k_line = raw.rolling(k, min_periods=k).mean()
    d_line = k_line.rolling(d, min_periods=d).mean()
    return k_line, d_line


def obv(df: pd.DataFrame) -> pd.Series:
    direction = np.sign(df["close"].diff().fillna(0.0))
    return (direction * df["volume"]).cumsum()


def supertrend(
    df: pd.DataFrame, length: int = 10, mult: float = 3.0
) -> tuple[pd.Series, pd.Series]:
    """Return (supertrend line, direction) where direction is +1 (long) / -1 (short)."""
    hl2 = (df["high"] + df["low"]) / 2.0
    rng = atr(df, length)
    upper = hl2 + mult * rng
    lower = hl2 - mult * rng

    close = df["close"].to_numpy(dtype=float)
    upper_a = upper.to_numpy(dtype=float)
    lower_a = lower.to_numpy(dtype=float)
    n = len(df)
    final_upper = np.full(n, np.nan)
    final_lower = np.full(n, np.nan)
    direction = np.full(n, np.nan)
    line = np.full(n, np.nan)

    prev_dir = 1.0
    for i in range(n):
        if np.isnan(upper_a[i]):
            continue
        if i == 0 or np.isnan(final_upper[i - 1]):
            final_upper[i] = upper_a[i]
            final_lower[i] = lower_a[i]
            direction[i] = prev_dir
            line[i] = final_lower[i] if prev_dir > 0 else final_upper[i]
            continue
        final_upper[i] = (
            min(upper_a[i], final_upper[i - 1])
            if close[i - 1] <= final_upper[i - 1]
            else upper_a[i]
        )
        final_lower[i] = (
            max(lower_a[i], final_lower[i - 1])
            if close[i - 1] >= final_lower[i - 1]
            else lower_a[i]
        )
        if close[i] > final_upper[i - 1]:
            prev_dir = 1.0
        elif close[i] < final_lower[i - 1]:
            prev_dir = -1.0
        direction[i] = prev_dir
        line[i] = final_lower[i] if prev_dir > 0 else final_upper[i]

    return pd.Series(line, index=df.index), pd.Series(direction, index=df.index)


def session_vwap(df: pd.DataFrame, anchor: str = "D") -> pd.Series:
    """VWAP anchored to the start of each UTC day (crypto has no exchange open)."""
    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    grouper = df.index.floor("D") if anchor == "D" else df.index.floor(anchor)
    pv = (typical * df["volume"]).groupby(grouper).cumsum()
    vol = df["volume"].groupby(grouper).cumsum()
    return pv / vol.replace(0.0, np.nan)


def rolling_rank(series: pd.Series, length: int) -> pd.Series:
    """Percentile rank (0..1) of the current value within the trailing window."""
    return series.rolling(length, min_periods=length).rank(pct=True)


def zscore(series: pd.Series, length: int) -> pd.Series:
    mean = series.rolling(length, min_periods=length).mean()
    std = series.rolling(length, min_periods=length).std(ddof=0)
    return (series - mean) / std.replace(0.0, np.nan)


def swing_pivots(df: pd.DataFrame, left: int = 3, right: int = 3) -> pd.DataFrame:
    """Fractal swing highs/lows, delayed by ``right`` bars so they stay causal.

    A pivot centred on bar ``c`` is only *known* at bar ``c + right``.  The returned
    frame exposes, for every bar ``t``, the most recent pivot that was already
    confirmed at ``t`` (price and integer bar index).
    """
    high = df["high"].to_numpy(dtype=float)
    low = df["low"].to_numpy(dtype=float)
    n = len(df)

    last_ph = np.full(n, np.nan)
    last_pl = np.full(n, np.nan)
    last_ph_i = np.full(n, np.nan)
    last_pl_i = np.full(n, np.nan)

    cur_ph = np.nan
    cur_pl = np.nan
    cur_ph_i = np.nan
    cur_pl_i = np.nan

    for t in range(n):
        c = t - right
        if c - left >= 0:
            window_hi = high[c - left : c + right + 1]
            window_lo = low[c - left : c + right + 1]
            if int(window_hi.argmax()) == left:
                cur_ph = high[c]
                cur_ph_i = c
            if int(window_lo.argmin()) == left:
                cur_pl = low[c]
                cur_pl_i = c
        last_ph[t] = cur_ph
        last_pl[t] = cur_pl
        last_ph_i[t] = cur_ph_i
        last_pl_i[t] = cur_pl_i

    return pd.DataFrame(
        {
            "pivot_high": last_ph,
            "pivot_low": last_pl,
            "pivot_high_idx": last_ph_i,
            "pivot_low_idx": last_pl_i,
        },
        index=df.index,
    )


def fib_levels(pivots: pd.DataFrame) -> pd.DataFrame:
    """Fibonacci retracement / extension levels of the last confirmed impulse leg.

    The leg is defined by the two most recent *alternating* confirmed pivots.
    ``fib_dir`` = +1 when the last leg ran low -> high (an up leg, so retracements
    act as support), -1 when it ran high -> low (retracements act as resistance).
    """
    ph = pivots["pivot_high"].to_numpy(dtype=float)
    pl = pivots["pivot_low"].to_numpy(dtype=float)
    ph_i = pivots["pivot_high_idx"].to_numpy(dtype=float)
    pl_i = pivots["pivot_low_idx"].to_numpy(dtype=float)
    n = len(pivots)

    names = (
        "fib_dir",
        "fib_leg_high",
        "fib_leg_low",
        "fib_382",
        "fib_500",
        "fib_618",
        "fib_786",
        "fib_ext_1272",
        "fib_ext_1618",
    )
    cols = {name: np.full(n, np.nan) for name in names}

    for t in range(n):
        hi, lo = ph[t], pl[t]
        if np.isnan(hi) or np.isnan(lo) or hi <= lo:
            continue
        rng = hi - lo
        up_leg = ph_i[t] > pl_i[t]
        cols["fib_dir"][t] = 1.0 if up_leg else -1.0
        cols["fib_leg_high"][t] = hi
        cols["fib_leg_low"][t] = lo
        if up_leg:
            cols["fib_382"][t] = hi - 0.382 * rng
            cols["fib_500"][t] = hi - 0.500 * rng
            cols["fib_618"][t] = hi - 0.618 * rng
            cols["fib_786"][t] = hi - 0.786 * rng
            cols["fib_ext_1272"][t] = hi + 0.272 * rng
            cols["fib_ext_1618"][t] = hi + 0.618 * rng
        else:
            cols["fib_382"][t] = lo + 0.382 * rng
            cols["fib_500"][t] = lo + 0.500 * rng
            cols["fib_618"][t] = lo + 0.618 * rng
            cols["fib_786"][t] = lo + 0.786 * rng
            cols["fib_ext_1272"][t] = lo - 0.272 * rng
            cols["fib_ext_1618"][t] = lo - 0.618 * rng

    return pd.DataFrame(cols, index=pivots.index)


def classic_pivots(df: pd.DataFrame) -> pd.DataFrame:
    """Classic floor-trader pivots from the *previous completed UTC day*."""
    daily = df.resample("1D").agg(
        {"high": "max", "low": "min", "close": "last", "open": "first"}
    )
    prev = daily.shift(1)
    pivot = (prev["high"] + prev["low"] + prev["close"]) / 3.0
    frame = pd.DataFrame(
        {
            "prev_day_high": prev["high"],
            "prev_day_low": prev["low"],
            "prev_day_close": prev["close"],
            "pivot_p": pivot,
            "pivot_r1": 2 * pivot - prev["low"],
            "pivot_s1": 2 * pivot - prev["high"],
            "pivot_r2": pivot + (prev["high"] - prev["low"]),
            "pivot_s2": pivot - (prev["high"] - prev["low"]),
            "day_open": daily["open"],
        }
    )
    return frame.reindex(df.index.floor("D")).set_axis(df.index)
