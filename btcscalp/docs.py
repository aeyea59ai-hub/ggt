"""Render the strategy catalogue (Arabic + English) straight from the YAML specs.

Generating the documentation from the same files the backtester executes is the
only way to guarantee that what you read is exactly what was tested.
"""

from __future__ import annotations

from pathlib import Path

from .spec import Condition, RuleSet, StrategySpec

HEADER_EN = """# The 20 strategies - full catalogue

Generated from `strategies/**/*.yaml`. Whatever is written here is literally what
the backtester executes - the documentation cannot drift from the code.

**How to read a strategy**

* `entry.all` - every condition must be true on the **closed** candle.
* `entry.any` - at least one of them must be true.
* `entry.none` - a veto: if any of these is true the setup is skipped.
* The order is filled at the **open of the next candle**, never at the signal candle's close.
* `R` = the distance from entry to stop. A 2R target is twice that distance.
* `x[1]` means "the value on the previous candle".

"""

HEADER_AR = """# الاستراتيجيات العشرون - الدليل الكامل

هذا الملف مُولَّد آلياً من ملفات `strategies/**/*.yaml`، أي أن ما تقرأه هنا هو بالضبط
ما ينفّذه برنامج الاختبار، فلا يمكن أن يختلف الشرح عن الكود.

**كيف تقرأ الاستراتيجية**

* `entry.all` — كل الشروط يجب أن تتحقق على الشمعة **المغلقة**.
* `entry.any` — يكفي تحقق شرط واحد منها.
* `entry.none` — شرط مانع: إذا تحقق أي منها نتجاهل الإعداد كاملاً.
* التنفيذ يكون عند **فتح الشمعة التالية**، وليس عند إغلاق شمعة الإشارة.
* `R` = المسافة بين سعر الدخول والوقف. الهدف 2R يعني ضعف تلك المسافة.
* `x[1]` تعني «قيمة المؤشر على الشمعة السابقة».

"""

OP_AR = {
    "gt": "أكبر من",
    "gte": "أكبر من أو يساوي",
    "lt": "أصغر من",
    "lte": "أصغر من أو يساوي",
    "eq": "يساوي",
    "ne": "لا يساوي",
    "cross_up": "يقطع صعوداً",
    "cross_down": "يقطع هبوطاً",
    "between": "بين",
    "touch": "يلامسه مدى الشمعة",
    "near_atr": "قريب منه بمقدار (ATR ×)",
    "rising": "صاعد خلال آخر (شمعة)",
    "falling": "هابط خلال آخر (شمعة)",
}

FIELD_AR = {
    "side": "الاتجاه",
    "timeframe": "الفريم",
    "family": "العائلة",
    "hours": "ساعات التداول (UTC)",
    "stop": "الوقف",
    "targets": "الأهداف",
    "breakeven": "نقل الوقف للتعادل",
    "trail": "الوقف المتحرك",
    "time_stop": "الوقف الزمني",
    "leverage": "سقف الرافعة",
    "risk": "المخاطرة لكل صفقة",
}


def _describe(cond: Condition, ar: bool) -> str:
    if not ar:
        text = cond.describe()
        return f"{text}  _(optional)_" if cond.optional else text
    right = "" if cond.right is None else f" {cond.right}"
    text = f"`{cond.left}` {OP_AR[cond.op]}{right}"
    return f"{text} _(اختياري)_" if cond.optional else text


def _rules_block(rules: RuleSet, ar: bool) -> list[str]:
    lines: list[str] = []
    labels = (
        {"all": "كل ما يلي", "any": "أحد ما يلي", "none": "ولا شيء مما يلي"}
        if ar
        else {"all": "ALL of", "any": "ANY of", "none": "NONE of"}
    )
    for key in ("all", "any", "none"):
        conditions = getattr(rules, key)
        if not conditions:
            continue
        lines.append(f"- **{labels[key]}:**")
        for cond in conditions:
            note = f" — {cond.note}" if cond.note else ""
            lines.append(f"  - {_describe(cond, ar)}{note}")
    return lines


def _stop_text(spec: StrategySpec, ar: bool) -> str:
    risk = spec.risk
    side_word = ("تحت" if spec.side == "long" else "فوق") if ar else ("below" if spec.side == "long" else "above")
    if risk.stop_type == "atr":
        return (
            f"{risk.stop_atr_mult:g}×ATR {side_word} الدخول"
            if ar
            else f"{risk.stop_atr_mult:g} x ATR {side_word} entry"
        )
    if risk.stop_type == "percent":
        return (
            f"{risk.stop_percent:g}% {side_word} الدخول"
            if ar
            else f"{risk.stop_percent:g}% {side_word} entry"
        )
    if risk.stop_type == "level":
        return (
            f"{side_word} مستوى `{risk.stop_level}` بمسافة {risk.stop_buffer_atr:g}×ATR"
            if ar
            else f"{side_word} `{risk.stop_level}` by {risk.stop_buffer_atr:g} x ATR"
        )
    extreme = ("أدنى قاع" if spec.side == "long" else "أعلى قمة") if ar else (
        "lowest low" if spec.side == "long" else "highest high"
    )
    return (
        f"{extreme} لآخر {risk.stop_lookback} شمعات ± {risk.stop_buffer_atr:g}×ATR"
        if ar
        else f"{extreme} of the last {risk.stop_lookback} candles +/- {risk.stop_buffer_atr:g} x ATR"
    )


