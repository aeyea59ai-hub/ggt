"""Feature engineering: OHLCV -> the named columns the strategy YAML files reference.

Every column produced here is causal (see :mod:`btcscalp.indicators`).  The full
list of names is what a strategy file is allowed to reference; ``python -m btcscalp
features`` prints it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import indicators as ind

# Trading sessions in UTC (crypto trades 24/7 but liquidity is NOT uniform).
SESSIONS = {
    "asia": (0, 8),
    "london": (7, 16),
    "ny": (13, 22),
}


def _candles(df: pd.DataFrame) -> pd.DataFrame:
    rng = (df["high"] - df["low"]).replace(0.0, np.nan)
    body = (df["close"] - df["open"]).abs()
    upper = df["high"] - df[["open", "close"]].max(axis=1)
    lower = df[["open", "close"]].min(axis=1) - df["low"]
    prev_o, prev_c = df["open"].shift(1), df["close"].shift(1)

    out = pd.DataFrame(index=df.index)
    out["body"] = body
    out["body_ratio"] = body / rng
    out["upper_wick_ratio"] = upper / rng
    out["lower_wick_ratio"] = lower / rng
    out["is_bull_bar"] = (df["close"] > df["open"]).astype(float)
    out["is_bear_bar"] = (df["close"] < df["open"]).astype(float)
    out["bull_engulf"] = (
        (df["close"] > df["open"]) & (prev_c < prev_o) & (df["close"] >= prev_o) & (df["open"] <= prev_c)
    ).astype(float)
    out["bear_engulf"] = (
        (df["close"] < df["open"]) & (prev_c > prev_o) & (df["close"] <= prev_o) & (df["open"] >= prev_c)
    ).astype(float)
    # hammer / shooting star: long rejection wick, small body
    out["hammer"] = ((out["lower_wick_ratio"] >= 0.5) & (out["body_ratio"] <= 0.4)).astype(float)
    out["shooting_star"] = (
        (out["upper_wick_ratio"] >= 0.5) & (out["body_ratio"] <= 0.4)
    ).astype(float)
    return out


def _divergences(
    df: pd.DataFrame, rsi: pd.Series, left: int, right: int, hold: int
) -> pd.DataFrame:
    """Classic RSI divergence, confirmed only after the fractal delay ``right``."""
    high = df["high"].to_numpy(dtype=float)
    low = df["low"].to_numpy(dtype=float)
    rsi_a = rsi.to_numpy(dtype=float)
    n = len(df)
    bull = np.zeros(n)
    bear = np.zeros(n)

    lows: list[tuple[int, float, float]] = []
    highs: list[tuple[int, float, float]] = []

    for t in range(n):
        c = t - right
        if c - left < 0:
            continue
        win_hi = high[c - left : c + right + 1]
        win_lo = low[c - left : c + right + 1]
        if int(win_lo.argmin()) == left:
            if lows and low[c] < lows[-1][1] and rsi_a[c] > lows[-1][2]:
                bull[t : t + hold] = 1.0
            lows.append((c, low[c], rsi_a[c]))
        if int(win_hi.argmax()) == left:
            if highs and high[c] > highs[-1][1] and rsi_a[c] < highs[-1][2]:
                bear[t : t + hold] = 1.0
            highs.append((c, high[c], rsi_a[c]))

    return pd.DataFrame({"rsi_div_bull": bull[:n], "rsi_div_bear": bear[:n]}, index=df.index)


def _opening_range(df: pd.DataFrame, start_hour: int, minutes: int, prefix: str) -> pd.DataFrame:
    """High/low of the first ``minutes`` after ``start_hour`` UTC, known only afterwards."""
    day = df.index.floor("D")
    start = day + pd.Timedelta(hours=start_hour)
    end = start + pd.Timedelta(minutes=minutes)
    in_range = (df.index >= start) & (df.index < end)

    hi = df["high"].where(in_range)
    lo = df["low"].where(in_range)
    or_high = hi.groupby(day).cummax()
    or_low = lo.groupby(day).cummin()
    # the range is only tradable once the window has closed
    valid = df.index >= end
    return pd.DataFrame(
        {
            f"{prefix}_high": or_high.ffill().where(valid),
            f"{prefix}_low": or_low.ffill().where(valid),
        },
        index=df.index,
    )


def build_features(df: pd.DataFrame, htf: str = "1h") -> pd.DataFrame:
    """Return ``df`` plus every named feature a strategy file may reference."""
    if not isinstance(df.index, pd.DatetimeIndex):
        raise TypeError("build_features expects a DatetimeIndex (UTC)")
    out = df.copy()

    close = out["close"]

    # --- candle anatomy --------------------------------------------------
    out = out.join(_candles(df))

    # --- trend -----------------------------------------------------------
    out["ema9"] = ind.ema(close, 9)
    out["ema21"] = ind.ema(close, 21)
    out["ema50"] = ind.ema(close, 50)
    out["ema200"] = ind.ema(close, 200)
    htf_close = out["close"].resample(htf).last()
    htf_ema200 = ind.ema(htf_close, 200)
    htf_ema50 = ind.ema(htf_close, 50)
    # shift(1): only the *previous closed* HTF candle is known intrabar
    out["ema200_htf"] = htf_ema200.shift(1).reindex(out.index, method="ffill")
    out["ema50_htf"] = htf_ema50.shift(1).reindex(out.index, method="ffill")

    st_line, st_dir = ind.supertrend(out, length=10, mult=3.0)
    out["supertrend"] = st_line
    out["st_dir"] = st_dir

    adx_line, di_plus, di_minus = ind.adx(out, 14)
    out["adx14"] = adx_line
    out["di_plus"] = di_plus
    out["di_minus"] = di_minus

    macd_line, macd_sig, macd_hist = ind.macd(close)
    out["macd"] = macd_line
    out["macd_signal"] = macd_sig
    out["macd_hist"] = macd_hist

    # --- momentum --------------------------------------------------------
    out["rsi14"] = ind.rsi(close, 14)
    k, d = ind.stoch_rsi(close)
    out["stochrsi_k"] = k
    out["stochrsi_d"] = d
    out["roc5"] = close.pct_change(5) * 100.0

    # --- volatility ------------------------------------------------------
    out["atr14"] = ind.atr(out, 14)
    out["atr_pct"] = out["atr14"] / close * 100.0
    bb_u, bb_m, bb_l = ind.bollinger(close, 20, 2.0)
    out["bb_upper"], out["bb_mid"], out["bb_lower"] = bb_u, bb_m, bb_l
    out["bb_width"] = (bb_u - bb_l) / bb_m * 100.0
    out["bb_width_rank"] = ind.rolling_rank(out["bb_width"], 96)
    kc_u, _, kc_l = ind.keltner(out, 20, 1.5, 20)
    out["kc_upper"], out["kc_lower"] = kc_u, kc_l
    # TTM-style squeeze: Bollinger bands inside Keltner channels
    out["squeeze_on"] = ((bb_u < kc_u) & (bb_l > kc_l)).astype(float)
    out["squeeze_off"] = ((bb_u > kc_u) & (bb_l < kc_l)).astype(float)

    # --- volume ----------------------------------------------------------
    out["vol_sma20"] = ind.sma(out["volume"], 20)
    out["vol_ratio"] = out["volume"] / out["vol_sma20"]
    out["vol_z"] = ind.zscore(out["volume"], 96)
    out["obv"] = ind.obv(out)
    out["obv_ema"] = ind.ema(out["obv"], 21)

    # --- VWAP ------------------------------------------------------------
    out["vwap"] = ind.session_vwap(out, "D")
    out["vwap_dist_atr"] = (close - out["vwap"]) / out["atr14"]

    # --- levels ----------------------------------------------------------
    out = out.join(ind.classic_pivots(df))
    out = out.join(_opening_range(df, 0, 60, "or0"))  # UTC day open range (1h)
    out = out.join(_opening_range(df, 7, 60, "orl"))  # London open range (1h)
    out = out.join(_opening_range(df, 13, 60, "orn"))  # NY / CME open range (1h)

    # --- structure -------------------------------------------------------
    pivots = ind.swing_pivots(out, left=3, right=3)
    out = out.join(pivots[["pivot_high", "pivot_low"]])
    out["dist_pivot_high_atr"] = (out["pivot_high"] - close) / out["atr14"]
    out["dist_pivot_low_atr"] = (close - out["pivot_low"]) / out["atr14"]
    out["broke_pivot_high"] = (close > out["pivot_high"]).astype(float)
    out["broke_pivot_low"] = (close < out["pivot_low"]).astype(float)

    # --- Fibonacci -------------------------------------------------------
    out = out.join(ind.fib_levels(pivots))
    out["fib618_dist_atr"] = (close - out["fib_618"]) / out["atr14"]
    gp_hi = out[["fib_618", "fib_786"]].max(axis=1)
    gp_lo = out[["fib_618", "fib_786"]].min(axis=1)
    out["in_golden_pocket"] = ((close >= gp_lo) & (close <= gp_hi)).astype(float)
    out["touched_golden_pocket"] = ((out["low"] <= gp_hi) & (out["high"] >= gp_lo)).astype(float)

    # --- liquidity sweeps (stop hunts) ----------------------------------
    out["sweep_pdl"] = (
        (out["low"] < out["prev_day_low"]) & (close > out["prev_day_low"])
    ).astype(float)
    out["sweep_pdh"] = (
        (out["high"] > out["prev_day_high"]) & (close < out["prev_day_high"])
    ).astype(float)
    out["sweep_pivot_low"] = (
        (out["low"] < out["pivot_low"]) & (close > out["pivot_low"])
    ).astype(float)
    out["sweep_pivot_high"] = (
        (out["high"] > out["pivot_high"]) & (close < out["pivot_high"])
    ).astype(float)

    # --- divergence ------------------------------------------------------
    out = out.join(_divergences(out, out["rsi14"], left=3, right=3, hold=3))

    # --- time ------------------------------------------------------------
    out["hour"] = out.index.hour.astype(float)
    out["dow"] = out.index.dayofweek.astype(float)
    out["is_weekend"] = (out["dow"] >= 5).astype(float)
    for name, (h0, h1) in SESSIONS.items():
        out[f"is_{name}"] = ((out["hour"] >= h0) & (out["hour"] < h1)).astype(float)

    # --- optional crypto-native columns ---------------------------------
    # present only when the CSV supplies them; strategies mark such rules optional
    if "funding_rate" in out.columns:
        out["funding_rate_bp"] = out["funding_rate"] * 10000.0
    if "open_interest" in out.columns:
        out["oi_change_pct"] = out["open_interest"].pct_change(12) * 100.0

    return out


def feature_names(df: pd.DataFrame | None = None) -> list[str]:
    """Names available to strategy files (uses a tiny synthetic frame when needed)."""
    if df is None:
        from .data import synthetic_ohlcv

        df = synthetic_ohlcv("2026-01-01", "2026-01-10", "5min", seed=1)
    return sorted(build_features(df).columns)
