# FINAL STRATEGY AUDIT

**Scope:** the twenty BTC intraday strategies in this repository (10 long, 10 short), the rules
engine that executes them, and the report they produced.
**Date:** 2026-08-28 · **Repository:** `aeyea59ai-hub/ggt` · **Branch:** this pull request.

---

## ⚠️ BACKTEST EXECUTION NOT AVAILABLE IN THIS ENVIRONMENT

**No strategy in this document has been tested on real Binance USDⓈ-M Futures data.**

The sandbox that produced this report has no route to Binance. Every host needed to download
klines, funding or open-interest history fails to resolve:

| host | purpose | result |
|---|---|---|
| `fapi.binance.com` | USDⓈ-M Futures REST API | DNS resolution failed |
| `api.binance.com` | Spot REST API | DNS resolution failed |
| `data.binance.vision` | public kline archive | DNS resolution failed |
| `api-gcp.binance.com` | API mirror | DNS resolution failed |
| `pypi.org`, `github.com` | control hosts | resolve normally |

The control hosts prove the failure is a per-domain restriction, not a general lack of network.
`python -m btcscalp fetch --source binance` is implemented and ready; it cannot run here.

Consequently, and in line with the brief's instruction not to fabricate anything:

* **Every statistical verdict in this document is `INSUFFICIENT EVIDENCE`.** Not one strategy is
  recommended for live or paper capital.
* Sections that require real trades — trade-level log, losing-trade forensics, out-of-sample,
  walk-forward, regime and confluence results — are delivered as **method + executable plan**,
  not as results.
* The one backtest that *was* run uses a **deterministic simulated tape**. It exists to prove the
  engine is correct. It is **not** evidence about BTC and is never used to rank a strategy.

What **is** delivered with real evidence: the complete extraction of all twenty rule sets, a
reproducible structural/risk/cost audit computed from the specs themselves, two engine defects
found and fixed, and an exact test plan that can be executed the moment data access exists.

### Evidence labels used throughout

| label | meaning |
|---|---|
| **CONFIRMED** | verified by running code in this repository, or read directly from a spec file |
| **INFERENCE** | a conclusion drawn from confirmed facts, stated with its reasoning |
| **ASSUMPTION** | a modelling choice made here, stated so it can be rejected |
| **UNKNOWN** | not knowable in this environment; needs real data |

---

## A. Executive summary

| question | answer | label |
|---|---|---|
| Strategies found | **20** (10 long, 10 short) | CONFIRMED |
| Strategies tested on **real** market data | **0** | CONFIRMED |
| Real-market signals | **0** | CONFIRMED |
| Real-market executed trades | **0** | CONFIRMED |
| Strategies with sufficient evidence to keep | **0** | CONFIRMED |
| Best strategies | **cannot be determined** | UNKNOWN |
| Worst strategies | **cannot be determined** | UNKNOWN |
| Strategies audited structurally | **20 of 20** | CONFIRMED |
| Audit findings raised | **76 across 20 strategies + 4 pack-wide** | CONFIRMED |

### Major systematic problems found (all CONFIRMED from the specs)

1. **Position sizing is 2–3× above any defensible level.** All twenty risk 2.0–2.5% of equity per
   trade before a single real trade has been observed. Combined with a 6% daily-loss breaker, two
   or three consecutive losses end the trading day, and no strategy defines a cooldown that would
   slow that sequence down.
2. **Four strategies can fire against a strong trend with nothing to stop them.** `L04`, `L05`,
   `S04`, `S05` have no mandatory trend or volatility condition. `L05`/`S05` are explicit
   mean-reversion setups; fading a trend with no regime veto is the single most expensive error
   in the pack.
3. **The declared rule set is not the tested rule set.** Nine strategies declare funding or
   open-interest filters as `optional: true`. No dataset here carries those columns, so those
   filters silently vanish — the last run recorded `inactive_filters: [funding_rate_bp,
   oi_change_pct]`.
4. **Several conditions look like filters but filter almost nothing.** `close > low` (`L05`) and
   `close < high` (`S05`) are true by construction except when a bar closes exactly on its
   extreme. `rsi14 > 25` (`L04`) and `rsi14 < 75` (`S04`) were true on 98.8% and 98.0% of sample
   bars. They inflate the apparent setup count.
5. **Two volatility circuit-breakers never engage.** The veto `atr_pct > 1.2` in `L02`/`S02` was
   never true on any sample bar: on 5-minute candles ATR is a fraction of a percent, so the
   threshold is mis-scaled by roughly an order of magnitude.
