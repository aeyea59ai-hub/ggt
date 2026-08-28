"""Command line interface: ``python -m btcscalp <command>``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from . import data as data_mod
from .engine import ExecConfig
from .features import feature_names
from .metrics import summarize
from .report import build_report
from .runner import load_dataset, run_all
from .spec import load_all


def _add_data_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--csv", help="path to a real OHLCV csv (preferred)")
    parser.add_argument(
        "--source",
        default="synthetic",
        choices=["binance", "synthetic"],
        help="where to get data when --csv is not given",
    )
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="5m", help="base timeframe of the dataset")
    parser.add_argument("--market", default="futures", choices=["spot", "futures"])
    parser.add_argument("--start", default="2026-07-15", help="dataset start (indicator warm-up)")
    parser.add_argument("--end", default="2026-08-22", help="dataset end, exclusive")
    parser.add_argument("--seed", type=int, default=20260801, help="synthetic data seed")
    parser.add_argument("--start-price", type=float, default=60000.0)


def _exec_config(args: argparse.Namespace) -> ExecConfig:
    return ExecConfig(
        initial_equity=args.equity,
        taker_fee=args.fee,
        slippage=args.slippage,
        funding_rate=args.funding,
        max_daily_loss_pct=args.max_daily_loss,
        risk_pct_override=args.risk_pct,
        leverage_override=args.leverage,
    )


def cmd_list(args: argparse.Namespace) -> int:
    specs = load_all(args.strategies)
    print(f"{len(specs)} strategies in {args.strategies}\n")
    for spec in specs:
        print(f"{spec.id:4} {spec.side:5} {spec.timeframe:6} {spec.family:20} {spec.name_en}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    from .rules import MissingFeatureError, evaluate

    specs = load_all(args.strategies)
    dataset = load_dataset(source="synthetic", start="2026-01-01", end="2026-02-01")
    from .runner import build_feature_cache, normalise_timeframe

    cache = build_feature_cache(dataset.frame, [s.timeframe for s in specs])
    failures = 0
    for spec in specs:
        features = cache[normalise_timeframe(spec.timeframe)]
        try:
            skipped: set[str] = set()
            entries = evaluate(spec.entry, features, skipped)
            evaluate(spec.exit_rules, features, skipped)
            if spec.risk.stop_type == "level" and spec.risk.stop_level not in features.columns:
                raise MissingFeatureError(spec.risk.stop_level)
            note = f" (optional filters inactive: {sorted(skipped)})" if skipped else ""
            print(f"OK   {spec.id}  {int(entries.sum()):5} signals on the sample month{note}")
        except (MissingFeatureError, ValueError, KeyError) as exc:
            failures += 1
            print(f"FAIL {spec.id}: {exc}")
    print(f"\n{len(specs) - failures}/{len(specs)} strategies valid")
    return 1 if failures else 0


def cmd_docs(args: argparse.Namespace) -> int:
    from .docs import build_strategy_docs

    specs = load_all(args.strategies)
    paths = build_strategy_docs(specs, args.out)
    for lang, path in paths.items():
        print(f"{lang}: {path}")
    return 0


def cmd_features(_: argparse.Namespace) -> int:
    names = feature_names()
    print(f"{len(names)} features available to strategy rules:\n")
    for i in range(0, len(names), 4):
        print("  " + "".join(f"{n:<24}" for n in names[i : i + 4]))
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    frame = data_mod.fetch_binance(
        args.symbol, args.interval, args.start, args.end, market=args.market
    )
    path = data_mod.save_csv(frame, args.out)
    print(f"saved {len(frame)} bars to {path}")
    print(data_mod.describe(frame))
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    specs = load_all(args.strategies)
    dataset = load_dataset(
        csv=args.csv,
        source=args.source,
        symbol=args.symbol,
        interval=args.interval,
        start=args.start,
        end=args.end,
        market=args.market,
        seed=args.seed,
        start_price=args.start_price,
    )
    config = _exec_config(args)
    trade_start = args.trade_start or args.start
    results = run_all(specs, dataset, config=config, trade_start=trade_start)

    if dataset.is_simulated:
        print("!! SIMULATED DATA - results validate the engine, not real August performance !!\n")

    rows = sorted(
        (summarize(r, config.initial_equity) for r in results),
        key=lambda s: s["net_pnl"],
        reverse=True,
    )
    print(f"{'strategy':10}{'side':7}{'trades':>7}{'win%':>8}{'avgR':>7}{'net':>10}{'maxDD%':>9}")
    for row in rows:
        print(
            f"{row['strategy']:10}{row['side']:7}{row['trades']:>7}{row['win_rate']:>8.1f}"
            f"{row['avg_r']:>7.2f}{row['net_pnl']:>10.2f}{row['max_dd_pct']:>9.2f}"
        )

    paths = build_report(
        specs,
        results,
        dataset,
        config,
        out_dir=args.out,
        label=args.label,
        trade_start=str(trade_start),
        trade_end=str(args.end),
    )
    print("\nwritten:")
    for name, path in paths.items():
        print(f"  {name:10} {path}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    import json

    from .audit import audit_all, condition_selectivity, entry_signals, render_markdown
    from .runner import build_feature_cache, normalise_timeframe

    specs = load_all(args.strategies)
    dataset = load_dataset(
        csv=args.csv, source=args.source, symbol=args.symbol, interval=args.interval,
        start=args.start, end=args.end, market=args.market, seed=args.seed,
    )
    cache = build_feature_cache(dataset.frame, [s.timeframe for s in specs])
    selectivity = {
        spec.id: condition_selectivity(spec, cache[normalise_timeframe(spec.timeframe)])
        for spec in specs
    }
    signals = {
        spec.id: entry_signals(spec, cache[normalise_timeframe(spec.timeframe)]) for spec in specs
    }
    source = (
        f"{dataset.provenance.get('source')} {dataset.provenance.get('symbol')} "
        f"{dataset.provenance.get('interval')} "
        f"{dataset.provenance.get('start')} -> {dataset.provenance.get('end')}"
        " (selectivity only: how often each rule is true, never profitability)"
    )
    report = audit_all(
        specs,
        round_trip_fraction=2 * (args.fee + args.slippage),
        selectivity=selectivity,
        selectivity_source=source,
        signals=signals,
    )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "strategy_audit.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), "utf-8"
    )
    (out / "strategy_audit.md").write_text(render_markdown(report), "utf-8")

    print(report["backtest_evidence"]["status"])
    print(f"\n{report['strategy_count']} strategies audited\n")
    print(f"{'strategy':10}{'findings':>9}  structural verdict")
    for block in report["strategies"]:
        print(f"{block['id']:10}{len(block['findings']):>9}  {block['verdict']['structural']}")
    print("\nfinding counts:")
    for code, count in report["finding_counts"].items():
        print(f"  {code:32} {count}")
    print("\nwritten:")
    print(f"  json  {out / 'strategy_audit.json'}")
    print(f"  md    {out / 'strategy_audit.md'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="btcscalp", description="BTC intraday strategy backtester"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    listing = sub.add_parser("list", help="list the strategy files")
    listing.add_argument("--strategies", default="strategies")
    listing.set_defaults(func=cmd_list)

    validate = sub.add_parser("validate", help="check every rule against the feature set")
    validate.add_argument("--strategies", default="strategies")
    validate.set_defaults(func=cmd_validate)

    docs = sub.add_parser("docs", help="regenerate the strategy catalogue from the yaml specs")
    docs.add_argument("--strategies", default="strategies")
    docs.add_argument("--out", default="docs")
    docs.set_defaults(func=cmd_docs)

    features = sub.add_parser("features", help="print every feature name a rule may use")
    features.set_defaults(func=cmd_features)

    fetch = sub.add_parser("fetch", help="download real klines into a csv")
    _add_data_args(fetch)
    fetch.add_argument("--out", default="data/BTCUSDT-5m.csv")
    fetch.set_defaults(func=cmd_fetch)

    backtest = sub.add_parser("backtest", help="run every strategy and write the report")
    _add_data_args(backtest)
    backtest.add_argument("--strategies", default="strategies")
    backtest.add_argument("--trade-start", help="first timestamp allowed to open a trade")
    backtest.add_argument("--equity", type=float, default=1000.0)
    backtest.add_argument("--fee", type=float, default=0.0005)
    backtest.add_argument("--slippage", type=float, default=0.0002)
    backtest.add_argument("--funding", type=float, default=0.0001)
    backtest.add_argument("--max-daily-loss", type=float, default=6.0)
    backtest.add_argument("--risk-pct", type=float, help="override every strategy's risk %%")
    backtest.add_argument("--leverage", type=float, help="override every leverage cap")
    backtest.add_argument("--out", default="reports/august-2026")
    backtest.add_argument("--label", default="august-2026")
    backtest.set_defaults(func=cmd_backtest)

    audit = sub.add_parser(
        "audit", help="audit every strategy spec (structure, risk, cost, selectivity)"
    )
    _add_data_args(audit)
    audit.add_argument("--strategies", default="strategies")
    audit.add_argument("--fee", type=float, default=0.0005)
    audit.add_argument("--slippage", type=float, default=0.0002)
    audit.add_argument("--out", default="reports/audit")
    audit.set_defaults(func=cmd_audit, start="2026-01-01", end="2026-03-01")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    pd.set_option("display.width", 140)
    if getattr(args, "csv", None) and not Path(args.csv).exists():
        print(f"csv not found: {args.csv}", file=sys.stderr)
        return 2
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
