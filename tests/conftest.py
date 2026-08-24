"""Shared fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from btcscalp.data import synthetic_ohlcv  # noqa: E402


@pytest.fixture(scope="session")
def sample() -> pd.DataFrame:
    return synthetic_ohlcv("2026-01-01", "2026-01-15", "5min", seed=7, start_price=60000.0)


@pytest.fixture(scope="session")
def strategies_dir() -> Path:
    return ROOT / "strategies"