6. **Confirmation blocks are near-free.** In `L01`/`L04`/`S01`/`S04` the "any of" block is
   satisfied by `is_bull_bar`/`is_bear_bar` alone — true whenever the candle closed in the trade's
   direction. In five strategies the 75% confluence threshold requires *every* weighted check, so
   the threshold is a plain AND and adds nothing.
7. **Sample sizes are unreachable as written.** On two months of sample data `S08` never fired
   once, `L08` and `L09` fired once each and `S09` twice. The brief asks for 100+ trades per
   strategy; on one symbol these rules cannot produce that in any realistic window.
8. **Single-symbol universe.** Every spec is BTCUSDT-only, so no strategy can be cross-validated
   against another market.

### Most important corrections (specified in section L, deliberately **not** applied)

1. Cut risk to ≤0.5% per trade until 100+ real trades exist per strategy; cap leverage at 10×.
2. Add a mandatory regime veto to `L04`, `L05`, `S04`, `S05`.
3. Make funding/OI filters mandatory *or* delete them — an optional filter is a lie about the rule.
4. Replace `close > low` / `close < high` with a real wick test, and re-scale `atr_pct > 1.2`.
5. Remove `is_bull_bar`/`is_bear_bar` from the confirmation blocks.
6. Widen the universe beyond BTCUSDT to reach a testable sample.

### Two engine defects found and fixed during this audit (CONFIRMED)

| defect | effect | status |
|---|---|---|
| MFE/MAE were negated for short trades | every short's best excursion was reported as its worst and vice versa; a `+1.70R` winner showed `mfe_r = 0.000` | **fixed**, with a regression test |
| Signals could vanish without a trace | a signal on the last bar silently ended the run; warm-up and risk-blocked signals were never counted | **fixed**: every signal is now booked as executed or rejected with a reason, and the identity is asserted in a test |

---

## B. Knowledge summary — what this repository actually contains

**CONFIRMED.** The material audited here is the repository itself: twenty YAML strategy specs, a
feature library, a rules interpreter, an execution simulator, a metrics layer and a bilingual
report generator. There is no prior chat transcript in this environment; the pull-request comment
that requested this audit is the only instruction. Nothing has been imported from any other
conversation.

### Concepts used across the twenty strategies (CONFIRMED, read from the specs)

* **Trend:** EMA20/50/200, EMA50 on the higher timeframe, ADX(14), Supertrend direction.
* **Momentum:** RSI(14) with divergence detection, MACD and its zero-line cross.
* **Volatility:** ATR(14) and ATR%, Bollinger bands, Keltner channels, the Bollinger/Keltner
  squeeze.
* **Structure:** fractal swing pivots, break of structure, previous-day high/low, classic floor
  pivots (S1/S2/R1/R2), Fibonacci retracements including the 0.618–0.65 "golden pocket", Fibonacci
  extensions.
* **Session:** UTC opening range, session-hour windows, weekend flag.
* **Volume:** volume ratio to its moving average, volume z-score, VWAP with bands.
* **Candles:** engulfing, hammer, shooting star, plain directional bars.
* **Derivatives:** funding rate in basis points, open-interest change — **declared but never
  supplied by any dataset in this repository**.

### Execution model (CONFIRMED by reading `btcscalp/engine.py` and its tests)

Signals are evaluated on **closed** bars and filled at the **next** bar's open. Exits are replayed
on finer base bars. When a stop and a target sit inside the same bar the **stop is assumed to hit
first**. Taker fees and slippage are charged on both sides, slippage is doubled at weekends,
funding is charged every 8 hours, and isolated-margin liquidation is checked against the
maintenance margin. Higher-timeframe features are shifted by one bar; fractal pivots are delayed by
their window; opening ranges only become valid after the window closes. Weekly seeds, dataset
fingerprints and provenance are recorded in every report.

---

## C. Strategy master table

Trades/win-rate/expectancy/PF/drawdown/net-return/OOS columns are **UNKNOWN** for all twenty
strategies: no real backtest was run. They are shown as `—` rather than filled with simulated
numbers.

