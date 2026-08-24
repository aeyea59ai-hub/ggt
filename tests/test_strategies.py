"""The 20 published strategies must stay loadable, unique and executable."""

from __future__ import annotations

import pytest

from btcscalp.features import build_features
from btcscalp.rules import evaluate
from btcscalp.runner import normalise_timeframe
from btcscalp.spec import StrategySpec, load_all


@pytest.fixture(scope="module")
def specs(strategies_dir):
    return load_all(strategies_dir)


def test_exactly_ten_long_and_ten_short(specs):
    assert len(specs) == 20
    assert sum(s.side == "long" for s in specs) == 10
    assert sum(s.side == "short" for s in specs) == 10


def test_ids_are_unique_and_well_formed(specs):
    ids = [s.id for s in specs]
    assert len(set(ids)) == len(ids)
    assert all(s.id[0] == ("L" if s.side == "long" else "S") for s in specs)


def test_every_strategy_is_documented_in_both_languages(specs):
    for s in specs:
        assert s.name_en and s.name_ar, s.id
        assert s.basis and s.basis_ar, s.id
        assert len(s.playbook_en) >= 5, s.id
        assert len(s.playbook_ar) >= 5, s.id


def test_risk_is_bounded_for_a_small_account(specs):
    for s in specs:
        assert 0 < s.risk.risk_pct <= 3.0, s.id
        assert 1 <= s.risk.max_leverage <= 20, s.id
        assert abs(sum(t.portion for t in s.risk.targets) - 1.0) < 1e-9, s.id
        assert s.risk.targets[0].r > 0, s.id


def test_every_strategy_defines_an_invalidation(specs):
    """A day-trading rule with no stop and no time limit is not a strategy."""
    for s in specs:
        assert s.risk.stop_type in {"atr", "swing", "percent", "level"}, s.id
        assert s.risk.time_stop_bars > 0, s.id


def test_every_rule_resolves_against_the_real_feature_set(specs, sample):
    cache = {}
    for spec in specs:
        tf = normalise_timeframe(spec.timeframe)
        if tf not in cache:
            from btcscalp.data import resample_ohlcv

            frame = sample if tf == "5min" else resample_ohlcv(sample, tf)
            cache[tf] = build_features(frame, htf="1h")
        features = cache[tf]
        skipped: set[str] = set()
        evaluate(spec.entry, features, skipped)
        evaluate(spec.exit_rules, features, skipped)
        if spec.risk.stop_type == "level":
            assert spec.risk.stop_level in features.columns, spec.id


def test_unknown_keys_are_rejected():
    with pytest.raises(ValueError):
        StrategySpec.from_obj(
            {
                "id": "X",
                "side": "long",
                "entry": {"all": [{"left": "close", "op": "gt", "right": 1}]},
                "typo_key": 1,
            }
        )


def test_target_portions_must_sum_to_one():
    with pytest.raises(ValueError):
        StrategySpec.from_obj(
            {
                "id": "X",
                "side": "long",
                "entry": {"all": [{"left": "close", "op": "gt", "right": 1}]},
                "risk": {"targets": [{"r": 1.0, "portion": 0.4}]},
            }
        )
