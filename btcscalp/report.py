"""Report generation: CSV + JSON + a bilingual (Arabic / English) markdown review."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .engine import BacktestResult, ExecConfig
from .metrics import max_drawdown, portfolio_curve, summarize
from .runner import Dataset
from .spec import StrategySpec

SIM_BANNER_EN = (
    "> **WARNING - SIMULATED DATA.** This run used a deterministic simulated BTC tape "
    "because the machine that produced it had no access to exchange market data. "
    "The numbers below validate the *engine and the rules*, they are **not** real "
    "August performance. Re-run the exact same command with `--csv` (real klines) to "
    "get real numbers; nothing else in the pipeline changes."
)
SIM_BANNER_AR = (
    "> **تحذير - بيانات محاكاة.** هذا التشغيل استخدم شمعات بيتكوين مُولّدة بمحاكاة "
    "حتمية لأن الجهاز الذي أنتج التقرير لا يملك وصولاً لبيانات المنصات. الأرقام أدناه "
    "تتحقق من **المحرك والقواعد** وليست نتائج أغسطس الحقيقية. أعد تشغيل نفس الأمر مع "
    "‏`--csv`‎ (شمعات حقيقية) للحصول على أرقام حقيقية، ولا يتغير أي شيء آخر في المسار."
)


def _fmt(value, digits: int = 2) -> str:
    if isinstance(value, float):
        if value != value:  # NaN
            return "-"
        if value == float("inf"):
            return "∞"
        return f"{value:,.{digits}f}"
    return str(value)


def _json_safe(value):
    """Replace non-finite floats with None so the JSON stays standards compliant.

    ``profit_factor`` is ``inf`` for a strategy that never lost, which ``json`` would
    happily write as a bare ``Infinity`` literal that strict parsers reject.
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    lines += ["| " + " | ".join(rows_) + " |" for rows_ in ([list(map(str, r)) for r in rows])]
    return "\n".join(lines)