| ID | Name | Dir | TF | Regime it needs | Core logic | Mandatory / confirm / veto | Trades | Win% | Expectancy | PF | MaxDD | Net | OOS | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L01 | Fibonacci golden-pocket pullback | long | 15m | uptrend | pullback into 0.618–0.65 of the last leg, long on confirmation | 6 / 3 / 0 | — | — | — | — | — | — | — | FIX |
| L02 | VWAP reclaim in an uptrend | long | 5m | uptrend | price reclaims session VWAP with volume | 5 / 0 / 1 | — | — | — | — | — | — | — | FIX |
| L03 | UTC opening-range breakout | long | 15m | any, needs expansion | break of the first-hour range on a volume spike | 4 / 0 / 0 | — | — | — | — | — | — | — | FIX |
| L04 | Previous-day-low sweep and reclaim | long | 15m | **none required** | sweep below PDL then reclaim it | 4 / 3 / 0 | — | — | — | — | — | — | — | **REBUILD** |
| L05 | RSI divergence at the lower band | long | 15m | **none required** | bullish divergence at the lower Bollinger band | 4 / 3 / 0 | — | — | — | — | — | — | — | **REBUILD** |
| L06 | MACD zero cross with ADX | long | 15m | uptrend | MACD crosses zero while ADX confirms | 6 / 0 / 0 | — | — | — | — | — | — | — | FIX |
| L07 | Supertrend flip with volume | long | 5m | uptrend | Supertrend flips up on expanding volume | 4 / 0 / 1 | — | — | — | — | — | — | — | FIX |
| L08 | Bollinger/Keltner squeeze breakout | long | 15m | compression → expansion | breakout from a squeeze | 5 / 0 / 0 | — | — | — | — | — | — | — | FIX + more data |
| L09 | Pivot S1 bounce with HTF trend | long | 15m | uptrend | bounce from S1 with the higher timeframe aligned | 5 / 0 / 1 | — | — | — | — | — | — | — | FIX + more data |
| L10 | Break of structure, Fib extension targets | long | 15m | uptrend | BOS up, targets on Fib extensions | 5 / 0 / 0 | — | — | — | — | — | — | — | FIX |
| S01 | Fibonacci golden-pocket rejection | short | 15m | downtrend | rally into 0.618–0.65 rejected | 6 / 3 / 0 | — | — | — | — | — | — | — | FIX |
| S02 | VWAP loss and rejection | short | 5m | downtrend | price loses VWAP and rejects it | 5 / 0 / 1 | — | — | — | — | — | — | — | FIX |
| S03 | UTC opening-range breakdown | short | 15m | any, needs expansion | break below the first-hour range | 4 / 0 / 0 | — | — | — | — | — | — | — | FIX |
| S04 | Previous-day-high sweep — bull trap | short | 15m | **none required** | sweep above PDH then rejection | 4 / 3 / 0 | — | — | — | — | — | — | — | **REBUILD** |
| S05 | RSI divergence at the upper band | short | 15m | **none required** | bearish divergence at the upper band | 4 / 3 / 0 | — | — | — | — | — | — | — | **REBUILD** |
| S06 | MACD zero cross down with ADX | short | 15m | downtrend | MACD crosses zero down, ADX confirms | 6 / 0 / 0 | — | — | — | — | — | — | — | FIX |
| S07 | Supertrend flip down with volume | short | 5m | downtrend | Supertrend flips down on volume | 4 / 0 / 1 | — | — | — | — | — | — | — | FIX |
| S08 | Bollinger/Keltner squeeze breakdown | short | 15m | compression → expansion | breakdown from a squeeze | 5 / 0 / 0 | — | — | — | — | — | — | — | **REBUILD** (never fired) |
| S09 | Pivot R1 rejection under HTF trend | short | 15m | downtrend | rejection at R1 with the HTF aligned | 5 / 0 / 1 | — | — | — | — | — | — | — | FIX + more data |
| S10 | Break of structure, Fib extension targets | short | 15m | downtrend | BOS down, Fib extension targets | 5 / 0 / 0 | — | — | — | — | — | — | — | FIX |

Verdicts are **structural**, derived deterministically from finding severity by
`python -m btcscalp audit`: any high-severity finding ⇒ REBUILD, otherwise any medium ⇒ FIX,
otherwise KEEP. Every strategy's **statistical** verdict is `INSUFFICIENT EVIDENCE`.

---

## D. Detailed strategy reports

The per-strategy detail is generated, not hand-written, so it can be regenerated and checked:

```bash
python -m btcscalp audit --out reports/audit
```

* `reports/audit/strategy_audit.md` — structure, risk and cost hurdle, findings and verdict for
  each of the twenty strategies, plus the pack-wide findings and the similarity table.
* `reports/audit/strategy_audit.json` — the same content machine-readably, including every
  condition with its measured hit rate.

