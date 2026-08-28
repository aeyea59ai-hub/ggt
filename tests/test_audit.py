from __future__ import annotations

import pandas as pd

from btcscalp.audit import (
    audit_all,
    audit_spec,
    condition_selectivity,
    duplicate_candidates,
    entry_signals,
    feature_family,
    render_markdown,
)
from btcscalp.runner import build_feature_cache, load_dataset, normalise_timeframe
from btcscalp.spec import load_all


def specs():
    return load_all("strategies")


def by_id(report):
    return {block["id"]: block for block in report["strategies"]}


def codes(block):
    return {finding["code"] for finding in block["findings"]}


def test_every_strategy_is_audited():
    report = audit_all(specs())
    assert report["strategy_count"] == 20
    assert len(report["strategies"]) == 20


def test_the_audit_never_claims_a_real_backtest_it_did_not_run():
    report = audit_all(specs())
    assert report["backtest_evidence"]["status"] == "BACKTEST EXECUTION NOT AVAILABLE IN THIS ENVIRONMENT"
    assert report["backtest_evidence"]["real_market_trades"] == 0
    for block in report["strategies"]:
        assert block["verdict"]["statistical"] == "INSUFFICIENT EVIDENCE"


def test_the_two_fade_setups_are_flagged_for_having_no_regime_filter():
    blocks = by_id(audit_all(specs()))
    for sid in ("L04", "L05", "S04", "S05"):
        assert "NO_REGIME_FILTER" in codes(blocks[sid]), sid
    for sid in ("L02", "L06", "S02", "S06"):
        assert "NO_REGIME_FILTER" not in codes(blocks[sid]), sid


def test_a_condition_that_ohlc_already_guarantees_is_flagged():
    blocks = by_id(audit_all(specs()))
    assert blocks["L05"]["vacuous_conditions"] == ["close > low"]
    assert blocks["S05"]["vacuous_conditions"] == ["close < high"]
    assert "VACUOUS_CONDITION" in codes(blocks["L05"])


def test_a_confirmation_block_that_a_plain_directional_candle_satisfies_is_flagged():
    blocks = by_id(audit_all(specs()))
    assert blocks["L01"]["weak_confirmation"] == ["is_bull_bar"]
    assert "WEAK_CONFIRMATION_BLOCK" in codes(blocks["L01"])
    assert "WEAK_CONFIRMATION_BLOCK" in codes(blocks["S01"])


def test_a_confluence_threshold_that_forces_every_check_is_just_an_and():
    blocks = by_id(audit_all(specs()))
    model = blocks["L05"]["confluence"]
    assert len(model["weighted"]) == 3
    assert model["conditions_needed_at_threshold"] == 3
    assert model["threshold_is_equivalent_to_and"] is True
    assert "THRESHOLD_ADDS_NOTHING" in codes(blocks["L05"])
    assert blocks["L01"]["confluence"]["threshold_is_equivalent_to_and"] is False


def test_the_cost_hurdle_is_reported_in_r_for_atr_stops_and_left_unknown_otherwise():
    blocks = by_id(audit_all(specs(), round_trip_fraction=0.0014))
    atr_stop = blocks["L02"]["cost_hurdle"]
    assert atr_stop["known"] is True
    assert atr_stop["cost_r_at_atr_pct_0.3"] > 0.3
    # a wider stop in ATR terms must cost proportionally less in R
    assert atr_stop["cost_r_at_atr_pct_0.6"] < atr_stop["cost_r_at_atr_pct_0.3"]
    assert blocks["L01"]["cost_hurdle"]["known"] is False
    assert "level stop" in blocks["L01"]["cost_hurdle"]["reason"]


def test_risk_and_leverage_limits_are_flagged_against_the_one_percent_rule():
    blocks = by_id(audit_all(specs()))
    for block in blocks.values():
        assert "RISK_PER_TRADE_ABOVE_1PCT" in codes(block)
    assert "LEVERAGE_CAP_ABOVE_10X" in codes(blocks["L02"])
    assert "LEVERAGE_CAP_ABOVE_10X" not in codes(blocks["L05"])


def test_the_structural_verdict_follows_the_worst_finding():
    blocks = by_id(audit_all(specs()))
    for block in blocks.values():
        severities = {finding["severity"] for finding in block["findings"]}
        if "high" in severities:
            assert block["verdict"]["structural"] == "REBUILD"
        elif "medium" in severities:
            assert block["verdict"]["structural"] == "KEEP WITH MINOR FIXES"
        else:
            assert block["verdict"]["structural"] == "KEEP"


