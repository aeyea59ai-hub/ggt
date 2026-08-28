# ggt — 20 استراتيجية مضاربة يومية على البيتكوين + محرك اختبار

> **20 strategies (10 long / 10 short) for BTC intraday trading, with a reproducible
> backtest engine, leverage/fee/funding/liquidation modelling, and a bilingual report.**

[العربية](#بالعربية) · [English](#in-english)

---

## بالعربية

### ما الذي في هذا المستودع؟

| المجلد | المحتوى |
|---|---|
| `strategies/long/` | 10 استراتيجيات **لونج** (L01–L10) بصيغة YAML قابلة للقراءة آلياً |
| `strategies/short/` | 10 استراتيجيات **شورت** (S01–S10) — نفس المنطق معكوساً |
| `btcscalp/` | محرك المؤشرات والخصائص والتنفيذ والتقارير (بايثون، بدون تبعيات ثقيلة) |
| `docs/STRATEGIES_AR.md` | **كتالوج الاستراتيجيات**: متى تدخل، بأي سعر، متى تخرج — مولَّد من نفس ملفات YAML |
| `docs/CRYPTO_EDGE_AR.md` | ما يختلف في العملات الرقمية عن الأسهم/الفوركس، وأشياء لم تنتبه لها |
| `docs/RISK_AR.md` | إدارة رأس المال الصغير مع الرافعة — أرقام حقيقية لا شعارات |
| `reports/august-2026/` | **اختبار أغسطس 2026 قبل أي تعديل** على الاستراتيجيات |
| `FINAL_STRATEGY_AUDIT.md` | **التدقيق النهائي**: أخطاء كل استراتيجية، خطة التصحيح، وخطة الاختبار الحقيقية |
| `reports/audit/` | تدقيق محسوب آلياً لكل استراتيجية (بنية، مخاطر، تكلفة، انتقائية القواعد) |
| `tests/` | 72 اختباراً تتحقق من صحة الحسابات وعدم النظر للمستقبل |

### ابدأ من هنا

1. **`docs/STRATEGIES_AR.md`** — الاستراتيجيات العشرون بشكل «إذا صار كذا، ادخل، اخرج كذا».
2. **`FINAL_STRATEGY_AUDIT.md`** — **اقرأه قبل أي شيء آخر**: لا توجد نتائج حقيقية بعد، وهذه هي الأخطاء.
3. **`reports/august-2026/report_ar.md`** — نتيجة الاختبار كما طلبت، **قبل** أي تحسين.
4. **`docs/RISK_AR.md`** — قبل أن ترفع الرافعة.
5. **`docs/CRYPTO_EDGE_AR.md`** — التكاليف والتمويل والتصفية والجلسات.

### التشغيل

```bash
pip install -r requirements.txt

python -m btcscalp list          # عرض الاستراتيجيات العشرين
python -m btcscalp validate      # التحقق من أن كل قاعدة تشير لخاصية موجودة
python -m btcscalp audit         # تدقيق العشرين: بنية، مخاطر، تكلفة، انتقائية
python -m btcscalp docs          # إعادة توليد كتالوج الاستراتيجيات
python -m pytest tests/ -q       # 72 اختباراً
```

### ⚠️ تنبيه مهم عن بيانات التقرير

منصات العملات الرقمية **محجوبة داخل بيئة التشغيل هذه**، لذلك تقرير أغسطس مبني على
**شمعات محاكاة (Random Walk) وليس تاريخ بيتكوين الحقيقي**. الأرقام تُظهر سلوك المحرك
والاستراتيجيات، لا ربحيتها الحقيقية. لإعادة التشغيل على بيانات حقيقية من جهازك:

```bash
python -m btcscalp fetch --symbol BTCUSDT --interval 5m \
  --start 2026-07-15 --end 2026-08-22 --out data/btc_5m.csv

python -m btcscalp backtest --csv data/btc_5m.csv \
  --trade-start 2026-08-01 --equity 1000 --out reports/august-2026-real
```

**لم تُختبر أي استراتيجية هنا على بيانات سوق حقيقية، ولا واحدة جاهزة لرأس مال حقيقي.**
اقرأ [`FINAL_STRATEGY_AUDIT.md`](FINAL_STRATEGY_AUDIT.md) أولاً: يسرد أخطاء كل مجموعة قواعد من
العشرين، والتصحيحات المطلوبة، والأوامر الدقيقة لتشغيل الاختبار الحقيقي على عقود Binance الآجلة.

### خلاصة اختبار أغسطس (بيانات محاكاة، بدون تعديل)

| المؤشر | القيمة |
|---|---|
| استراتيجيات أطلقت إشارات | **16 من 20** |
| عدد الصفقات | 121 |
| نسبة الربح الإجمالية | 41.32% |
| **الأفضل** | **L03** (اختراق مع الاتجاه) +40.80 USDT = **+4.08%**، 4 صفقات، 75% ربح |
| الأسوأ | S04 (صيد أوقاف قمة الأمس) -202.69 USDT، 14 صفقة |
| متوسط R قبل التكاليف | **-0.06R** ≈ صفر |
| متوسط تكلفة الصفقة | **0.25R** |
| متوسط R بعد التكاليف | -0.32R |

**أهم استنتاج:** على سوق شبه عشوائي، التوقع قبل التكاليف يساوي صفراً تقريباً — والخسارة
كلها **عمولات وانزلاق وتمويل**. أي استراتيجية مضاربة يجب أن تتفوق على 0.25R لكل صفقة
قبل أن تربح ريالاً واحداً. هذا هو السبب الأول لخسارة المضاربين اليوميين، وليس «سوء التحليل».

---

## In English

### What is here

| Folder | Contents |
|---|---|
| `strategies/long/` | 10 **long** strategies (L01–L10) as machine-readable YAML |
| `strategies/short/` | 10 **short** strategies (S01–S10), mirrored logic |
| `btcscalp/` | Indicators, features, rule engine, execution simulator, metrics, reporting |
| `docs/STRATEGIES_EN.md` | **Strategy catalogue** — entry trigger, price, exit, generated from the YAML |
| `docs/CRYPTO_EDGE_EN.md` | What crypto does differently, and the edges most traders miss |
| `docs/RISK_EN.md` | Small-capital / high-leverage risk maths |
| `reports/august-2026/` | **The August 2026 test, run before any tuning** |
| `FINAL_STRATEGY_AUDIT.md` | **The audit**: every defect found per strategy, the correction plan, and the exact test plan for real Binance data |
| `reports/audit/` | Machine-generated audit of all 20 specs (structure, risk, cost hurdle, rule selectivity) |
| `tests/` | 72 tests covering indicator maths, causality and execution mechanics |

### Design principles

- **Rules live in YAML, not in code.** Every strategy is a list of `{left, op, right}` conditions
  over named features, so the same file is read by a human, by the backtester and by an LLM.
- **No look-ahead.** Signals are evaluated on closed bars and filled at the next bar's open.
  Fractal pivots are delayed by their right-hand window, higher-timeframe features are shifted,
  opening ranges only become valid after the window closes. A test scans the whole feature matrix
  for look-ahead.
- **Costs are first class.** Taker fees, slippage, funding at 00/08/16 UTC and isolated-margin
  liquidation are all simulated, and every report shows gross R vs net R.
- **Leverage is an output.** Size comes from risk % and stop distance; leverage is whatever that
  implies, capped per strategy.

### Quickstart

```bash
pip install -r requirements.txt
python -m btcscalp list
python -m btcscalp validate
python -m btcscalp audit
python -m btcscalp backtest --seed 314 --start 2026-07-15 --end 2026-08-22 \
       --trade-start 2026-08-01 --equity 1000 --out reports/august-2026
python -m pytest tests/ -q
```

### ⚠️ Data disclaimer

All exchange APIs are **blocked inside this sandbox**, so the committed August report uses a
**deterministic simulated tape, not real BTC history**. It demonstrates engine behaviour and
strategy mechanics only. Reproduce with real klines using the `fetch` command shown above.

**No strategy here has been tested on real market data, and none is ready for capital.**
Read [`FINAL_STRATEGY_AUDIT.md`](FINAL_STRATEGY_AUDIT.md) first: it lists the defects found in
each of the twenty rule sets, the corrections they need, and the exact commands to run the real
Binance USDⓈ-M Futures backtest once the data is reachable.

### Headline result (simulated tape, untuned)

16 of 20 strategies fired, 121 trades, 41.32% win rate. Best: **L03 +4.08%**. Worst: S04 -20.27%.
Average gross R **-0.06** (≈ zero, as expected on a near-random walk) against an average cost of
**0.25R** per trade. The loss is the cost model, not the analysis — which is precisely the lesson.

---

> Educational research code. **Not financial advice.** Leveraged crypto trading can and does lose
> 100% of capital. Never trade rules you have not re-tested on real data yourself.
