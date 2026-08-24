"""Data layer: real OHLCV (exchange REST / CSV) plus a clearly-labelled simulator.

Priority order used by the CLI:

1. ``--csv FILE``        - real data you downloaded yourself (best).
2. ``--source binance``  - pull klines straight from the public REST endpoint.
3. ``--source synthetic``- deterministic *simulated* market, used only when the
   machine has no market-data access.  Results produced from it are labelled as
   simulated everywhere in the report; they must never be read as real history.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]
OPTIONAL_COLUMNS = ["funding_rate", "open_interest"]

# Only these hosts may be contacted, and only these paths.  Keeping the base URL a
# constant (instead of taking it from the caller) avoids any request-forgery risk.
_BINANCE_ENDPOINTS = {
    "spot": "https://api.binance.com/api/v3/klines",
    "futures": "https://fapi.binance.com/fapi/v1/klines",
}
_SYMBOL_RE = re.compile(r"^[A-Z0-9]{5,20}$")
_INTERVAL_RE = re.compile(r"^[1-9][0-9]{0,2}[mhdw]$")


# --------------------------------------------------------------------------- #
# CSV
# --------------------------------------------------------------------------- #
def load_csv(path: str | Path) -> pd.DataFrame:
    """Load an OHLCV CSV. Required columns: timestamp/open/high/low/close/volume."""
    df = pd.read_csv(path)
    cols = {c.lower().strip(): c for c in df.columns}
    ts_col = next((cols[c] for c in ("timestamp", "time", "date", "open_time") if c in cols), None)
    if ts_col is None:
        raise ValueError(f"{path}: no timestamp column (timestamp/time/date/open_time)")

    ts = df[ts_col]
    if pd.api.types.is_numeric_dtype(ts):
        unit = "ms" if float(ts.iloc[0]) > 1e11 else "s"
        index = pd.to_datetime(ts, unit=unit, utc=True)
    else:
        index = pd.to_datetime(ts, utc=True, format="mixed")

    out = pd.DataFrame(index=pd.DatetimeIndex(index).tz_convert("UTC").tz_localize(None))
    for name in OHLCV_COLUMNS:
        if name not in cols:
            raise ValueError(f"{path}: missing required column '{name}'")
        out[name] = pd.to_numeric(df[cols[name]], errors="coerce").to_numpy()
    for name in OPTIONAL_COLUMNS:
        if name in cols:
            out[name] = pd.to_numeric(df[cols[name]], errors="coerce").to_numpy()

    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out.dropna(subset=OHLCV_COLUMNS)


def save_csv(df: pd.DataFrame, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = df.copy()
    frame.index.name = "timestamp"
    frame.to_csv(path, date_format="%Y-%m-%dT%H:%M:%SZ")
    return path


# --------------------------------------------------------------------------- #
# Exchange REST
# --------------------------------------------------------------------------- #
def fetch_binance(
    symbol: str = "BTCUSDT",
    interval: str = "5m",
    start: str = "2026-08-01",
    end: str = "2026-09-01",
    market: str = "futures",
    timeout: int = 20,
    pause: float = 0.25,
) -> pd.DataFrame:
    """Download klines from Binance's public REST API (no API key required).

    Works on any machine with internet access; sandboxes that block exchange
    domains will raise ``URLError`` and the caller should fall back to a CSV.
    """
    symbol = symbol.upper()
    if not _SYMBOL_RE.match(symbol):
        raise ValueError(f"unsupported symbol: {symbol!r}")
    if not _INTERVAL_RE.match(interval):
        raise ValueError(f"unsupported interval: {interval!r}")
    if market not in _BINANCE_ENDPOINTS:
        raise ValueError(f"market must be one of {sorted(_BINANCE_ENDPOINTS)}")

    base = _BINANCE_ENDPOINTS[market]
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)

    rows: list[list[float]] = []
    cursor = start_ms
    while cursor < end_ms:
        query = urllib.parse.urlencode(
            {
                "symbol": symbol,
                "interval": interval,
                "startTime": cursor,
                "endTime": end_ms,
                "limit": 1000,
            }
        )
        request = urllib.request.Request(  # noqa: S310 - fixed https host, validated params
            f"{base}?{query}", headers={"User-Agent": "btcscalp/0.1"}
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            batch = json.loads(response.read().decode("utf-8"))
        if not batch:
            break
        rows.extend(batch)
        last_open = int(batch[-1][0])
        if last_open <= cursor:
            break
        cursor = last_open + 1
        if len(batch) < 1000:
            break
        time.sleep(pause)

    if not rows:
        raise RuntimeError("Binance returned no klines for the requested window")

    frame = pd.DataFrame(rows).iloc[:, :6]
    frame.columns = ["open_time", *OHLCV_COLUMNS]
    index = pd.to_datetime(frame["open_time"], unit="ms", utc=True).dt.tz_localize(None)
    out = frame[OHLCV_COLUMNS].astype(float)
    out.index = pd.DatetimeIndex(index)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out.loc[(out.index >= pd.Timestamp(start)) & (out.index < pd.Timestamp(end))]


# --------------------------------------------------------------------------- #
# Simulator
# --------------------------------------------------------------------------- #
# Relative volatility by UTC hour: quiet late-Asia, busiest around the London/NY
# overlap and the 13:30 UTC US macro releases.
_HOUR_VOL = np.array(
    [
        0.85, 0.75, 0.70, 0.70, 0.72, 0.78, 0.85, 1.00,
        1.10, 1.05, 1.00, 1.00, 1.10, 1.45, 1.40, 1.30,
        1.25, 1.15, 1.05, 1.00, 0.95, 0.95, 0.90, 0.88,
    ]
)
_REGIMES = (
    ("bull", 0.55, 1.00),
    ("bear", -0.60, 1.15),
    ("range", 0.00, 0.80),
)


def synthetic_ohlcv(
    start: str = "2026-08-01",
    end: str = "2026-09-01",
    freq: str = "5min",
    seed: int = 20260801,
    start_price: float = 60000.0,
    annual_vol: float = 0.55,
    substeps: int = 6,
) -> pd.DataFrame:
    """Deterministic SIMULATED BTC tape (regime switching + intraday seasonality).

    Not a forecast and not real history - it exists so the engine can be exercised
    end-to-end on machines without market-data access.  ``seed`` makes it exactly
    reproducible.
    """
    index = pd.date_range(start=start, end=end, freq=freq, inclusive="left")
    if len(index) == 0:
        raise ValueError("empty date range")
    rng = np.random.default_rng(seed)

    bar_delta = pd.Timedelta(pd.tseries.frequencies.to_offset(freq))
    bars_per_year = pd.Timedelta("365D") / bar_delta
    base_sigma = annual_vol / np.sqrt(bars_per_year)
    base_mu = 0.0

    # regime path: expected dwell time ~ 2.5 days
    switch_p = 1.0 / (2.5 * (bars_per_year / 365.0))
    regime = int(rng.integers(0, len(_REGIMES)))
    regimes = np.empty(len(index), dtype=int)
    for i in range(len(index)):
        if rng.random() < switch_p:
            regime = int(rng.integers(0, len(_REGIMES)))
        regimes[i] = regime

    hour_factor = _HOUR_VOL[index.hour]
    weekend_factor = np.where(index.dayofweek >= 5, 0.75, 1.0)
    drift = np.array([_REGIMES[r][1] for r in regimes]) / bars_per_year
    sigma = base_sigma * np.array([_REGIMES[r][2] for r in regimes]) * hour_factor * weekend_factor

    # news jumps, concentrated on the 12:00-15:00 UTC macro window
    jump_p = np.where((index.hour >= 12) & (index.hour < 15), 0.004, 0.0009)
    jumps = (rng.random(len(index)) < jump_p) * rng.normal(0.0, 0.012, len(index))

    price = float(start_price)
    rows = np.empty((len(index), 5))
    sub_sigma = sigma / np.sqrt(substeps)
    for i in range(len(index)):
        open_px = price
        path = np.empty(substeps)
        step_drift = (base_mu + drift[i]) / substeps
        shocks = rng.normal(0.0, 1.0, substeps) * sub_sigma[i] + step_drift
        shocks[substeps // 2] += jumps[i]
        for s in range(substeps):
            price *= float(np.exp(shocks[s]))
            path[s] = price
        high = max(open_px, float(path.max()))
        low = min(open_px, float(path.min()))
        close = float(path[-1])
        move = abs(close / open_px - 1.0)
        volume = float(
            max(
                1.0,
                rng.gamma(4.0, 0.25)
                * (60.0 * hour_factor[i] * weekend_factor[i])
                * (1.0 + 120.0 * move),
            )
        )
        rows[i] = (open_px, high, low, close, volume)

    frame = pd.DataFrame(rows, columns=OHLCV_COLUMNS, index=index)
    frame.index.name = "timestamp"
    return frame


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def resample_ohlcv(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Aggregate base bars into ``timeframe`` bars (left-closed, left-labelled)."""
    agg = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }
    for name in OPTIONAL_COLUMNS:
        if name in df.columns:
            agg[name] = "last"
    out = df.resample(timeframe, label="left", closed="left").agg(agg)
    out.index.name = "timestamp"
    return out.dropna(subset=["open", "high", "low", "close"])


def fingerprint(df: pd.DataFrame) -> str:
    """SHA-256 of the OHLCV matrix so a report can be tied to its exact dataset."""
    payload = df[OHLCV_COLUMNS].round(6).to_csv().encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def describe(df: pd.DataFrame) -> dict[str, object]:
    return {
        "bars": int(len(df)),
        "start": str(df.index[0]),
        "end": str(df.index[-1]),
        "first_open": float(df["open"].iloc[0]),
        "last_close": float(df["close"].iloc[-1]),
        "high": float(df["high"].max()),
        "low": float(df["low"].min()),
        "fingerprint": fingerprint(df),
    }
