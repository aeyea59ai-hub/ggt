"""Feature construction, dataset plumbing and the end-to-end run."""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from btcscalp.data import fingerprint, load_csv, resample_ohlcv, save_csv, synthetic_ohlcv
from btcscalp.engine import ExecConfig
from btcscalp.features import build_features
from btcscalp.metrics import portfolio_curve, summarize
from btcscalp.report import _json_safe, build_report, write_excel
from btcscalp.runner import higher_timeframe, load_dataset, normalise_timeframe, run_all
from btcscalp.spec import StrategySpec


def test_synthetic_data_is_deterministic_and_ohlc_consistent():
    a = synthetic_ohlcv("2026-02-01", "2026-02-05", "5min", seed=42)
    b = synthetic_ohlcv("2026-02-01", "2026-02-05", "5min", seed=42)
    pd.testing.assert_frame_equal(a, b)
    assert fingerprint(a) == fingerprint(b)
    assert (a["high"] >= a[["open", "close"]].max(axis=1) - 1e-9).all()
    assert (a["low"] <= a[["open", "close"]].min(axis=1) + 1e-9).all()
    assert (a["volume"] > 0).all()
    assert a.index.is_monotonic_increasing


def test_a_different_seed_gives_a_different_tape():
    a = synthetic_ohlcv("2026-02-01", "2026-02-05", "5min", seed=1)
    b = synthetic_ohlcv("2026-02-01", "2026-02-05", "5min", seed=2)
    assert fingerprint(a) != fingerprint(b)


def test_resampling_preserves_the_period_extremes(sample):
    fifteen = resample_ohlcv(sample, "15min")
    first = sample.iloc[:3]
    row = fifteen.iloc[0]
    assert row["open"] == pytest.approx(first["open"].iloc[0])
    assert row["high"] == pytest.approx(first["high"].max())
    assert row["low"] == pytest.approx(first["low"].min())
    assert row["close"] == pytest.approx(first["close"].iloc[-1])
    assert row["volume"] == pytest.approx(first["volume"].sum())


def test_csv_round_trip(tmp_path, sample):
    path = save_csv(sample.head(50), tmp_path / "x.csv")
    back = load_csv(path)
    pd.testing.assert_frame_equal(sample.head(50), back, check_freq=False)


def test_timeframe_helpers():
    assert normalise_timeframe("5m") == "5min"
    assert normalise_timeframe("15min") == "15min"
    assert normalise_timeframe("1h") == "1h"
    assert higher_timeframe("5min") == "1h"
    assert higher_timeframe("15min") == "1h"
    assert higher_timeframe("4h") == "4h"


def test_features_are_finite_and_named(sample):
    feats = build_features(sample, htf="1h")
    assert len(feats.columns) > 60
    tail = feats.tail(500)
    for column in ("ema21", "rsi14", "atr14", "vwap", "adx14", "bb_upper", "supertrend"):
        assert tail[column].notna().all(), column
    assert set(feats["st_dir"].dropna().unique()) <= {-1.0, 1.0}
    assert feats["rsi14"].dropna().between(0, 100).all()


def test_higher_timeframe_features_never_use_the_current_htf_candle(sample):
    """``ema50_htf`` must only change on completed higher-timeframe candles."""
    feats = build_features(sample, htf="1h")
    ema = feats["ema50_htf"].dropna()
    changes = ema[ema.diff().abs() > 0].index
    assert all(ts.minute == 0 for ts in changes[:50])


def test_features_do_not_change_when_future_bars_are_added(sample):
    """The strongest possible look-ahead check on the whole feature matrix."""
    cut = 2000
    full = build_features(sample, htf="1h").iloc[:cut]
    part = build_features(sample.iloc[:cut], htf="1h")
    shared = [c for c in full.columns if c in part.columns]
    # ignore the trailing bars whose higher-timeframe candle is still forming
    a = full[shared].iloc[200:-24].to_numpy(dtype=float)
    b = part[shared].iloc[200:-24].to_numpy(dtype=float)
    assert np.allclose(a, b, equal_nan=True)


def test_opening_range_is_only_available_after_the_window_closes(sample):
    feats = build_features(sample, htf="1h")
    day = feats.loc["2026-01-03"]
    inside = day.between_time("00:00", "00:55")
    assert inside["or0_high"].isna().all()
    after = day.between_time("01:00", "01:30")
    assert after["or0_high"].notna().all()


