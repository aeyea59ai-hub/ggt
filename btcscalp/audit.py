"""Static audit of the strategy specs: structure, redundancy, risk and selectivity.

The audit is *computed from the YAML files*, never hand-written, so every claim in
``FINAL_STRATEGY_AUDIT.md`` can be regenerated and checked with::

    python -m btcscalp audit

What it can decide on its own (no market data needed):

* how many conditions really gate a trade, and how many are cosmetic;
* whether a mandatory market-regime filter exists at all (a mean-reversion setup
  with no trend veto will trade straight into a trend);
* whether the "confirmations" are independent or three views of one indicator;
* whether a documented filter silently disappears when funding / open-interest
  columns are missing;
* how much of one R the round trip costs, given a stop distance;
* which strategies are near-duplicates of each other.

What it explicitly cannot decide: whether a strategy makes money.  That needs real
Binance USDⓈ-M Futures history, and every verdict here therefore carries a separate
``statistical`` field that stays ``INSUFFICIENT EVIDENCE`` until such a run exists.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

import pandas as pd

from .spec import Condition, StrategySpec

# --------------------------------------------------------------------------- #
# feature taxonomy
# --------------------------------------------------------------------------- #
FEATURE_FAMILIES: dict[str, str] = {
    "ema9": "trend", "ema21": "trend", "ema50": "trend", "ema200": "trend",
    "ema50_htf": "trend", "ema200_htf": "trend", "supertrend": "trend",
    "st_dir": "trend", "adx14": "trend", "di_plus": "trend", "di_minus": "trend",
    "macd": "momentum", "macd_signal": "momentum", "macd_hist": "momentum",
    "rsi14": "momentum", "stochrsi_k": "momentum", "stochrsi_d": "momentum",
    "roc5": "momentum", "rsi_div_bull": "momentum", "rsi_div_bear": "momentum",
    "atr14": "volatility", "atr_pct": "volatility", "bb_upper": "volatility",
    "bb_mid": "volatility", "bb_lower": "volatility", "bb_width": "volatility",
    "bb_width_rank": "volatility", "kc_upper": "volatility", "kc_lower": "volatility",
    "squeeze_on": "volatility", "squeeze_off": "volatility",
    "volume": "volume", "vol_sma20": "volume", "vol_ratio": "volume",
    "vol_z": "volume", "obv": "volume", "obv_ema": "volume",
    "vwap": "vwap", "vwap_dist_atr": "vwap",
    "pivot_p": "level", "pivot_r1": "level", "pivot_r2": "level",
    "pivot_s1": "level", "pivot_s2": "level", "prev_day_high": "level",
    "prev_day_low": "level", "or0_high": "level", "or0_low": "level",
    "orl_high": "level", "orl_low": "level", "orn_high": "level", "orn_low": "level",
    "pivot_high": "structure", "pivot_low": "structure",
    "dist_pivot_high_atr": "structure", "dist_pivot_low_atr": "structure",
    "broke_pivot_high": "structure", "broke_pivot_low": "structure",
    "sweep_pdl": "structure", "sweep_pdh": "structure",
    "sweep_pivot_low": "structure", "sweep_pivot_high": "structure",
    "fib_dir": "fibonacci", "fib_618": "fibonacci", "fib_786": "fibonacci",
    "fib_500": "fibonacci", "fib_382": "fibonacci", "fib_leg_high": "fibonacci",
    "fib_leg_low": "fibonacci", "fib618_dist_atr": "fibonacci",
    "in_golden_pocket": "fibonacci", "touched_golden_pocket": "fibonacci",
    "body": "candle", "body_ratio": "candle", "upper_wick_ratio": "candle",
    "lower_wick_ratio": "candle", "is_bull_bar": "candle", "is_bear_bar": "candle",
    "bull_engulf": "candle", "bear_engulf": "candle", "hammer": "candle",
    "shooting_star": "candle",
    "hour": "time", "dow": "time", "is_weekend": "time", "is_asia": "time",
    "is_london": "time", "is_ny": "time",
    "funding_rate": "derivatives", "funding_rate_bp": "derivatives",
    "open_interest": "derivatives", "oi_change_pct": "derivatives",
    "open": "price", "high": "price", "low": "price", "close": "price",
}

#: features that answer "which regime are we in?" - section 7 of the audit brief
#: requires every strategy to gate on one before it may trade at all.
REGIME_FEATURES = frozenset(
    {
        "ema50", "ema200", "ema50_htf", "ema200_htf", "st_dir", "supertrend",
        "adx14", "di_plus", "di_minus", "atr_pct", "bb_width_rank",
        "squeeze_on", "squeeze_off",
    }
)
HTF_FEATURES = frozenset({"ema50_htf", "ema200_htf"})
VOLUME_FEATURES = frozenset({"vol_ratio", "vol_z", "volume", "obv", "obv_ema", "vol_sma20"})
DERIVATIVE_FEATURES = frozenset(
    {"funding_rate", "funding_rate_bp", "open_interest", "oi_change_pct"}
)
#: conditions that are true on almost every bar, so they pad the condition count
#: without gating anything: close is inside [low, high] by the definition of OHLC.
STRUCTURALLY_VACUOUS = frozenset(
    {("close", "gt", "low"), ("close", "gte", "low"), ("close", "lt", "high"),
     ("close", "lte", "high"), ("high", "gte", "close"), ("low", "lte", "close")}
)
#: a "confirmation" that is true whenever the candle merely closed in our direction
LOW_INFORMATION = frozenset({"is_bull_bar", "is_bear_bar"})

CONFLUENCE_THRESHOLD = 0.75
#: ATR-as-a-percent-of-price scenarios used for the cost hurdle.  BTC 5m/15m ATR
#: normally sits in this band; the arithmetic is exact, the band is an assumption.
ATR_PCT_SCENARIOS = (0.15, 0.30, 0.60)


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str  # high | medium | low
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "message": self.message}


def feature_family(name: str) -> str:
    return FEATURE_FAMILIES.get(name, "other")


def condition_features(cond: Condition) -> list[str]:
    """Feature names a condition reads (numbers and ``feature[k]`` shifts included)."""
    raw: list[object] = [cond.left]
    if isinstance(cond.right, (list, tuple)):
        raw.extend(cond.right)
    else:
        raw.append(cond.right)
    names = []
    for value in raw:
        if not isinstance(value, str):
            continue
        name = value.strip().split("[", 1)[0]
        if name in FEATURE_FAMILIES or name.isidentifier():
            names.append(name)
    return names


def _signature(cond: Condition) -> tuple[str, str, object]:
    right = tuple(cond.right) if isinstance(cond.right, list) else cond.right
    return (cond.left.split("[", 1)[0], cond.op, right)


# --------------------------------------------------------------------------- #
# per-strategy audit
# --------------------------------------------------------------------------- #
def _confluence_model(spec: StrategySpec) -> dict:
    """Section 4/5: split the rules into a hard gate and a weighted score.

    Weights are deliberately equal.  Fitting weights without out-of-sample data is
    exactly the curve fitting the brief warns about, so the audit reports what the
    0.75 threshold would actually mean rather than inventing a tuned model.
    """
    mandatory = [c.describe() for c in spec.entry.all if not c.optional]
    vetoes = [c.describe() for c in spec.entry.none]
    weighted = [c.describe() for c in spec.entry.any]
    weighted += [f"{c.describe()} (optional)" for c in spec.entry.all if c.optional]
    n = len(weighted)
    needed = math.ceil(CONFLUENCE_THRESHOLD * n) if n else 0
    return {
        "mandatory": mandatory,
        "vetoes": vetoes,
        "weighted": weighted,
        "weight_each": round(1.0 / n, 4) if n else None,
        "threshold": CONFLUENCE_THRESHOLD,
        "achievable_scores": [round(k / n, 4) for k in range(n + 1)] if n else [],
        "conditions_needed_at_threshold": needed,
        "threshold_is_equivalent_to_and": bool(n and needed == n),
    }


def _cost_hurdle(spec: StrategySpec, round_trip_fraction: float) -> dict:
    """Round-trip cost expressed in R, i.e. cost / stop distance.

    Exact where the stop distance is a known ATR multiple; ``None`` for swing and
    level stops, whose distance is only known once real bars exist.
    """
    if spec.risk.stop_type != "atr":
        return {"known": False, "reason": f"{spec.risk.stop_type} stop: distance is data dependent"}
    out = {"known": True, "stop_atr_mult": spec.risk.stop_atr_mult}
    for atr_pct in ATR_PCT_SCENARIOS:
        stop_pct = spec.risk.stop_atr_mult * atr_pct / 100.0
        out[f"cost_r_at_atr_pct_{atr_pct}"] = round(round_trip_fraction / stop_pct, 3)
    return out


def _risk_block(spec: StrategySpec) -> dict:
    risk = spec.risk
    payoff = sum(t.r * t.portion for t in risk.targets)
    return {
        "stop_type": risk.stop_type,
        "stop_atr_mult": risk.stop_atr_mult if risk.stop_type == "atr" else None,
        "stop_level": risk.stop_level or None,
        "stop_buffer_atr": risk.stop_buffer_atr,
        "targets": [{"r": t.r, "portion": t.portion} for t in risk.targets],
        "payoff_r": round(payoff, 3),
        "breakeven_win_rate_pct": round(100.0 / (1.0 + payoff), 1) if payoff > 0 else None,
        "breakeven_at_r": risk.breakeven_at_r,
        "trail_atr_mult": risk.trail_atr_mult,
        "time_stop_bars": risk.time_stop_bars,
        "max_leverage": risk.max_leverage,
        "risk_pct": risk.risk_pct,
    }


def _findings(spec: StrategySpec, block: dict, selectivity: dict | None) -> list[Finding]:
    found: list[Finding] = []
    conditions = block["conditions"]
    risk = block["risk"]

    if not block["regime_filter"]:
        found.append(
            Finding(
                "NO_REGIME_FILTER",
                "high",
                "no mandatory trend/volatility condition: the setup can fire in any "
                "regime, including straight into the trend it fades",
            )
        )
    for rule in block["vacuous_conditions"]:
        measured = ""
        if selectivity is not None:
            for row in selectivity["conditions"]:
                if row["rule"] == rule and row.get("hit_rate") is not None:
                    measured = f" (true on {row['hit_rate']:.1%} of sample bars)"
        found.append(
            Finding(
                "VACUOUS_CONDITION",
                "low",
                f"'{rule}' is true by construction except when the bar closes exactly on "
                f"its extreme{measured}: it reads like a 'closed off the low/high' filter "
                "but barely filters anything, inflating the mandatory-condition count",
            )
        )
    if block["weak_confirmation"]:
        found.append(
            Finding(
                "WEAK_CONFIRMATION_BLOCK",
                "medium",
                "the confirmation block can be satisfied by "
                f"{', '.join(block['weak_confirmation'])} alone, which is true whenever the "
                "candle closed in the trade's direction",
            )
        )
    if block["derivatives_filter"]["present"] and block["derivatives_filter"]["all_optional"]:
        found.append(
            Finding(
                "DERIVATIVES_FILTER_OPTIONAL",
                "medium",
                "the funding / open-interest filter is optional, so it silently "
                "disappears on datasets without those columns - the tested rule set "
                "is then not the documented one",
            )
        )
    total = conditions["total"]
    if total < 5:
        found.append(
            Finding("THIN_CONDITION_SET", "low", f"only {total} conditions define this setup")
        )
    if total > 10:
        found.append(
            Finding(
                "DENSE_CONDITION_SET",
                "low",
                f"{total} conditions: more rules than a 100-trade sample can justify",
            )
        )
    if block["confluence"]["threshold_is_equivalent_to_and"]:
        n = len(block["confluence"]["weighted"])
        found.append(
            Finding(
                "THRESHOLD_ADDS_NOTHING",
                "low",
                f"with {n} weighted conditions a 75% confluence threshold means "
                f"{block['confluence']['conditions_needed_at_threshold']} of {n}, i.e. "
                "a plain AND - the score cannot discriminate",
            )
        )
    for family, names in block["redundant_families"].items():
        found.append(
            Finding(
                "CORRELATED_CONFIRMATIONS",
                "low",
                f"{len(names)} {family} features ({', '.join(names)}) are counted as "
                "separate evidence although they measure much the same thing",
            )
        )
    if risk["risk_pct"] > 1.0:
        found.append(
            Finding(
                "RISK_PER_TRADE_ABOVE_1PCT",
                "medium",
                f"{risk['risk_pct']}% of equity per trade before any edge has been "
                "demonstrated on real data",
            )
        )
    if risk["max_leverage"] > 10:
        found.append(
            Finding(
                "LEVERAGE_CAP_ABOVE_10X",
                "medium",
                f"leverage cap {risk['max_leverage']:g}x leaves little room between the "
                "stop and the liquidation price",
            )
        )
    if not spec.exit_rules.conditions():
        found.append(
            Finding(
                "NO_SIGNAL_EXIT",
                "medium",
                "no rule-based invalidation: the trade can only end at stop, target "
                "or time stop",
            )
        )
    if selectivity is not None:
        rate = selectivity.get("entry_hit_rate")
        if rate is not None and rate <= 0.0:
            found.append(
                Finding(
                    "NEVER_FIRES_IN_SAMPLE",
                    "high",
                    "the full entry rule was never true on the neutral sample tape: "
                    "the conjunction may be effectively unreachable",
                )
            )
        elif rate is not None and rate < 0.0005:
            found.append(
                Finding(
                    "VERY_LOW_SELECTIVITY",
                    "medium",
                    f"the entry rule fired on {rate * 100:.3f}% of bars: reaching 100 "
                    "trades needs a much longer history or more symbols",
                )
            )
        vacuous = set(block["vacuous_conditions"])
        for row in selectivity["conditions"]:
            hit = row.get("hit_rate")
            if hit is None or row["rule"] in vacuous:
                continue
            if row["block"] == "none" and hit <= 0.0:
                found.append(
                    Finding(
                        "INERT_VETO",
                        "medium",
                        f"the veto '{row['rule']}' was never true on the sample tape, so "
                        "the protection it promises never actually engages: the threshold "
                        "looks mis-scaled for this timeframe",
                    )
                )
            elif row["block"] == "all" and hit >= 0.95:
                found.append(
                    Finding(
                        "NEAR_VACUOUS_CONDITION",
                        "medium",
                        f"the mandatory condition '{row['rule']}' was true on "
                        f"{hit:.1%} of sample bars: it counts towards the setup but "
                        "removes almost nothing",
                    )
                )
    return found


def audit_spec(
    spec: StrategySpec,
    round_trip_fraction: float = 0.0014,
    selectivity: dict | None = None,
) -> dict:
    """Audit one strategy from its spec alone (plus optional selectivity numbers)."""
    entry_conditions = spec.entry.conditions()
    mandatory = [c for c in spec.entry.all if not c.optional]
    optional = [c for c in spec.entry.all if c.optional]

    features: list[str] = []
    for cond in entry_conditions:
        features.extend(condition_features(cond))
    unique_features = sorted(set(features))

    mandatory_features = {f for c in mandatory + list(spec.entry.none) for f in condition_features(c)}
    families: dict[str, list[str]] = {}
    for name in unique_features:
        families.setdefault(feature_family(name), []).append(name)

    deriv = sorted(set(unique_features) & DERIVATIVE_FEATURES)
    deriv_conditions = [c for c in entry_conditions if set(condition_features(c)) & DERIVATIVE_FEATURES]

    block: dict = {
        "id": spec.id,
        "name_en": spec.name_en,
        "side": spec.side,
        "timeframe": spec.timeframe,
        "family": spec.family,
        "session_hours": len(spec.hours_utc),
        "trades_weekends": 5 in spec.days or 6 in spec.days,
        "conditions": {
            "mandatory": len(mandatory),
            "optional": len(optional),
            "confirmations": len(spec.entry.any),
            "vetoes": len(spec.entry.none),
            "total": len(entry_conditions),
            "exit_rules": len(spec.exit_rules.conditions()),
        },
        "features": unique_features,
        "families": {k: sorted(v) for k, v in sorted(families.items())},
        "regime_filter": bool(mandatory_features & REGIME_FEATURES),
        "regime_features": sorted(mandatory_features & REGIME_FEATURES),
        "htf_confirmation": bool(set(unique_features) & HTF_FEATURES),
        "volume_confirmation": bool(set(unique_features) & VOLUME_FEATURES),
        "derivatives_filter": {
            "present": bool(deriv),
            "features": deriv,
            "all_optional": bool(deriv_conditions) and all(c.optional for c in deriv_conditions),
        },
        "vacuous_conditions": [
            c.describe() for c in entry_conditions if _signature(c) in STRUCTURALLY_VACUOUS
        ],
        "weak_confirmation": sorted(
            {
                name
                for c in spec.entry.any
                for name in condition_features(c)
                if name in LOW_INFORMATION
            }
        ),
        "redundant_families": {
            family: names
            for family, names in families.items()
            if len(names) >= 3 and family not in {"price", "time"}
        },
        "confluence": _confluence_model(spec),
        "risk": _risk_block(spec),
        "cost_hurdle": _cost_hurdle(spec, round_trip_fraction),
        "selectivity": selectivity,
    }

    findings = _findings(spec, block, selectivity)
    block["findings"] = [f.as_dict() for f in findings]
    severities = {f.severity for f in findings}
    if "high" in severities:
        structural = "REBUILD"
    elif "medium" in severities:
        structural = "KEEP WITH MINOR FIXES"
    else:
        structural = "KEEP"
    block["verdict"] = {
        "structural": structural,
        "statistical": "INSUFFICIENT EVIDENCE",
        "reason": (
            f"{len(findings)} structural finding(s); no real-market trades exist yet, "
            "so profitability is undecided"
        ),
    }
    return block


# --------------------------------------------------------------------------- #
# selectivity: how often each condition is actually true
# --------------------------------------------------------------------------- #
def condition_selectivity(spec: StrategySpec, features: pd.DataFrame) -> dict:
    """Hit rate of every entry condition, and of the whole rule, on one dataset.

    This measures how *selective* the rules are - a property of the rules - and is
    run on the deterministic simulated tape.  It says nothing about profitability.
    """
    from .rules import evaluate, evaluate_condition

    rows = []
    blocks = (
        [("all", c) for c in spec.entry.all]
        + [("any", c) for c in spec.entry.any]
        + [("none", c) for c in spec.entry.none]
    )
    for block, cond in blocks:
        missing = [n for n in condition_features(cond) if n not in features.columns]
        if missing:
            rows.append(
                {
                    "block": block,
                    "rule": cond.describe(),
                    "hit_rate": None,
                    "missing": sorted(set(missing)),
                }
            )
            continue
        series = evaluate_condition(cond, features)
        rows.append(
            {"block": block, "rule": cond.describe(), "hit_rate": round(float(series.mean()), 4)}
        )
    entries = evaluate(spec.entry, features, set())
    return {
        "bars": int(len(features)),
        "conditions": rows,
        "entry_hit_rate": round(float(entries.mean()), 6),
        "entry_signals": int(entries.sum()),
    }


def entry_signals(spec: StrategySpec, features: pd.DataFrame) -> pd.Series:
    """Boolean series of the strategy's raw entry signals on ``features``."""
    from .rules import evaluate

    return evaluate(spec.entry, features, set())


