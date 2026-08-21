"""Orchestration: dataset -> per-timeframe features -> every strategy -> results."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import data as data_mod
from .engine import BacktestResult, ExecConfig, backtest_strategy
from .features import build_features
from .spec import StrategySpec

_TF_ALIASES = {
    "1m": "1min",
    "3m": "3min",
    "5m": "5min",
    "15m": "15min",
    "30m": "30min",
    "1h": "1h",
    "2h": "2h",
    "4h": "4h",
}


def normalise_timeframe(timeframe: str) -> str:
    return _TF_ALIASES.get(timeframe.strip().lower(), timeframe)


def higher_timeframe(timeframe: str) -> str:
    """Context timeframe used for the ``*_htf`` features."""
    delta = pd.Timedelta(pd.tseries.frequencies.to_offset(normalise_timeframe(timeframe)))
    return "1h" if delta < pd.Timedelta("1h") else "4h"


@dataclass
class Dataset:
    frame: pd.DataFrame
    provenance: dict = field(default_factory=dict)

    @property
    def is_simulated(self) -> bool:
        return self.provenance.get("source") == "synthetic"


def load_dataset(
    csv: str | Path | None = None,
    source: str = "synthetic",
    symbol: str = "BTCUSDT",
    interval: str = "5m",
    start: str = "2026-07-15",
    end: str = "2026-08-22",
    market: str = "futures",
    seed: int = 20260801,
    start_price: float = 60000.0,
) -> Dataset:
    """Load market data, preferring real data and falling back only when asked."""
    if csv:
        frame = data_mod.load_csv(csv)
        frame = frame.loc[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]
        provenance = {"source": "csv", "file": str(csv), "symbol": symbol, "interval": interval}
    elif source == "binance":
        frame = data_mod.fetch_binance(symbol, interval, start, end, market=market)
        provenance = {
            "source": "binance",
            "market": market,
            "symbol": symbol,
            "interval": interval,
        }
    elif source == "synthetic":
        freq = normalise_timeframe(interval)
        frame = data_mod.synthetic_ohlcv(start, end, freq, seed=seed, start_price=start_price)
        provenance = {
            "source": "synthetic",
            "symbol": f"SIM-{symbol}",
            "interval": interval,
            "seed": seed,
            "start_price": start_price,
            "warning": (
                "SIMULATED market data - deterministic random walk, NOT real BTC history. "
                "Re-run with --csv or --source binance for real results."
            ),
        }
    else:
        raise ValueError(f"unknown source {source!r}")

    if frame.empty:
        raise ValueError("dataset is empty for the requested window")
    provenance.update(data_mod.describe(frame))
    return Dataset(frame, provenance)


def build_feature_cache(base: pd.DataFrame, timeframes: list[str]) -> dict[str, pd.DataFrame]:
    cache: dict[str, pd.DataFrame] = {}
    for timeframe in sorted(set(timeframes)):
        tf = normalise_timeframe(timeframe)
        frame = base if tf == _infer_base_timeframe(base) else data_mod.resample_ohlcv(base, tf)
        cache[tf] = build_features(frame, htf=higher_timeframe(tf))
    return cache


def _infer_base_timeframe(base: pd.DataFrame) -> str:
    if len(base) < 3:
        raise ValueError("dataset too small")
    delta = pd.Series(base.index).diff().dropna().mode().iloc[0]
    minutes = int(delta.total_seconds() // 60)
    return f"{minutes}min" if minutes < 60 else f"{minutes // 60}h"


def run_all(
    specs: list[StrategySpec],
    dataset: Dataset,
    config: ExecConfig | None = None,
    trade_start: str | pd.Timestamp | None = None,
) -> list[BacktestResult]:
    """Backtest every strategy on the same dataset, each with its own equity."""
    config = config or ExecConfig()
    cache = build_feature_cache(dataset.frame, [s.timeframe for s in specs])
    start = pd.Timestamp(trade_start) if trade_start is not None else None

    results: list[BacktestResult] = []
    for spec in specs:
        features = cache[normalise_timeframe(spec.timeframe)]
        results.append(
            backtest_strategy(spec, features, dataset.frame, config=config, trade_start=start)
        )
    return results