The full entry/exit/risk rule set for each strategy remains in `strategies/long/*.yaml` and
`strategies/short/*.yaml`, and the human-readable catalogue in `docs/` is generated from them.

### What the audit computes per strategy

| block | content |
|---|---|
| structure | family, timeframe, mandatory/confirmation/veto/optional counts, regime filter present, HTF confirmation, volume confirmation, session hours, weekend policy |
| confluence | which conditions are mandatory, which are weighted, the achievable scores, how many checks the 0.75 threshold really demands, and whether that equals a plain AND |
| cost hurdle | round-trip cost expressed in R at ATR 0.15% / 0.30% / 0.60% (exact for ATR stops, honestly `unknown` for swing- and level-based stops) |
| risk | risk per trade, leverage cap, payoff, break-even win rate, time stop, exit rules present |
| selectivity | how often every individual condition is true, and how often the complete entry rule is true |
| findings | coded, severity-ranked defects with an explanation of each |

---

## E. Trade-level log

**Real trades: none. UNKNOWN.**

The machinery exists and its output schema is fixed. `reports/august-2026/trades.csv` shows the
exact 28-column format that a real run produces, one row per trade:

`strategy, side, timeframe, signal_time, entry_time, exit_time, entry_price, stop_price,
final_stop, exit_price, liq_price, qty, notional, leverage, margin, risk_amount, atr_at_entry,
size_capped, gross_pnl, fees, funding, net_pnl, r_multiple, mfe_r, mae_r, bars_held, exit_reason,
equity_after`

Note the separation of `signal_time` from `entry_time`: it makes look-ahead auditable by
inspection. The file currently in the repository was produced from a **simulated** tape and must
be regenerated from real data before it means anything.

---

## F. Losing-trade forensics

**On real data: UNKNOWN.** The classification method is implemented and is demonstrated below on
the simulated tape purely to show that the diagnostic works end to end.

Method: every closed trade carries `mfe_r`, `mae_r`, `exit_reason` and `bars_held`, so each loss
is classified without judgement calls:

| class | test | what it means |
|---|---|---|
| entry was wrong | `mfe_r < 0.5` | the trade never approached the first target: the signal, not the management, failed |
| gave back a winner | `mfe_r ≥ 1.0` and `net_pnl < 0` | the exit logic surrendered an advantage |
| stop too tight | `exit_reason = stop` and price later reached the target | risk placement, not the idea |
| invalidated correctly | `exit_reason = signal_exit` | the safety rule worked |
| time-stopped | `exit_reason = time_stop` | the setup never resolved |
| cost-dominated | `gross_pnl > 0` but `net_pnl < 0` | fees plus funding ate the edge |

Demonstration on the simulated tape (121 trades, **not BTC, not evidence**): 71 losses, of which
**49 (69%) never reached +0.5R** and only **2 ever reached +1R**. Under this method that pattern
points at signal quality rather than trade management — the same computation on real Binance data
is what the correction plan must be based on.

---

## G. Winning-trade analysis

**On real data: UNKNOWN.** Same machinery, mirrored: winners are grouped by `exit_reason`,
`mae_r` (how much heat a winner took), `bars_held`, session hour, weekday and entry ATR% bucket.
The comparison that matters is the MAE distribution of winners against losers — if winners
routinely take less heat than losers, the stop can be tightened without cutting the good trades;
if the two distributions overlap, it cannot. That test needs real trades.

---

## H. Rejected signals

**Now fully instrumented (CONFIRMED — this was implemented during this audit).** Previously a
signal could disappear silently. The engine now books every eligible signal exactly once and
`summary.json` carries the ledger, with the identity `eligible = executed + Σ rejected` asserted
by a test:

| reason | meaning |
|---|---|
| `warmup` | fired before the first tradable timestamp |
| `position_open` | a trade from the same strategy was already open |
| `daily_loss_limit` | the daily-loss breaker had already tripped |
| `no_execution_bar` | signal on the final bar, no next open to fill at |
| `invalid_stop` | the computed stop was at or beyond the entry |
| `below_min_notional` | the risk-sized position rounded to nothing |

`raw_signals` (before the session/weekend window) is reported next to eligible signals, so the cost
of the session filter is visible too. The gap between raw and executed is often large — it is
exactly the information needed to tell "this strategy has no edge" apart from "this strategy was
never allowed to trade".

---

## I. V1 vs V2