def test_end_to_end_run_and_report(tmp_path):
    dataset = load_dataset(source="synthetic", start="2026-02-01", end="2026-02-20", seed=11)
    assert dataset.is_simulated
    specs = [
        StrategySpec.from_obj(
            {
                "id": "L99",
                "side": "long",
                "timeframe": "15min",
                "name_en": "test long",
                "name_ar": "اختبار",
                "entry": {"all": [{"left": "close", "op": "cross_up", "right": "ema21"}]},
                "exit": {"any": [{"left": "close", "op": "cross_down", "right": "ema9"}]},
                "risk": {
                    "stop_type": "atr",
                    "stop_atr_mult": 1.5,
                    "targets": [{"r": 1.0, "portion": 0.5}, {"r": 2.0, "portion": 0.5}],
                    "time_stop_bars": 16,
                    "max_leverage": 10,
                    "risk_pct": 1.0,
                },
            }
        )
    ]
    config = ExecConfig(initial_equity=1000.0)
    results = run_all(specs, dataset, config=config, trade_start="2026-02-05")
    assert results and results[0].signals > 0
    trades = results[0].trades_frame
    assert not trades.empty
    assert (trades["entry_time"] >= pd.Timestamp("2026-02-05")).all()
    assert (trades["exit_time"] >= trades["entry_time"]).all()

    stats = summarize(results[0], config.initial_equity)
    assert stats["trades"] == len(trades)
    assert stats["wins"] + stats["losses"] == stats["trades"]

    curve = portfolio_curve(results, config.initial_equity)
    assert curve.iloc[0] != 0

    paths = build_report(specs, results, dataset, config, out_dir=tmp_path, label="t")
    for path in paths.values():
        assert path
    text = (tmp_path / "report_ar.md").read_text(encoding="utf-8")
    assert "تحذير" in text  # the simulated-data banner must be present
    assert "--csv" in text  # and the command to redo it on real data
    english = (tmp_path / "report_en.md").read_text(encoding="utf-8")
    assert "SIMULATED DATA" in english

    # summary.json must be parseable by a strict parser: a strategy that never lost has an
    # infinite profit factor, and bare Infinity is not legal JSON.
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["headline"]["strategies"] == len(specs)
    for row in summary["strategies"]:
        assert row["profit_factor"] is None or math.isfinite(row["profit_factor"])


def test_summary_json_has_no_infinity(tmp_path):
    # profit_factor is inf for a strategy that never lost; json.dumps would write a bare
    # Infinity literal, which strict parsers reject.
    payload = {
        "a": float("inf"),
        "b": float("-inf"),
        "c": float("nan"),
        "d": [1.0, float("inf")],
        "e": {"f": float("nan"), "g": 2},
        "h": "text",
        "i": None,
    }
    safe = _json_safe(payload)
    raw = json.dumps(safe, allow_nan=False)
    assert "Infinity" not in raw and "NaN" not in raw
    back = json.loads(raw)
    assert back["a"] is None and back["b"] is None and back["c"] is None
    assert back["d"] == [1.0, None]
    assert back["e"] == {"f": None, "g": 2}
    assert back["h"] == "text" and back["i"] is None


def test_write_excel_produces_expected_sheets(tmp_path):
    dataset = load_dataset(source="synthetic", start="2026-02-01", end="2026-02-20", seed=77)
    specs = [
        StrategySpec.from_obj(
            {
                "id": "L98",
                "side": "long",
                "timeframe": "15min",
                "name_en": "excel test",
                "name_ar": "اختبار إكسيل",
                "entry": {"all": [{"left": "close", "op": "cross_up", "right": "ema21"}]},
                "exit": {"any": [{"left": "close", "op": "cross_down", "right": "ema9"}]},
                "risk": {
                    "stop_type": "atr",
                    "stop_atr_mult": 1.5,
                    "targets": [{"r": 1.0, "portion": 1.0}],
                    "time_stop_bars": 16,
                    "max_leverage": 10,
                    "risk_pct": 1.0,
                },
            }
        )
    ]
    config = ExecConfig(initial_equity=1000.0)
    results = run_all(specs, dataset, config=config, trade_start="2026-02-05")

    stats = [summarize(r, config.initial_equity) for r in results]
    trade_frames = [r.trades_frame for r in results if not r.trades_frame.empty]
    trades = pd.concat(trade_frames) if trade_frames else pd.DataFrame()
    curve = portfolio_curve(results, config.initial_equity)

    from btcscalp.report import _daily_pnl
    daily = _daily_pnl(trades) if not trades.empty else pd.DataFrame()

    excel_path = write_excel(stats, trades, curve, daily, tmp_path / "report.xlsx")
    assert excel_path.exists()

    import openpyxl
    wb = openpyxl.load_workbook(excel_path)
    assert "Summary" in wb.sheetnames
    assert "Trades" in wb.sheetnames
    assert "Equity" in wb.sheetnames
    assert "Daily PnL" in wb.sheetnames


def test_build_report_includes_excel_key(tmp_path):
    dataset = load_dataset(source="synthetic", start="2026-02-01", end="2026-02-10", seed=55)
    specs = [
        StrategySpec.from_obj(
            {
                "id": "L97",
                "side": "long",
                "timeframe": "15min",
                "name_en": "xls key test",
                "name_ar": "مفتاح إكسيل",
                "entry": {"all": [{"left": "close", "op": "cross_up", "right": "ema21"}]},
                "exit": {"any": [{"left": "close", "op": "cross_down", "right": "ema9"}]},
                "risk": {
                    "stop_type": "atr",
                    "stop_atr_mult": 1.5,
                    "targets": [{"r": 1.0, "portion": 1.0}],
                    "time_stop_bars": 16,
                    "max_leverage": 10,
                    "risk_pct": 1.0,
                },
            }
        )
    ]
    config = ExecConfig(initial_equity=1000.0)
    results = run_all(specs, dataset, config=config, trade_start="2026-02-03")
    paths = build_report(specs, results, dataset, config, out_dir=tmp_path, label="t")
    assert "excel" in paths
    from pathlib import Path
    assert Path(paths["excel"]).exists()