# --------------------------------------------------------------------------- #
# cross-strategy checks
# --------------------------------------------------------------------------- #
def duplicate_candidates(
    specs: list[StrategySpec],
    signals: dict[str, pd.Series] | None = None,
    threshold: float = 0.6,
    top: int = 8,
) -> list[dict]:
    """Same-side pairs ranked by how far they overlap (merge candidates).

    Two rules can read different features and still fire on the same bars, so
    feature overlap alone is not enough: when signal series are supplied the
    measured co-firing rate is reported next to it and either one crossing
    ``threshold`` marks the pair as a merge candidate.
    """
    sets = {s.id: {f for c in s.entry.conditions() for f in condition_features(c)} for s in specs}
    pairs = []
    for i, a in enumerate(specs):
        for b in specs[i + 1 :]:
            if a.side != b.side:
                continue
            fa, fb = sets[a.id], sets[b.id]
            if not fa or not fb:
                continue
            jaccard = len(fa & fb) / len(fa | fb)
            pair = {
                "a": a.id,
                "b": b.id,
                "feature_jaccard": round(jaccard, 3),
                "signal_jaccard": None,
                "shared_features": sorted(fa & fb),
            }
            sa = None if signals is None else signals.get(a.id)
            sb = None if signals is None else signals.get(b.id)
            if sa is not None and sb is not None and a.timeframe == b.timeframe:
                union = int((sa | sb).sum())
                if union:
                    pair["signal_jaccard"] = round(int((sa & sb).sum()) / union, 3)
            scores = [v for v in (pair["feature_jaccard"], pair["signal_jaccard"]) if v is not None]
            pair["merge_candidate"] = max(scores) >= threshold
            pairs.append(pair)
    pairs.sort(
        key=lambda p: -max(
            v for v in (p["feature_jaccard"], p["signal_jaccard"]) if v is not None
        )
    )
    return pairs[:top]