**Not applicable yet, by design.** The brief requires the V1 baseline to be tested before any
change. No baseline could be tested here, so **no strategy rule has been modified**: the diff for
this audit touches `btcscalp/`, `tests/` and `reports/` only — not one byte under `strategies/`.
Section L specifies V2 as a *plan*, to be applied only after a real V1 baseline exists to compare
against. Changing rules first and measuring later is how curve fitting starts.

---

## J. Robustness tests

**OOS: UNKNOWN. Walk-forward: UNKNOWN. Sensitivity: UNKNOWN. Stress: UNKNOWN.**

None can be run without real history. What *was* verified here is the pre-condition for them —
that the engine is deterministic and correct: 72 tests pass, covering fill timing, same-bar
stop/target ambiguity, funding, liquidation, partial targets, break-even stops, the daily-loss
breaker, long/short symmetry, MFE/MAE direction and the signal ledger. Robustness testing on a
buggy engine is worthless; that risk has been removed.

---

## K. Final ranking

**No ranking is possible. UNKNOWN.**

Producing an ordered list of twenty strategies from zero real trades would be the exact failure
the brief warns against. The only defensible ordering available is *structural risk*, which says
nothing about profitability:

* **Highest structural risk (rebuild before testing):** `L04`, `L05`, `S04`, `S05` (no regime
  filter), `S08` (never fired in two months of sample data).
* **Moderate (fix before testing):** the remaining fifteen — all carry the pack-wide risk-sizing
  finding, most carry an optional-filter or leverage finding.
* **Untestable as written (need a wider universe before ranking):** `L08`, `L09`, `S08`, `S09`.

---

## L. Correction plan

Specified, **not applied**. Each item is a rule change to be made *after* the V1 baseline has been
measured on real data.

### Pack-wide (apply to all twenty)

| # | correction | reason |
|---|---|---|
| P1 | risk per trade → **0.5%** until 100+ real trades exist | 2.0–2.5% is 4–5× the standard limit and unearned |
| P2 | leverage cap → **10×** | 12–15× leaves almost no gap between stop and liquidation |
| P3 | funding/OI filters → **mandatory**, or deleted | an optional filter silently disappears; the tested rules must equal the documented rules |
| P4 | add a **cooldown** (e.g. no re-entry for N bars after an exit) | nothing currently prevents re-entering the same idea repeatedly in one move |
| P5 | validate the **time stop** against holding to stop/target | the 16–48-bar limits have never been compared with the alternative |
| P6 | widen the universe beyond BTCUSDT | a 100-trade sample is unreachable on one symbol |

### Per strategy

| ID | decision | required change |
|---|---|---|
| L04, S04 | **REBUILD** | add a mandatory regime veto; replace the near-vacuous `rsi14 > 25` / `rsi14 < 75` with a real momentum condition; drop `is_bull_bar`/`is_bear_bar` from the confirmation block |
| L05, S05 | **REBUILD** | add a "do not fade a strong trend" veto (e.g. require ADX below a threshold or price on the correct side of EMA200); replace `close > low` / `close < high` with a genuine wick test |
| S08 | **REBUILD** | the entry never fired in two months of sample data — loosen the conjunction or accept it is untestable |
| L01, S01 | **FIX** | drop `is_bull_bar`/`is_bear_bar`; decide whether the funding filter is mandatory |
| L02, S02 | **FIX** | re-scale the `atr_pct > 1.2` veto to the 5-minute timeframe (it never triggers); reduce the 15× leverage cap |
| L07, S07 | **FIX** | reduce the 15× leverage cap |
| L03, L06, L10, S03, S06, S10 | **FIX** | pack-wide items only |
| L08, L09, S09 | **FIX + NEED MORE EVIDENCE** | structurally sound but fired 0–2 times in two months of sample data |
| — | **MERGE** | **none.** No same-side pair reaches the 0.60 similarity threshold on either shared inputs or measured co-firing; the highest is `L03`/`L10` at 0.44 feature overlap and 0.18 signal overlap |
| — | **DELETE** | **none.** Deleting a strategy that has never been tested is as unjustified as keeping it |
| all 20 | **INSUFFICIENT EVIDENCE** | statistical verdict, until a real backtest runs |

---

## M. Final strategy specifications

No strategy has survived a test, so none is promoted. The **current** machine-readable rules stay
exactly where they are, unmodified, as the V1 baseline:

* `strategies/long/L01…L10.yaml`, `strategies/short/S01…S10.yaml` — full entry, exit, risk and
  session rules in a schema the engine executes directly. `python -m btcscalp validate` proves
  every referenced feature exists.