def test_feature_families_group_the_indicators_that_measure_the_same_thing():
    assert feature_family("ema200") == "trend"
    assert feature_family("ema50_htf") == "trend"
    assert feature_family("rsi14") == "momentum"
    assert feature_family("bull_engulf") == "candle"
    assert feature_family("nonexistent_feature") == "other"


def test_selectivity_counts_how_often_each_rule_is_true():
    dataset = load_dataset(source="synthetic", start="2026-01-01", end="2026-01-20", seed=7)
    all_specs = specs()
    cache = build_feature_cache(dataset.frame, [s.timeframe for s in all_specs])
    spec = next(s for s in all_specs if s.id == "L05")
    result = condition_selectivity(spec, cache[normalise_timeframe(spec.timeframe)])

    assert result["bars"] > 0
    assert {row["block"] for row in result["conditions"]} <= {"all", "any", "none"}
    rates = [row["hit_rate"] for row in result["conditions"] if row["hit_rate"] is not None]
    assert rates and all(0.0 <= rate <= 1.0 for rate in rates)
    assert 0.0 <= result["entry_hit_rate"] <= 1.0
    # the entry can never be true more often than its rarest mandatory condition
    mandatory = [
        row["hit_rate"]
        for row in result["conditions"]
        if row["block"] == "all" and row["hit_rate"] is not None
    ]
    assert result["entry_hit_rate"] <= min(mandatory) + 1e-9


def test_a_missing_column_is_reported_instead_of_guessed():
    dataset = load_dataset(source="synthetic", start="2026-01-01", end="2026-01-20", seed=7)
    all_specs = specs()
    cache = build_feature_cache(dataset.frame, [s.timeframe for s in all_specs])
    spec = next(s for s in all_specs if s.id == "S05")
    result = condition_selectivity(spec, cache[normalise_timeframe(spec.timeframe)])

    funding = [row for row in result["conditions"] if "funding" in row["rule"]]
    assert funding and funding[0]["hit_rate"] is None
    assert funding[0]["missing"] == ["funding_rate_bp"]


def test_similar_pairs_report_both_shared_inputs_and_measured_co_firing():
    all_specs = specs()
    index = pd.date_range("2026-01-01", periods=6, freq="15min", tz="UTC")
    signals = {s.id: pd.Series(False, index=index) for s in all_specs}
    signals["L03"].iloc[:3] = True
    signals["L10"].iloc[1:4] = True

    pairs = duplicate_candidates(all_specs, signals, top=50)
    assert all(pair["a"] < pair["b"] or pair["a"] != pair["b"] for pair in pairs)
    pair = next(p for p in pairs if {p["a"], p["b"]} == {"L03", "L10"})
    assert pair["signal_jaccard"] == 0.5  # 2 shared bars out of 4
    assert 0.0 <= pair["feature_jaccard"] <= 1.0
    # long and short variants of the same idea are never compared against each other
    assert not any({p["a"], p["b"]} == {"L03", "S03"} for p in pairs)


def test_entry_signals_agree_with_the_selectivity_summary():
    dataset = load_dataset(source="synthetic", start="2026-01-01", end="2026-01-20", seed=7)
    all_specs = specs()
    cache = build_feature_cache(dataset.frame, [s.timeframe for s in all_specs])
    spec = next(s for s in all_specs if s.id == "L01")
    features = cache[normalise_timeframe(spec.timeframe)]

    assert int(entry_signals(spec, features).sum()) == condition_selectivity(spec, features)[
        "entry_signals"
    ]


def test_the_report_renders_to_markdown_without_placeholders():
    text = render_markdown(audit_all(specs()))
    assert "BACKTEST EXECUTION NOT AVAILABLE IN THIS ENVIRONMENT" in text
    assert "## 1. Structure" in text
    assert "## 5. Most similar same-side strategy pairs" in text
    assert "TODO" not in text and "None" not in text


def test_auditing_a_single_spec_needs_no_market_data():
    spec = next(s for s in specs() if s.id == "L06")
    block = audit_spec(spec)
    assert block["id"] == "L06"
    assert block["selectivity"] is None
    assert block["verdict"]["statistical"] == "INSUFFICIENT EVIDENCE"