def _hours_text(spec: StrategySpec) -> str:
    hours = sorted(spec.hours_utc)
    if len(hours) == 24:
        return "24/7"
    blocks: list[str] = []
    start = previous = hours[0]
    for hour in hours[1:]:
        if hour == previous + 1:
            previous = hour
            continue
        blocks.append(f"{start:02d}-{previous + 1:02d}")
        start = previous = hour
    blocks.append(f"{start:02d}-{previous + 1:02d}")
    days = "" if len(spec.days) == 7 else " (Mon-Fri)"
    return ", ".join(blocks) + days


def render_catalogue(specs: list[StrategySpec], ar: bool) -> str:
    text = [HEADER_AR if ar else HEADER_EN]

    text.append("## " + ("الفهرس" if ar else "Index"))
    text.append("")
    headers = (
        "| # | الاسم | الاتجاه | الفريم | العائلة |"
        if ar
        else "| # | name | side | tf | family |"
    )
    text.append(headers)
    text.append("|---|---|---|---|---|")
    for spec in specs:
        name = spec.name_ar if ar else spec.name_en
        text.append(f"| `{spec.id}` | {name} | {spec.side} | {spec.timeframe} | {spec.family} |")
    text.append("")

    for spec in specs:
        risk = spec.risk
        text.append("---")
        text.append("")
        text.append(f"## {spec.id} - {spec.name_ar if ar else spec.name_en}")
        text.append("")
        text.append(("**الأساس النظري:** " if ar else "**Basis:** ") + (spec.basis_ar if ar else spec.basis))
        text.append("")

        text.append("| " + ("الحقل | القيمة" if ar else "field | value") + " |")
        text.append("|---|---|")
        rows = [
            (FIELD_AR["side"] if ar else "side", spec.side),
            (FIELD_AR["timeframe"] if ar else "timeframe", spec.timeframe),
            (FIELD_AR["family"] if ar else "family", spec.family),
            (FIELD_AR["hours"] if ar else "session (UTC)", _hours_text(spec)),
            (FIELD_AR["stop"] if ar else "stop", _stop_text(spec, ar)),
            (
                FIELD_AR["targets"] if ar else "targets",
                ", ".join(f"{t.portion:.0%} @ {t.r:g}R" for t in risk.targets),
            ),
            (
                FIELD_AR["breakeven"] if ar else "breakeven",
                f"{risk.breakeven_at_r:g}R" if risk.breakeven_at_r else ("لا" if ar else "no"),
            ),
            (
                FIELD_AR["trail"] if ar else "trailing stop",
                f"{risk.trail_atr_mult:g}×ATR "
                + (f"بعد {risk.trail_activate_r:g}R" if ar else f"after {risk.trail_activate_r:g}R")
                if risk.trail_atr_mult
                else ("لا" if ar else "no"),
            ),
            (
                FIELD_AR["time_stop"] if ar else "time stop",
                f"{risk.time_stop_bars} " + ("شمعة" if ar else "candles"),
            ),
            (FIELD_AR["leverage"] if ar else "max leverage", f"{risk.max_leverage:g}x"),
            (FIELD_AR["risk"] if ar else "risk per trade", f"{risk.risk_pct:g}%"),
        ]
        for key, value in rows:
            text.append(f"| {key} | {value} |")
        text.append("")

        text.append("**" + ("شروط الدخول" if ar else "Entry conditions") + "**")
        text.append("")
        text.extend(_rules_block(spec.entry, ar))
        text.append("")

        if not spec.exit_rules.is_empty():
            text.append("**" + ("شروط الخروج المبكر" if ar else "Early exit conditions") + "**")
            text.append("")
            text.extend(_rules_block(spec.exit_rules, ar))
            text.append("")

        steps = spec.playbook_ar if ar else spec.playbook_en
        if steps:
            text.append("**" + ("خطة التنفيذ خطوة بخطوة" if ar else "Step-by-step playbook") + "**")
            text.append("")
            for number, step in enumerate(steps, start=1):
                text.append(f"{number}. {step}")
            text.append("")

    text.append("---")
    text.append("")
    text.append(
        "> هذا العمل تعليمي وليس نصيحة مالية. التداول بالرافعة قد يفقدك رأس مالك بالكامل."
        if ar
        else "> Educational research, not financial advice. Leveraged trading can lose your entire capital."
    )
    text.append("")
    return "\n".join(text)


def build_strategy_docs(specs: list[StrategySpec], out_dir: str | Path) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for lang, ar in (("en", False), ("ar", True)):
        path = out / f"STRATEGIES_{lang.upper()}.md"
        path.write_text(render_catalogue(specs, ar), encoding="utf-8")
        paths[lang] = str(path)
    return paths