* `reports/audit/strategy_audit.json` — every condition with its measured selectivity, the
  confluence model, the cost hurdle and the findings, machine-readable.

---

## N. Data and methodology manifest

### Data actually used in this document

| item | value | label |
|---|---|---|
| Real market data | **none** | CONFIRMED |
| Sample tape | deterministic synthetic random walk, seed-controlled, `SIM-BTCUSDT` 5m | CONFIRMED |
| Purpose of the sample tape | engine validation and **rule selectivity** only — how often a rule is true, never whether it is profitable | CONFIRMED |
| Fingerprint | recorded in every report for reproducibility | CONFIRMED |

### The test that must be run when Binance is reachable

| item | value |
|---|---|
| Source | Binance USDⓈ-M Futures (`fapi.binance.com`), or the `data.binance.vision` archive |
| Symbols | BTCUSDT first; then ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT to reach a testable sample |
| Period | at least 2020-01-01 → present; a bull, a bear and a range must all be inside it |
| Intervals | 5m base (aggregated to 15m/1h/4h by the engine); 1m base for exit replay if available |
| Funding | `/fapi/v1/fundingRate`, 8-hourly, joined on timestamp — **required** before any funding filter is claimed to be active |
| Open interest | `/futures/data/openInterestHist`, 5m, **only available for the recent window** — this materially limits how far back any OI filter can be tested |
| Missing data | gaps must be reported, never interpolated; a strategy's stats must exclude gap-adjacent bars |
| Fees | 0.05% taker per side (Binance USDⓈ-M taker, no VIP tier, no BNB discount) |
| Slippage | 0.02% per side, doubled at weekends |
| Execution | signal on a closed bar → fill at the next bar's open; stop assumed first on same-bar ambiguity; isolated margin; liquidation checked against maintenance margin |
| Timezone | UTC everywhere, in the data, the session windows and the reports |
| Survivorship | USDⓈ-M perpetuals only, including any that were later delisted — selecting today's survivors would bias the result |
| Look-ahead controls | HTF features shifted one bar; fractal pivots delayed by their window; opening ranges valid only after the window closes; `signal_time` and `entry_time` stored separately in every trade row |
| Minimum sample | 100 trades per strategy, 200+ where naturally available; below 100 the result is reported as INSUFFICIENT EVIDENCE, never as a rank |

### Exact commands

```bash
# 1. download real futures klines
python -m btcscalp fetch --source binance --market futures \
    --symbol BTCUSDT --interval 5m \
    --start 2020-01-01 --end 2026-08-01 \
    --out data/BTCUSDT-5m.csv

# 2. V1 baseline, rules untouched, in-sample
python -m btcscalp backtest --csv data/BTCUSDT-5m.csv \
    --start 2020-01-01 --end 2024-01-01 --equity 1000 \
    --out reports/v1-baseline-is --label v1-baseline-is

# 3. out-of-sample, same rules, never re-tuned
python -m btcscalp backtest --csv data/BTCUSDT-5m.csv \
    --start 2024-01-01 --end 2026-08-01 --equity 1000 \
    --out reports/v1-baseline-oos --label v1-baseline-oos

# 4. the structural audit, against real selectivity this time
python -m btcscalp audit --csv data/BTCUSDT-5m.csv --out reports/audit-real
```

Walk-forward is the same command over rolling windows (e.g. 12 months in / 3 months out, stepped
by 3 months); sensitivity is the same command with `--risk-pct` and `--leverage` sweeps plus
per-strategy parameter perturbation of ±20%. A strategy that only works at one parameter value is
curve-fitted.

### Output schema each run produces

`summary.json` (headline, per-strategy metrics, signal ledger, dataset provenance and
fingerprint), `trades.csv` (the 28 columns in section E), `report_en.md` and `report_ar.md`.

---

## O. Limitations

1. **No real market data.** The decisive limitation. Everything statistical is UNKNOWN.
2. **The simulated tape is not a market.** It has no fat tails, no news gaps, no funding regime, no
   real microstructure. It can prove the engine is correct; it can never suggest an edge. It is
   never used for ranking anywhere in this document.
3. **Selectivity is measured on that tape.** The hit rates in section A are rule properties
   measured on synthetic bars. On real BTC the absolute numbers will differ; the structural
   conclusions (a condition that is true by construction, a veto that cannot trigger at this
   timeframe) do not depend on the data.