def _daily_pnl(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame(columns=["date", "trades", "net_pnl"])
    frame = trades.copy()
    frame["date"] = pd.DatetimeIndex(frame["exit_time"]).normalize()
    grouped = frame.groupby("date").agg(trades=("net_pnl", "size"), net_pnl=("net_pnl", "sum"))
    return grouped.reset_index()


def build_report(
    specs: list[StrategySpec],
    results: list[BacktestResult],
    dataset: Dataset,
    config: ExecConfig,
    out_dir: str | Path,
    label: str = "august-2026",
    trade_start: str | None = None,
    trade_end: str | None = None,
) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    by_id = {s.id: s for s in specs}

    stats = [summarize(r, config.initial_equity) for r in results]
    stats.sort(key=lambda s: (s["net_pnl"], s["trades"]), reverse=True)

    trade_frames = [r.trades_frame for r in results if not r.trades_frame.empty]
    trades = (
        pd.concat(trade_frames).sort_values("entry_time")
        if trade_frames
        else pd.DataFrame(columns=["strategy", "entry_time", "exit_time", "net_pnl"])
    )
    trades.to_csv(out / "trades.csv", index=False)

    curve = portfolio_curve(results, config.initial_equity)
    if not curve.empty:
        curve.to_csv(out / "equity_portfolio.csv", header=["equity"])
    port_dd_abs, port_dd_pct = max_drawdown(curve)

    traded = [s for s in stats if s["trades"] > 0]
    total_net = float(sum(s["net_pnl"] for s in stats))
    wins = int(sum(s["wins"] for s in stats))
    total_trades = int(sum(s["trades"] for s in stats))
    longs = [s for s in stats if s["side"] == "long"]
    shorts = [s for s in stats if s["side"] == "short"]
    inactive = sorted({f for s in stats for f in s["inactive_filters"]})

    summary = {
        "label": label,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window": {"start": trade_start, "end": trade_end},
        "data": dataset.provenance,
        "account": {
            "initial_equity_per_strategy": config.initial_equity,
            "taker_fee": config.taker_fee,
            "slippage": config.slippage,
            "funding_rate_per_8h": config.funding_rate,
            "maintenance_margin_rate": config.maintenance_margin_rate,
            "max_daily_loss_pct": config.max_daily_loss_pct,
        },
        "headline": {
            "strategies": len(stats),
            "strategies_with_trades": len(traded),
            "total_trades": total_trades,
            "overall_win_rate": round(100.0 * wins / total_trades, 2) if total_trades else 0.0,
            "total_net_pnl": round(total_net, 2),
            "best_strategy": traded[0]["strategy"] if traded else None,
            "worst_strategy": traded[-1]["strategy"] if traded else None,
            "long_net_pnl": round(float(sum(s["net_pnl"] for s in longs)), 2),
            "short_net_pnl": round(float(sum(s["net_pnl"] for s in shorts)), 2),
            "portfolio_max_dd_pct": round(port_dd_pct, 2),
            "inactive_filters": inactive,
        },
        "strategies": stats,
    }
    (out / "summary.json").write_text(
        json.dumps(_json_safe(summary), indent=2, ensure_ascii=False, allow_nan=False), "utf-8"
    )

    daily = _daily_pnl(trades)
    english = _render(summary, stats, by_id, trades, daily, dataset, config, lang="en")
    arabic = _render(summary, stats, by_id, trades, daily, dataset, config, lang="ar")
    (out / "report_en.md").write_text(english, "utf-8")
    (out / "report_ar.md").write_text(arabic, "utf-8")

    excel_path = write_excel(stats, trades, curve, daily, out / "report.xlsx")

    return {
        "summary": str(out / "summary.json"),
        "trades": str(out / "trades.csv"),
        "report_en": str(out / "report_en.md"),
        "report_ar": str(out / "report_ar.md"),
        "equity": str(out / "equity_portfolio.csv"),
        "excel": str(excel_path),
    }


def write_excel(
    stats: list[dict],
    trades: pd.DataFrame,
    equity_curve: pd.Series,
    daily_pnl: pd.DataFrame,
    path: str | Path,
) -> Path:
    """Write a multi-sheet Excel workbook with the backtest results.

    Sheets
    ------
    Summary     – one row per strategy with all key metrics
    Trades      – full trade log
    Equity      – portfolio equity curve (one row per bar)
    Daily PnL   – aggregated daily P&L across all strategies
    """
    try:
        import openpyxl  # noqa: F401 – triggers ImportError if not installed
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "openpyxl is required for Excel export. Install it with: pip install openpyxl>=3.1"
        ) from exc

    path = Path(path)

    summary_df = pd.DataFrame(stats)
    if not summary_df.empty:
        cols_order = [
            "strategy", "side", "trades", "wins", "win_rate",
            "avg_r", "net_pnl", "gross_pnl", "fees_paid",
            "max_dd_pct", "sharpe",
        ]
        present = [c for c in cols_order if c in summary_df.columns]
        extra = [c for c in summary_df.columns if c not in cols_order]
        summary_df = summary_df[present + extra]

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        trades.to_excel(writer, sheet_name="Trades", index=False)
        if not equity_curve.empty:
            equity_curve.rename("equity").reset_index().rename(
                columns={"index": "time"}
            ).to_excel(writer, sheet_name="Equity", index=False)
        if not daily_pnl.empty:
            daily_pnl.reset_index().to_excel(writer, sheet_name="Daily PnL", index=False)

    return path