GLOBAL_FINDINGS = [
    Finding(
        "SINGLE_SYMBOL_UNIVERSE",
        "high",
        "every strategy is written for BTCUSDT only. A 100+ trade sample per strategy "
        "cannot be reached on one symbol in a short window, and a one-symbol result is "
        "one market's luck (brief sections 8, 12 and 27).",
    ),
    Finding(
        "NO_COOLDOWN_RULE",
        "medium",
        "no strategy defines a cooldown or a re-entry limit, so the engine may re-enter "
        "on the bar after an exit and take the same idea repeatedly in one move.",
    ),
    Finding(
        "TIME_STOP_UNVALIDATED",
        "medium",
        "every strategy closes on a bar count (16-48 bars). That is a defined rule, not "
        "a hindsight exit, but it has never been compared against holding to stop/target "
        "on real data.",
    ),
    Finding(
        "FUNDING_AND_OI_NOT_SUPPLIED",
        "medium",
        "funding and open-interest filters are declared but no dataset in this repository "
        "carries those columns, so they have never actually been exercised.",
    ),
]


def audit_all(
    specs: list[StrategySpec],
    round_trip_fraction: float = 0.0014,
    selectivity: dict[str, dict] | None = None,
    selectivity_source: str | None = None,
    signals: dict[str, pd.Series] | None = None,
) -> dict:
    """Audit every strategy and add the cross-strategy checks."""
    blocks = [
        audit_spec(
            spec,
            round_trip_fraction=round_trip_fraction,
            selectivity=(selectivity or {}).get(spec.id),
        )
        for spec in specs
    ]
    counts: dict[str, int] = {}
    for block in blocks:
        for finding in block["findings"]:
            counts[finding["code"]] = counts.get(finding["code"], 0) + 1
    verdicts: dict[str, int] = {}
    for block in blocks:
        key = block["verdict"]["structural"]
        verdicts[key] = verdicts.get(key, 0) + 1
    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "backtest_evidence": {
            "real_market_trades": 0,
            "status": "BACKTEST EXECUTION NOT AVAILABLE IN THIS ENVIRONMENT",
            "detail": (
                "Binance hosts do not resolve from this sandbox, so no real USDⓈ-M "
                "Futures history could be downloaded. Every statistical verdict is "
                "therefore INSUFFICIENT EVIDENCE by construction."
            ),
        },
        "cost_model": {
            "taker_fee_per_side": 0.0005,
            "slippage_per_side": 0.0002,
            "round_trip_fraction": round_trip_fraction,
            "atr_pct_scenarios": list(ATR_PCT_SCENARIOS),
        },
        "selectivity_source": selectivity_source,
        "strategy_count": len(blocks),
        "finding_counts": dict(sorted(counts.items())),
        "verdict_counts": dict(sorted(verdicts.items())),
        "global_findings": [f.as_dict() for f in GLOBAL_FINDINGS],
        "duplicate_candidates": duplicate_candidates(specs, signals),
        "strategies": blocks,
    }