4. **Funding and OI have never been exercised.** No dataset here carries those columns, so those
   code paths are untested against real values.
5. **Confluence weights are not fitted.** Every weighted check is treated as equally weighted,
   because fitting weights without out-of-sample data is precisely the curve fitting the brief
   warns against. The audit reports what the 0.75 threshold *means* instead of inventing weights.
6. **No live or paper trading has occurred**, so real slippage, partial fills, exchange downtime
   and rate limits remain unmeasured.
7. **Reproducibility caveat:** the synthetic generator's floating-point tail differs across NumPy
   builds, so `data.fingerprint()` can differ between machines even when `trades.csv` is
   byte-identical. Compare trades, not fingerprints, across environments.
8. **Excel workbook not produced here.** `STRATEGY_BACKTEST_RESULTS.xlsx` is being delivered in a
   separate pull request; duplicating it here would create two divergent copies. Its sheets would
   in any case be empty of real results until the backtest above is run.

---

## Final quality control (section 36 of the brief, answered honestly)

| check | status |
|---|---|
| Every strategy captured | ✅ 20 of 20 |
| Duplicates identified | ✅ computed both ways (shared inputs and measured co-firing); none reach the threshold |
| Contradictory rules identified | ✅ vacuous conditions, inert veto, near-free confirmation blocks, threshold-equals-AND |
| V1 baseline preserved | ✅ no file under `strategies/` was modified |
| No trades artificially forced | ✅ no rule was loosened to manufacture signals |
| 100 real trades targeted per strategy | ❌ **0 real trades**; the requirement is specified in the test plan |
| 200+ attempted where available | ❌ not possible |
| No look-ahead bias | ✅ enforced in code and covered by tests |
| Closed candles only | ✅ |
| Realistic execution timing | ✅ next-bar-open fills, exits replayed on finer bars |
| Costs included | ✅ fees + slippage, weekend slippage doubled |
| Funding included | ✅ in the engine; ❌ never exercised against real funding data |
| Same-bar ambiguity conservative | ✅ stop assumed first |
| Market regime considered | ✅ audited — and four strategies fail the check |
| 75% confluence does not override mandatory rules | ✅ verified: mandatory conditions are evaluated separately and the threshold cannot bypass them |
| Losing trades individually investigated | ❌ no real losing trades; the classification method is delivered and demonstrated |
| Winning trades investigated | ❌ same |
| OOS testing performed | ❌ not possible; planned |
| Walk-forward performed | ❌ not possible; planned |
| Parameter robustness checked | ❌ not possible; planned |
| Failed trials not hidden | ✅ `S08` never fired, `L08`/`L09`/`S09` fired 0–2 times — all reported |
| No fabricated results | ✅ **nothing invented anywhere in this document** |
| Final decision for every strategy | ✅ structural verdict for all 20, statistical verdict INSUFFICIENT EVIDENCE for all 20 |

---

# CROSS-CHAT MASTER HANDOFF

*Self-contained block for combining with other AI conversations. Copy from here to the end.*

**1. Conversation topic** — Audit and Binance-Futures backtest of 20 BTC intraday strategies
(10 long, 10 short) held as YAML specs with a Python execution engine, in `aeyea59ai-hub/ggt`.

**2. Strategies discovered — 20.**
Long: L01 Fib golden-pocket pullback · L02 VWAP reclaim · L03 opening-range breakout · L04 PDL
sweep-and-reclaim · L05 RSI divergence at the lower band · L06 MACD zero cross + ADX · L07
Supertrend flip + volume · L08 squeeze breakout · L09 pivot S1 bounce · L10 BOS + Fib extension.
Short: S01–S10, the mirror of each.

**3. Strategies actually tested on real data — 0.** Binance hosts are DNS-blocked in the execution
environment; `fapi.binance.com`, `api.binance.com`, `data.binance.vision` and `api-gcp.binance.com`
all fail to resolve while control hosts resolve normally. No real backtest was run, and no
simulated result is presented as a real one.

**4. Trades per strategy — 0 real trades for all twenty.**

**5. Best three strategies — UNKNOWN.** Cannot be determined without real trades.

**6. Worst three strategies — UNKNOWN** statistically. *Structurally* weakest: `S04`, `L04`
(no regime filter, near-vacuous RSI gate, near-free confirmation block) and `S08` (entry never
fired in two months of sample data).

**7. Recommended for deletion — none.** No strategy has been tested; deleting on no evidence is as
wrong as keeping on no evidence.