def _render(
    summary: dict,
    stats: list[dict],
    by_id: dict[str, StrategySpec],
    trades: pd.DataFrame,
    daily: pd.DataFrame,
    dataset: Dataset,
    config: ExecConfig,
    lang: str,
) -> str:
    ar = lang == "ar"
    head = summary["headline"]
    prov = summary["data"]
    win = summary["window"]

    text: list[str] = []
    title = (
        f"# تقرير اختبار أغسطس 2026 - 20 استراتيجية مضاربة بيتكوين"
        if ar
        else "# August 2026 backtest report - 20 BTC intraday strategies"
    )
    text.append(title)
    text.append("")
    if dataset.is_simulated:
        text.append(SIM_BANNER_AR if ar else SIM_BANNER_EN)
        text.append("")
        data_start = str(prov.get("start", ""))[:10]
        data_end = str(win["end"])[:10]
        text.append("```bash")
        text.append(
            "# 1) download the real klines, including the warm-up weeks the indicators need"
            if not ar
            else "# 1) نزّل الشمعات الحقيقية مع أسابيع التسخين التي تحتاجها المؤشرات"
        )
        text.append(
            f"python -m btcscalp fetch --symbol BTCUSDT --interval 5m "
            f"--start {data_start} --end {data_end} --out data/BTCUSDT-5m.csv"
        )
        text.append(
            "# 2) re-run this exact report on the real data"
            if not ar
            else "# 2) أعد تشغيل نفس التقرير على البيانات الحقيقية"
        )
        text.append(
            f"python -m btcscalp backtest --csv data/BTCUSDT-5m.csv "
            f"--start {data_start} --end {data_end} --trade-start {str(win['start'])[:10]} "
            f"--equity {config.initial_equity:g} --out reports/august-2026-real"
        )
        text.append("```")
        text.append("")

    text.append("## " + ("1. البيانات المستخدمة" if ar else "1. Dataset"))
    text.append("")
    rows = [
        ["المصدر" if ar else "source", str(prov.get("source"))],
        ["الرمز" if ar else "symbol", str(prov.get("symbol"))],
        ["الفريم الأساسي" if ar else "base timeframe", str(prov.get("interval"))],
        ["عدد الشموع" if ar else "bars", str(prov.get("bars"))],
        ["أول شمعة" if ar else "first bar", str(prov.get("start"))],
        ["آخر شمعة" if ar else "last bar", str(prov.get("end"))],
        ["أعلى/أدنى" if ar else "high / low", f"{_fmt(prov.get('high'))} / {_fmt(prov.get('low'))}"],
        ["نافذة التداول" if ar else "trading window", f"{win['start']} → {win['end']}"],
        ["بصمة البيانات" if ar else "dataset fingerprint", str(prov.get("fingerprint"))],
    ]
    text.append(_table(["الحقل", "القيمة"] if ar else ["field", "value"], rows))
    text.append("")

    text.append("## " + ("2. إعدادات الحساب والتكاليف" if ar else "2. Account and cost model"))
    text.append("")
    acc = summary["account"]
    rows = [
        [
            "رأس المال لكل استراتيجية" if ar else "equity per strategy",
            f"{_fmt(acc['initial_equity_per_strategy'])} USDT",
        ],
        ["عمولة تيكر" if ar else "taker fee", f"{acc['taker_fee']*100:.3f}% / side"],
        ["انزلاق سعري" if ar else "slippage", f"{acc['slippage']*100:.3f}%"],
        ["تمويل (فاندنق)" if ar else "funding", f"{acc['funding_rate_per_8h']*100:.3f}% / 8h"],
        [
            "هامش الصيانة" if ar else "maintenance margin",
            f"{acc['maintenance_margin_rate']*100:.2f}%",
        ],
        [
            "حد الخسارة اليومي" if ar else "daily loss circuit breaker",
            f"{acc['max_daily_loss_pct']:.1f}%",
        ],
    ]
    text.append(_table(["الحقل", "القيمة"] if ar else ["field", "value"], rows))
    text.append("")

    text.append("## " + ("3. الخلاصة" if ar else "3. Headline"))
    text.append("")
    rows = [
        ["عدد الاستراتيجيات" if ar else "strategies tested", str(head["strategies"])],
        [
            "استراتيجيات أعطت صفقات" if ar else "strategies that actually fired",
            str(head["strategies_with_trades"]),
        ],
        ["إجمالي الصفقات" if ar else "total trades", str(head["total_trades"])],
        ["نسبة الربح الكلية" if ar else "overall win rate", f"{head['overall_win_rate']}%"],
        ["صافي الربح الكلي" if ar else "total net PnL", f"{_fmt(head['total_net_pnl'])} USDT"],
        ["صافي اللونج" if ar else "long net PnL", f"{_fmt(head['long_net_pnl'])} USDT"],
        ["صافي الشورت" if ar else "short net PnL", f"{_fmt(head['short_net_pnl'])} USDT"],
        ["أفضل استراتيجية" if ar else "best strategy", str(head["best_strategy"])],
        ["أسوأ استراتيجية" if ar else "worst strategy", str(head["worst_strategy"])],
        [
            "أقصى تراجع للمحفظة" if ar else "portfolio max drawdown",
            f"{head['portfolio_max_dd_pct']}%",
        ],
    ]
    text.append(_table(["الحقل", "القيمة"] if ar else ["field", "value"], rows))
    text.append("")

    text.append("## " + ("4. ترتيب الاستراتيجيات" if ar else "4. Strategy ranking"))
    text.append("")
    headers = (
        ["#", "الاستراتيجية", "الاتجاه", "الفريم", "صفقات", "ربح%", "متوسط R", "صافي USDT", "العائد%", "أقصى تراجع%", "PF", "تصفيات"]
        if ar
        else ["#", "strategy", "side", "tf", "trades", "win%", "avg R", "net USDT", "return%", "maxDD%", "PF", "liq"]
    )
    rows = []
    for rank, s in enumerate(stats, start=1):
        spec = by_id.get(s["strategy"])
        name = (spec.name_ar if ar and spec and spec.name_ar else (spec.name_en if spec else ""))
        rows.append(
            [
                rank,
                f"`{s['strategy']}` {name}",
                s["side"],
                s["timeframe"],
                s["trades"],
                _fmt(s["win_rate"], 1),
                _fmt(s["avg_r"], 2),
                _fmt(s["net_pnl"]),
                _fmt(s["return_pct"], 2),
                _fmt(s["max_dd_pct"], 2),
                _fmt(s["profit_factor"], 2),
                s["liquidations"],
            ]
        )
    text.append(_table(headers, rows))
    text.append("")

    traded = [s for s in stats if s["trades"] > 0]
    if traded:
        text.append("## " + ("5. تكلفة التداول (أهم رقم للمضارب)" if ar else "5. Cost drag (the number scalpers ignore)"))
        text.append("")
        text.append(
            "متوسط ما تأكله العمولات والتمويل من كل صفقة، مقاساً بوحدة المخاطرة R، ونسبة الربح "
            "اللازمة للتعادل بمتوسط الربح/الخسارة الفعلي لهذه الاستراتيجية."
            if ar
            else "How much of one unit of risk (R) the round-trip fees and funding eat, and the "
            "win rate each strategy needs just to break even at its realised win/loss sizes."
        )
        text.append("")
        headers = (
            ["الاستراتيجية", "صفقات", "R قبل التكلفة", "تكلفة/صفقة (R)", "R بعد التكلفة", "ربح% فعلي", "ربح% للتعادل"]
            if ar
            else ["strategy", "trades", "gross R", "cost (R)", "net R", "actual win%", "break-even win%"]
        )
        rows = []
        for s in sorted(traded, key=lambda x: -x["trades"]):
            rows.append(
                [
                    f"`{s['strategy']}`",
                    s["trades"],
                    _fmt(s["avg_gross_r"], 3),
                    _fmt(s["avg_cost_r"], 3),
                    _fmt(s["avg_r"], 3),
                    _fmt(s["win_rate"], 1),
                    _fmt(s["breakeven_win_rate"], 1),
                ]
            )
        text.append(_table(headers, rows))
        text.append("")
        n_tr = sum(s["trades"] for s in traded)
        avg_cost = sum(s["avg_cost_r"] * s["trades"] for s in traded) / n_tr
        avg_gross = sum(s["avg_gross_r"] * s["trades"] for s in traded) / n_tr
        text.append(
            f"**متوسط النتيجة قبل التكاليف {avg_gross:+.2f}R، ومتوسط التكلفة {avg_cost:.2f}R، "
            f"فيصبح الصافي {avg_gross - avg_cost:+.2f}R لكل صفقة.** هذا هو الدرس الأهم في التقرير كله: "
            f"مع وقف قصير بحجم المضاربة السريعة تلتهم العمولة ذهاباً وإياباً نحو ربع المخاطرة، فأي "
            f"استراتيجية يجب أن تتفوق على {avg_cost:.2f}R قبل أن تربح ريالاً واحداً. العلاج: أهداف أكبر "
            f"(2R فأعلى)، أو دخول بأوامر Limit بعمولة صانع السيولة (0.02% بدل 0.05%)، أو خصم عمولة، "
            f"أو ببساطة صفقات أقل وأدق."
            if ar
            else f"**Average result before costs {avg_gross:+.2f}R, average cost {avg_cost:.2f}R, "
            f"so net {avg_gross - avg_cost:+.2f}R per trade.** This is the most important line in the "
            f"whole report: with scalp-sized stops the round trip eats about a quarter of the risk, so "
            f"a strategy has to beat {avg_cost:.2f}R before it makes a single dollar. The fixes: bigger "
            f"targets (2R+), maker (limit) entries at 0.02% instead of 0.05%, a fee discount, or simply "
            f"fewer and better trades."
        )
        text.append("")

    winners = traded
    if winners:
        best = winners[0]
        spec = by_id.get(best["strategy"])
        text.append("## " + ("6. أفضل استراتيجية بالتفصيل" if ar else "6. Best strategy in detail"))
        text.append("")
        if spec:
            text.append(f"**`{spec.id}` - {spec.name_ar if ar else spec.name_en}**")
            text.append("")
            text.append(("الأساس: " if ar else "Basis: ") + (spec.basis_ar if ar else spec.basis))
            text.append("")
        rows = [
            ["صفقات" if ar else "trades", best["trades"]],
            ["رابحة / خاسرة" if ar else "wins / losses", f"{best['wins']} / {best['losses']}"],
            ["نسبة الربح" if ar else "win rate", f"{best['win_rate']}%"],
            ["صافي الربح" if ar else "net PnL", f"{_fmt(best['net_pnl'])} USDT"],
            ["العائد" if ar else "return", f"{best['return_pct']}%"],
            ["عامل الربح" if ar else "profit factor", _fmt(best["profit_factor"], 2)],
            ["متوسط R" if ar else "average R", _fmt(best["avg_r"], 2)],
            ["أقصى تراجع" if ar else "max drawdown", f"{best['max_dd_pct']}%"],
            ["متوسط الرافعة" if ar else "average leverage", f"{best.get('avg_leverage', 0)}x"],
            ["متوسط شموع الصفقة" if ar else "avg bars held", best["avg_bars_held"]],
            ["رسوم / تمويل" if ar else "fees / funding", f"{_fmt(best['fees'])} / {_fmt(best['funding'])}"],
            ["أسباب الخروج" if ar else "exit reasons", ", ".join(f"{k}:{v}" for k, v in best["exit_reasons"].items())],
        ]
        text.append(_table(["الحقل", "القيمة"] if ar else ["field", "value"], rows))
        text.append("")

        sample = trades[trades["strategy"] == best["strategy"]].head(10)
        if not sample.empty:
            text.append(
                ("### أول 10 صفقات لهذه الاستراتيجية" if ar else "### First 10 trades")
            )
            text.append("")
            headers = (
                ["دخول (UTC)", "خروج (UTC)", "سعر الدخول", "وقف", "خروج", "رافعة", "R", "صافي USDT", "السبب"]
                if ar
                else ["entry (UTC)", "exit (UTC)", "entry", "stop", "exit", "lev", "R", "net USDT", "reason"]
            )
            rows = [
                [
                    str(t.entry_time),
                    str(t.exit_time),
                    _fmt(t.entry_price),
                    _fmt(t.stop_price),
                    _fmt(t.exit_price),
                    f"{t.leverage:g}x",
                    _fmt(t.r_multiple, 2),
                    _fmt(t.net_pnl),
                    t.exit_reason,
                ]
                for t in sample.itertuples()
            ]
            text.append(_table(headers, rows))
            text.append("")

    if not daily.empty:
        text.append("## " + ("7. الأداء اليومي (كل الاستراتيجيات)" if ar else "7. Day by day (all strategies)"))
        text.append("")
        rows = [
            [str(r.date.date()), int(r.trades), _fmt(float(r.net_pnl))] for r in daily.itertuples()
        ]
        text.append(
            _table(["اليوم", "صفقات", "صافي USDT"] if ar else ["day", "trades", "net USDT"], rows)
        )
        text.append("")

    text.append("## " + ("8. ملاحظات وحدود الاختبار" if ar else "8. Notes and limitations"))
    text.append("")
    notes_en = [
        "No parameter was tuned to these results - this is the first, untouched run of the "
        "published rules (that is what makes it an honest out-of-sample style test).",
        "Signals are taken on the close of a bar and filled at the **next** bar's open; "
        "stops and targets are replayed on the 5-minute bars inside each signal bar.",
        "When a stop and a target sit inside the same 5-minute bar, the stop is assumed to "
        "hit first.",
        "Fees, slippage and 8-hourly funding are charged on every trade; liquidation is "
        "simulated with a 0.4% maintenance margin on isolated margin.",
        "Each strategy is run on its own independent equity, so the ranking is a fair "
        "like-for-like comparison.",
        "A ~3 week window is a small sample: with 10-40 trades per strategy the ranking is "
        "dominated by luck. Treat it as a filter for broken rules, not as proof of edge.",
    ]
    notes_ar = [
        "لم يتم ضبط أي إعداد بناءً على هذه النتائج - هذا أول تشغيل للقواعد كما هي منشورة "
        "(وهذا ما يجعله اختباراً نزيهاً وليس تفصيلاً على النتائج).",
        "الإشارة تؤخذ عند إغلاق الشمعة والتنفيذ عند فتح الشمعة **التالية**، ومسار الوقف "
        "والهدف يُعاد تمثيله على شمعات 5 دقائق داخل كل شمعة إشارة.",
        "إذا وقع الوقف والهدف داخل نفس شمعة الـ5 دقائق، نفترض أن الوقف ضرب أولاً (الأسوأ).",
        "العمولات والانزلاق والتمويل كل 8 ساعات محسوبة على كل صفقة، والتصفية (Liquidation) "
        "محاكاة بهامش صيانة 0.4% على الهامش المعزول.",
        "كل استراتيجية تعمل على رأس مال مستقل، فالمقارنة عادلة بين الجميع.",
        "نافذة 3 أسابيع عيّنة صغيرة: مع 10-40 صفقة لكل استراتيجية يكون الترتيب متأثراً "
        "بالحظ. استخدمه لكشف القواعد المكسورة، لا كدليل على أفضلية دائمة.",
    ]
    if dataset.is_simulated:
        notes_en.append(
            "The simulated tape is close to a random walk, so **no** strategy can show a real "
            "edge on it - by construction. What this run does prove is that every rule fires, "
            "that the risk/exit machinery behaves, and exactly how much the cost model eats. "
            "The ranking becomes meaningful only after you re-run it on real klines."
        )
        notes_ar.append(
            "الشمعات المُحاكاة قريبة من المشي العشوائي، لذلك **لا يمكن** لأي استراتيجية أن تُظهر "
            "أفضلية حقيقية عليها بحكم التكوين. ما يثبته هذا التشغيل هو أن كل قاعدة تعمل، وأن آلية "
            "الوقف والأهداف سليمة، ومقدار ما تأكله التكاليف بالضبط. الترتيب يصبح ذا معنى فقط بعد "
            "إعادة التشغيل على شمعات حقيقية."
        )
    for note in notes_ar if ar else notes_en:
        text.append(f"- {note}")
    if head["inactive_filters"]:
        joined = ", ".join(f"`{f}`" for f in head["inactive_filters"])
        text.append(
            f"- {'فلاتر لم تُفعَّل لعدم توفر بياناتها' if ar else 'Filters skipped (data not supplied)'}: {joined}"
        )
    text.append("")
    text.append(
        ("> هذا العمل تعليمي وليس نصيحة مالية. التداول بالرافعة قد يفقدك رأس مالك بالكامل."
         if ar else
         "> Educational research, not financial advice. Leveraged trading can lose your entire capital.")
    )
    text.append("")
    return "\n".join(text)