# --------------------------------------------------------------------------- #
# markdown rendering
# --------------------------------------------------------------------------- #
def _table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def render_markdown(report: dict) -> str:
    text = [
        "# Strategy audit (computed)",
        "",
        f"> Generated by `python -m btcscalp audit` at {report['generated_utc']}. "
        "Every number below is derived from the YAML specs, so it can be regenerated "
        "and checked. Nothing here measures profitability.",
        "",
        f"**{report['backtest_evidence']['status']}** - "
        f"{report['backtest_evidence']['detail']}",
        "",
        "## 1. Structure",
        "",
    ]
    rows = []
    for s in report["strategies"]:
        c = s["conditions"]
        rows.append(
            [
                f"`{s['id']}`",
                s["side"],
                s["timeframe"],
                s["family"],
                c["mandatory"],
                c["confirmations"],
                c["vetoes"],
                c["optional"],
                "yes" if s["regime_filter"] else "**no**",
                "yes" if s["htf_confirmation"] else "no",
                "yes" if s["volume_confirmation"] else "no",
                s["verdict"]["structural"],
            ]
        )
    text.append(
        _table(
            ["id", "side", "tf", "family", "mandatory", "confirm", "veto", "optional",
             "regime filter", "HTF", "volume", "structural verdict"],
            rows,
        )
    )
    text += ["", "## 2. Risk and cost hurdle", ""]
    rows = []
    for s in report["strategies"]:
        r, hurdle = s["risk"], s["cost_hurdle"]
        cost = (
            f"{hurdle['cost_r_at_atr_pct_0.3']:.2f}R"
            if hurdle.get("known")
            else "unknown (data-dependent stop)"
        )
        rows.append(
            [
                f"`{s['id']}`",
                r["stop_type"],
                " + ".join(f"{t['r']}R×{t['portion']}" for t in r["targets"]),
                f"{r['payoff_r']:.2f}R",
                f"{r['breakeven_win_rate_pct']}%",
                f"{r['risk_pct']}%",
                f"{r['max_leverage']:g}x",
                r["time_stop_bars"],
                cost,
            ]
        )
    text.append(
        _table(
            ["id", "stop", "targets", "payoff", "break-even win%", "risk/trade",
             "max lev", "time stop", "cost at ATR 0.30%"],
            rows,
        )
    )
    text += ["", "## 3. Findings per strategy", ""]
    for s in report["strategies"]:
        text.append(f"### `{s['id']}` {s['name_en']}")
        text.append("")
        if not s["findings"]:
            text.append("- no structural finding")
        for f in s["findings"]:
            text.append(f"- **{f['severity'].upper()}** `{f['code']}` - {f['message']}")
        text.append(
            f"- verdict: structural **{s['verdict']['structural']}**, "
            f"statistical **{s['verdict']['statistical']}**"
        )
        text.append("")
    text += ["## 4. Findings that apply to the whole pack", ""]
    for f in report["global_findings"]:
        text.append(f"- **{f['severity'].upper()}** `{f['code']}` - {f['message']}")
    text += ["", "## 5. Most similar same-side strategy pairs", ""]
    text.append(
        "Feature Jaccard compares the inputs each rule reads; signal Jaccard is the "
        "measured co-firing rate on the sample tape (same-timeframe pairs only). A pair "
        "is a merge candidate when either measure reaches 0.60."
    )
    text.append("")
    if report["duplicate_candidates"]:
        text.append(
            _table(
                ["a", "b", "feature Jaccard", "signal Jaccard", "merge candidate", "shared inputs"],
                [
                    [
                        f"`{p['a']}`",
                        f"`{p['b']}`",
                        p["feature_jaccard"],
                        "n/a" if p["signal_jaccard"] is None else p["signal_jaccard"],
                        "yes" if p["merge_candidate"] else "no",
                        ", ".join(p["shared_features"]) or "-",
                    ]
                    for p in report["duplicate_candidates"]
                ],
            )
        )
        if not any(p["merge_candidate"] for p in report["duplicate_candidates"]):
            text += ["", "No pair reaches the merge threshold: the twenty setups are distinct."]
    else:
        text.append("No same-side pair could be compared.")
    text.append("")
    return "\n".join(text)