**8. Recommended for rebuilding — `L04`, `L05`, `S04`, `S05`, `S08`.**

**9. Recommended for keeping — none yet.** All twenty are FIX-then-test; the statistical verdict
for every one is INSUFFICIENT EVIDENCE.

**10. Main design errors discovered**
1. Risk 2.0–2.5% per trade with 8–15× leverage before any demonstrated edge.
2. Four strategies (`L04`, `L05`, `S04`, `S05`) can fade a strong trend with no regime veto.
3. Optional funding/OI filters silently disappear — the documented rules ≠ the tested rules.
4. Conditions that filter nothing: `close > low`, `close < high`; `rsi14 > 25` and `rsi14 < 75`
   true on 98–99% of bars.
5. `atr_pct > 1.2` as a 5-minute volatility veto never triggers — mis-scaled by ~10×.
6. `is_bull_bar`/`is_bear_bar` inside "any-of" confirmation blocks makes confirmation nearly free.
7. A 75% confluence threshold over three weighted checks is a plain AND.
8. `S08` never fires; `L08`, `L09`, `S09` fire 0–2 times in two months — the 100-trade requirement
   is unreachable on one symbol.
9. No cooldown or re-entry limit anywhere.
10. Time stops (16–48 bars) never validated against holding to stop/target.

**11. Best improvements discovered**
1. **Engine fix:** MFE/MAE were inverted for shorts — every short's best excursion was reported as
   its worst. Fixed and covered by a regression test. *Any prior short-side excursion analysis
   from this codebase is invalid.*
2. **Signal ledger:** every signal is now accounted for as executed or rejected with a reason
   (`warmup`, `position_open`, `daily_loss_limit`, `no_execution_bar`, `invalid_stop`,
   `below_min_notional`), with the identity asserted in a test. This distinguishes "no edge" from
   "never allowed to trade".
3. **Computed audit:** `python -m btcscalp audit` derives structure, confluence model, cost hurdle
   in R, risk limits, per-condition selectivity and redundancy directly from the specs — the audit
   is reproducible rather than asserted.
4. **Cost hurdle in R:** at ATR 0.30% a 1.2×ATR stop already costs ~0.39R round trip; at ATR 0.15%
   it costs ~0.78R. Any strategy with a 1R first target must clear that before it profits.

**12. Best-performing market regimes — UNKNOWN.**

**13. Worst-performing market regimes — UNKNOWN.** (Structural INFERENCE: the four
no-regime-filter strategies are the ones most exposed to a strong trend.)

**14. Best confluence range — UNKNOWN.** CONFIRMED structural fact instead: with three weighted
checks a 0.75 threshold requires all three, so the threshold is decorative in `L03`, `L05`, `L10`,
`S03`, `S10`.

**15. Major data limitations** — no Binance access at all; no funding data; no open-interest data
(and Binance only serves recent OI history, so any OI filter is untestable before that window);
single symbol; the only tape available is synthetic.

**16. Major methodology limitations** — no OOS, no walk-forward, no sensitivity, no regime split,
no trade-level forensics on real data. Rule selectivity was measured on a synthetic tape and is a
property of the rules, not evidence of profit.

**17. OOS results — none. UNKNOWN.**

**18. Walk-forward results — none. UNKNOWN.**

**19. Final ranking — not produced.** Ranking twenty strategies on zero real trades would be
fabrication. Structural risk order only: `L04`/`S04`/`L05`/`S05`/`S08` worst, the other fifteen
fix-then-test.

**20. Unique ideas from this conversation worth preserving**
1. **Never let a signal disappear.** Book every one as executed or rejected-with-reason and assert
   `eligible = executed + Σ rejected` in a test. Most backtests silently lose signals.
2. **Audit rules by computation, not by opinion.** Vacuous conditions, inert vetoes, correlated
   confirmations and thresholds that reduce to AND are all detectable from the rule text alone,
   before any data is downloaded — and detecting them first stops you from backtesting nonsense.
3. **Express the cost hurdle in R at several ATR levels.** It shows immediately that a 1R target on
   a tight stop in quiet markets is mathematically hopeless.
4. **Measure redundancy two ways** — shared inputs *and* measured co-firing. Two rules can read
   completely different indicators and still fire on the same bars.
5. **Separate `signal_time` from `entry_time` in every trade row.** Look-ahead bias becomes visible
   by inspection instead of requiring trust.
6. **Mirror every long with a short and test long/short symmetry in code.** That is how the
   inverted short-side MFE/MAE was caught.
