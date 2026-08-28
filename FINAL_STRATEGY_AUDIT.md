# FINAL STRATEGY AUDIT — `ggt` / `btcscalp`

Audit date: 2026-08-28 · Auditor: automated agent session · Scope: this repository only

> **Read this first.** Two hard constraints shaped every number below.
>
> 1. **BACKTEST EXECUTION ON REAL BINANCE DATA IS NOT AVAILABLE IN THIS ENVIRONMENT.**
>    Every crypto market-data host is firewall-blocked in this sandbox (verified:
>    `api.binance.com`, `fapi.binance.com`, `data.binance.vision`, `api.bybit.com`,
>    `api.kraken.com`, `api.coingecko.com`, `min-api.cryptocompare.com` — all fail DNS
>    resolution; only `pypi.org` and `github.com` resolve). **No real-money-market
>    backtest was run, and none is reported.** Nothing in this document is a claim about
>    real BTC performance.
> 2. Everything reported as executed was actually executed, on the project's own
>    **clearly-labelled simulated tape**. Where a finding depends on price behaviour it
>    is marked **SIMULATED-ONLY**. Where a finding is arithmetic or structural and
>    therefore survives the move to real data, it is marked **TRANSFERS TO REAL DATA**.

---

## A. Executive summary

| Question | Answer |
| --- | --- |
| Strategies found | **20** (10 long `L01–L10`, 10 short `S01–S10`) |
| Strategies tested | 20 (all) |
| Executed trades in baseline | **121** across all 20 strategies combined |
| Strategies meeting the 100-trade floor | **0 / 20** (best = `L01` with 18) |
| Strategies with sufficient evidence to judge on edge | **0 / 20** |
| Look-ahead bias found | **None** — verified empirically, not asserted |
| Baseline reproducible | **Yes, bit-for-bit** (121/121 trades identical) |

**The three findings that matter.**

1. **The engine is sound; the economics are not.** The rule set produces
   `+0.030 R` per trade with zero costs and `−0.315 R` at Binance VIP-0 taker fees.
   Fees alone cost **−0.254 R per trade**, four times the size of the entire gross
   result. This is arithmetic, not price behaviour: stops sit ~0.39 % from entry while
   notional runs ~254× the risk unit, so a 0.05 %/side fee across 3 fee legs
   mechanically eats a quarter of every trade's risk budget. **TRANSFERS TO REAL DATA.**
2. **The sample is ~16× too small, by construction.** 121 trades / 20 strategies over
   21 trading days = 6.5 trades per strategy. Reaching 100 trades on one symbol needs
   **≈11 months**. The cause is that each strategy hard-ANDs 4–10 conditions; relaxing
   to the brief's own ≥75 % confluence gate yields **31× more candidate bars**. The YAML
   schema has **no `weight` or `min_confluence` field**, so the weighted-confluence model
   the brief specifies **cannot currently be expressed at all**.
3. **No strategy can be judged on edge yet — but the cost defect can be fixed now.**
   Widening stops and cutting fee legs reduces fee drag from `0.247 R` → `0.080 R`
   (−68 %) and lifts expectancy by `+0.221 R`, almost exactly the recovered cost.

**Major systematic problems:** fee/stop-distance mismatch (fatal); rigid AND-conjunction
(starves the sample); no market-regime gate; no weighted confluence; no OOS/walk-forward
split; funding and open-interest filters silently inactive; leverage applied to a rule set
with no demonstrated positive expectancy.

---

## B. Source material actually found

The brief refers to "this conversation and all files attached". This session began with
**an empty working branch** (`README.md` containing only `# ggt`). The real source material
was located on unmerged branches:

| Source | State | Contents |
| --- | --- | --- |
| PR #1 `copilot/fix-275515052-…` | **closed, unmerged** | Original Arabic request + 20 strategies + `btcscalp` engine + August-2026 report |
| PR #2 `copilot/fix-github-actions-job` | **open** | Everything in PR #1, plus Excel export. **Superset — used as the audit subject.** |
| `main`, `yy` | — | `README.md` only |

**Origin request (PR #1, Arabic, verbatim intent):** build 10 long + 10 short daily BTC
scalping strategies from established analysis methods (all TA families, Fibonacci
included), short with leverage, written as explicit "enter here / exit here" rules; then
backtest across the month of August and report which performed best **before** any
strategy modification; author states small capital and appetite for higher risk this period.

**CONFIRMED** — every artefact below exists in the repository and was executed.
**UNKNOWN** — no other conversation content, chat log, or attachment exists in this
environment. Nothing was imported from any other conversation, per the brief's isolation rule.

### Contradictions found in the source material

| # | Contradiction | Resolution |
| --- | --- | --- |
| 1 | `README.md` markets a "reproducible backtest"; the report header says the data is simulated | Both true. The *pipeline* is reproducible (verified); the *results* are not real-market. README wording overstates. |
| 2 | Origin request asked for results "for August"; the run covers 2026-08-01 → 08-22 only, on a simulated tape | Neither a full month nor real. Must be re-run. |
| 3 | `summary.json.window` says `2026-08-01 → 2026-09-01`; `data.start/end` says `2026-07-15 → 2026-08-21` | The former is the *trade* window, the latter the *data* window (warm-up included). Labelling is ambiguous, not wrong. |
| 4 | 9 strategies declare `funding_rate_bp` / `oi_change_pct` filters; the dataset has neither | Filters silently inactive (correctly disclosed in `inactive_filters`). Those strategies were **not** tested as specified. |

---

## C. Strategy master table

All 20 share one architecture: BTC-only, 5m/15m timeframes, ATR/swing stops, two scaled
targets, break-even at 1 R, session filter. `Cond` = ANDed entry conditions.
`Trades` / `Net` are **SIMULATED-ONLY**, from the reproduced V1 baseline.

| ID | Family | Side | TF | Cond | Trades | Win % | Avg R | Net | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L01 | fibonacci (golden pocket) | long | 15m | 10 | 18 | 38.9 | −0.27 | −96.81 | INSUFFICIENT EVIDENCE → FIX |
| L02 | vwap reclaim | long | 5m | 6 | 6 | 50.0 | −0.35 | −43.28 | INSUFFICIENT EVIDENCE → FIX |
| L03 | opening-range breakout | long | 15m | 5 | 4 | 75.0 | +0.41 | +40.80 | INSUFFICIENT EVIDENCE |
| L04 | liquidity sweep (PDL) | long | 15m | 8 | 7 | 14.3 | −0.44 | −75.20 | INSUFFICIENT EVIDENCE → FIX |
| L05 | RSI divergence + BB | long | 15m | 7 | 9 | 55.6 | −0.29 | −27.25 | INSUFFICIENT EVIDENCE → FIX |
| L06 | MACD zero cross | long | 15m | 6 | 5 | 40.0 | −0.09 | −11.23 | INSUFFICIENT EVIDENCE |
| L07 | supertrend flip | long | 5m | 5 | 8 | 25.0 | −0.97 | −145.94 | INSUFFICIENT EVIDENCE → FIX |
| L08 | squeeze breakout | long | 15m | 5 | **0** | — | — | 0.00 | **REBUILD** (over-constrained) |
| L09 | pivot S1 bounce | long | 15m | 6 | **0** | — | — | 0.00 | **REBUILD** (over-constrained) |
| L10 | BOS + fib extension | long | 15m | 6 | 2 | 100.0 | +0.55 | +27.73 | INSUFFICIENT EVIDENCE |
| S01 | fibonacci (golden pocket) | short | 15m | 10 | 16 | 50.0 | −0.20 | −66.38 | INSUFFICIENT EVIDENCE → FIX |
| S02 | vwap loss | short | 5m | 6 | 6 | 66.7 | −0.08 | −11.20 | INSUFFICIENT EVIDENCE → FIX |
| S03 | opening-range breakdown | short | 15m | 5 | 7 | 14.3 | −0.31 | −53.39 | INSUFFICIENT EVIDENCE → FIX |
| S04 | liquidity sweep (PDH) | short | 15m | 8 | 14 | 28.6 | −0.64 | −202.69 | INSUFFICIENT EVIDENCE → FIX |
| S05 | RSI divergence + BB | short | 15m | 8 | **0** | — | — | 0.00 | **REBUILD** (over-constrained) |
| S06 | MACD zero cross | short | 15m | 6 | 7 | 57.1 | −0.08 | −12.19 | INSUFFICIENT EVIDENCE |
| S07 | supertrend flip | short | 5m | 5 | 7 | 28.6 | −0.76 | −103.31 | INSUFFICIENT EVIDENCE → FIX |
| S08 | squeeze breakdown | short | 15m | 5 | 2 | 50.0 | +0.11 | +5.31 | **REBUILD** (over-constrained) |
| S09 | pivot R1 rejection | short | 15m | 6 | **0** | — | — | 0.00 | **REBUILD** (over-constrained) |
| S10 | BOS + fib extension | short | 15m | 6 | 3 | 33.3 | +0.14 | +9.99 | INSUFFICIENT EVIDENCE |

**No strategy qualifies for KEEP or DELETE on performance evidence.** With 0–18 trades on
simulated data, every per-strategy ranking in the committed report is statistical noise:
`L03` "winning" on 4 trades and `S04` "losing" on 14 carry no information. The verdicts
above are driven by *structural* defects, which are observable at any sample size.

### 10 mirror pairs → merge candidates

`L01↔S01`, `L02↔S02` … `L10↔S10` are direction-mirrored twins sharing identical risk
blocks, sessions and targets. **MERGE:** these are 10 strategies with a `side` parameter,
not 20 independent ones. Treating them as 20 doubles the apparent breadth of the portfolio
while adding no diversification, and it doubles the multiple-comparisons burden when
ranking.

---

## D. Audit findings

### D1. Look-ahead bias — **PASS** (verified, not asserted)

A truncation-invariance test was run: a causal pipeline must produce the same value for
bar *t* whether fed `data[0:t+1]` or `data[0:N]`. The dataset end was cut at 55 %, 70 % and
85 % and every feature column plus every strategy's entry-signal series was compared on the
overlap (12-bar guard band for legitimately-unknowable trailing bars).

```
5min / 15min / 1h : all columns causal (0 mismatches)
all 20 strategies : entry signals identical (0 mismatches)
RESULT: NO LOOK-AHEAD DETECTED
```

This is a genuine strength. Reviewed by hand and confirmed by the test: fractal swing
pivots are delayed by their `right` confirmation window; RSI divergence only fires after
the fractal delay; opening ranges are masked until the window closes; higher-timeframe
EMAs are `shift(1)`-ed so only the previous *closed* HTF candle is visible; classic pivots
use the previous completed UTC day. Signals fire on a closed bar and fill at the **next**
bar's open. **Credit where due — this is better than most retail backtests.**

### D2. Cost structure — **FAIL (fatal)** · TRANSFERS TO REAL DATA

Expectancy decomposition over the 121 baseline trades:

| Component | Per trade |
| --- | --- |
| Gross expectancy | **+0.030 R** (frictionless run) |
| − fees | **−0.254 R** |
| − funding | −0.0001 R (negligible: constant 0.01 %/8 h assumed) |
| **= net expectancy** | **−0.315 R** |

Cost sensitivity (seed 314):

| Taker fee | Slippage | Trades | Win % | Exp R | Net | PF |
| --- | --- | --- | --- | --- | --- | --- |
| 0.000 % | 0.000 % | 122 | 46.7 | **+0.030** | +90.33 | 1.09 |
| 0.000 % | 0.020 % | 122 | 43.4 | −0.048 | −129.26 | 0.90 |
| 0.020 % | 0.020 % | 122 | 42.6 | −0.150 | −378.72 | 0.73 |
| **0.050 %** | **0.020 %** | **121** | **41.3** | **−0.315** | **−765.05** | **0.52** ← V1 |
| 0.050 % | 0.050 % | 121 | 34.7 | −0.482 | −1160.75 | 0.37 |
| 0.100 % | 0.100 % | 117 | 25.6 | −0.882 | −2025.56 | 0.18 |

**Root cause (arithmetic).** `fee drag in R = (notional / risk unit) × fee rate × fee legs`.
Observed: notional/risk = **254×**, implied stop distance **0.39 %** of price, **3 fee legs**
(entry + two scaled targets). So `254 × 0.0005 × 3 = 0.38 R` of gross fee exposure,
realising at ~0.25 R after partial fills. Mean ATR14 at entry is 0.34 % of price, so V1
stops sit at ~1.2× ATR.

Required stop distance for fee drag to fall under 0.05 R:

| Fee model | Rate/side | Legs | Min stop |
| --- | --- | --- | --- |
| VIP0 taker | 0.050 % | 3 | **3.00 %** of price (≈8.8× ATR) |
| VIP0 taker, single target | 0.050 % | 2 | **2.00 %** (≈5.9× ATR) |
| Maker entry+TP, taker stop | 0.025 % | 3 | **1.50 %** (≈4.4× ATR) |

**Conclusion: at VIP-0 taker fees, an intraday ~0.4 %-stop BTC scalp cannot clear its own
costs.** No amount of indicator tuning fixes this. Consequential detail: stop exits average
**−1.40 R**, not −1.00 R (−1.08 R gross after stop-fill slippage, −0.32 R fees). A "1 R"
stop is really a 1.4 R stop. Break-even win rate is therefore **57.6 %** against an actual
41.3 %.

### D3. Sample size — **FAIL** · TRANSFERS TO REAL DATA

| | |
| --- | --- |
| Trades per strategy | median **6**, max **18**, min **0** |
| Strategies at ≥100 trades | **0 / 20** |
| Strategies with 0 trades | 4 (`L08`, `L09`, `S05`, `S09`) |
| Mean rate | 0.29 trades/strategy/day → **≈11.4 months** of one symbol for 100 trades |

**Cause: AND-conjunction collapse.** Every entry is a strict AND. Individually the
conditions are common; jointly they are near-impossible.

| ID | Strict AND | ≥75 % of conditions | × more opportunity |
| --- | --- | --- | --- |
| L08 | 3 | 25 | 8× |
| L09 | 1 | 489 | 489× |
| S09 | **0** | 430 | ∞ |
| S05 | 7 | 579 | 83× |
| **All 20** | **327** | **10 133** | **31×** |

`L08` illustrates it: `squeeze_on[1]` (6.5 % of bars) AND `close` crosses `bb_upper`
(2.9 %) AND `vol_z ≥ 1` (14.9 %) AND `ema9 > ema21` (47.6 %) AND `bb_width_rank < 0.5`
(47.7 %) → 3 signals in 3 648 bars.

This is exactly the gap the brief's **§5 weighted confluence model** is meant to close. The
schema (`spec.py`) rejects unknown keys and defines no `weight` and no `min_confluence`;
every condition is implicitly weight 1 and mandatory. **The specified model cannot be
expressed in V1 at all.** Note that with only 4–6 conditions a "≥85 %" gate rounds back to
"all of them", so ≥75 % is the meaningful threshold — and any such gate must still be
subordinate to a mandatory structural setup, per the brief.

### D4. Market regime — **MISSING**

The brief requires regime classification *before* a strategy may trade. There is no regime
column, no regime gate, and no `regime` field in the schema. Consequence: the mean-reversion
strategies (`L05`/`S05` divergence, `L09`/`S09` pivot bounce) may fire against a strong
trend, and the breakout strategies (`L03`/`S03`, `L08`/`S08`) may fire inside low-quality
chop. `adx14` and `bb_width_rank` exist as features and are used ad-hoc inside some entry
blocks, but there is no shared, explicit regime model. **INFERENCE:** part of the
`L07`/`S07` supertrend result (−0.97 R / −0.76 R, the two worst avg-R strategies) is
consistent with trend-following fired in a range, but the sample is far too small to assert it.

### D5. Research methodology — **FAIL**

- No development / validation / out-of-sample split. One window, one pass.
- No walk-forward analysis.
- No parameter-neighbourhood testing; no trial ledger of failed variants.
- The committed report ranks 20 strategies on 0–18 trades each and names a
  "best strategy" (`L03`, n=4) and "worst" (`S04`, n=14). **Not defensible.**

### D6. Data quality — **PARTIAL**

Verified good: closed candles only; duplicate-index dropping; sorted index; UTC
normalisation; SHA-256 dataset fingerprint tying a report to its exact dataset.

Verified missing: real market data; funding history (constant 0.01 %/8 h assumed);
open-interest history; multi-symbol universe (BTC only, so survivorship bias is not yet
applicable but also not yet controlled); order-book/spread data.

### D7. Execution model — **GOOD, with three defects**

Correct: next-bar-open fills; stop-before-target within the same fine bar (conservative);
sub-timeframe replay of 5m bars to resolve 15m intrabar ambiguity; slippage on entries and
stops; weekend slippage multiplier; funding sign correct for both directions; isolated-margin
liquidation simulated.

Defects found:

1. **Liquidation is checked before the stop within a bar.** For a correctly-sized position
   the liquidation price is *further* from entry than the stop, so price must cross the stop
   first. Booking a liquidation when a single bar spans both overstates losses. Low impact
   here (0 liquidations occurred) but wrong. `engine.py:246–268`.
2. **Targets fill at the exact level with no slippage and no fill-probability haircut**,
   while stops take slippage. A touched limit is not a guaranteed fill. Mildly optimistic.
   `engine.py:270–282`.
3. **MFE/MAE use the full bar's high/low even when the trade exited mid-bar**, inflating
   reported excursions. Reporting only. `engine.py:241–244`.

Minor: the daily-loss circuit breaker attributes a whole trade's PnL to its *entry* day.

### D8. Leverage — **PREMATURE**

Leverage averages 6.3× (max 14×) on a rule set whose gross expectancy is statistically
indistinguishable from zero. The brief is explicit: positive expectancy must be
established *before* aggressive leverage. Sizing itself is implemented sanely
(risk-based, margin-capped, liquidation-aware, 0 liquidations, only 6/121 trades
size-capped) — the objection is to applying it at all at this stage.

---

## E. Trade-level and forensic analysis · SIMULATED-ONLY

Full per-trade log: `reports/august-2026/trades.csv` on the PR #2 branch (121 rows × 28
columns, including signal/entry/exit timestamps, stop, liq price, qty, notional, leverage,
margin, fees, funding, gross/net PnL, R multiple, MFE/MAE in R, bars held, exit reason).

### Exit-reason distribution

| Exit reason | n | % | Net | Avg R |
| --- | --- | --- | --- | --- |
| stop | 43 | 35.5 | −1147.68 | **−1.40** |
| signal_exit | 30 | 24.8 | −364.35 | −0.53 |
| target2 | 23 | 19.0 | +560.67 | +1.28 |
| breakeven_stop | 21 | 17.4 | +92.34 | +0.21 |
| time_stop | 4 | 3.3 | +93.97 | +1.00 |
| liquidation | 0 | 0 | — | — |

### Losing-trade forensics (71 losers, avg −1.11 R)

| Category | Share | Evidence |
| --- | --- | --- |
| **Cost/slippage destroyed the edge** | **dominant, all trades** | −0.254 R fee on a −0.315 R net expectancy; frictionless run is +0.030 R |
| Stop too tight relative to costs | 43 stop-outs | stops realise −1.40 R vs −1.00 R nominal |
| Early-exit problem | 30 signal exits, −0.53 R avg | exit rules fire while the trade is alive but not yet resolved |
| Weak/correlated confluence | structural | e.g. `squeeze_on` and `bb_width_rank<0.5` measure the same compression; counted as two conditions |
| Wrong market regime | **UNKNOWN** | cannot be attributed — no regime classifier exists |
| Normal statistical loss | **UNKNOWN** | not separable from the above at n=6/strategy |

Losers reached a mean MFE of **+0.35 R** before failing (winners: +0.97 R), i.e. most losers
never worked — they were not "good trades that gave back profit". That argues against
blaming exit management and for blaming entry quality and cost drag.

**The brief asks for per-loss classification frequencies. These cannot be produced
honestly:** with 0–18 trades per strategy, category frequencies would be noise, and no
regime classifier exists to populate the regime categories. Marked **UNKNOWN**.

### Winning-trade analysis (50 winners, avg +0.82 R)

Winners exit overwhelmingly at `target2` (+1.28 R avg) or as break-even stops (+0.21 R).
The payoff distribution is compressed: max +1.74 R, min −1.85 R. **No outlier trade carries
the result** — there is no fat right tail, which is itself a warning for a trend/breakout
portfolio: the scaled-target structure (50 % off at 1 R, break-even stop behind) caps the
winners that are supposed to pay for the losers. `mean MFE 0.61 R` vs `mean MAE −0.69 R`
confirms trades die roughly as often as they run.

### Concentration

Not diversified in any meaningful sense: **one symbol (BTC), one 3-week window, one
simulated tape.** Portfolio concentration checks required by the brief are therefore not
answerable. Marked **UNKNOWN**.

### Rejected signals

The engine records `signals` (rule-true bars), `blocked_by_daily_loss`, and skips signals
while a position is open, but the committed report does not persist a rejected-signal
ledger with reasons. Raw vs eligible vs rejected vs expired cannot be fully reconstructed.
**Gap — required by brief §12.**

---

## F. V1 vs V2 — cost-structure correction

V1 baseline preserved untouched (brief §29). V2 changes **only** the cost-facing risk
plumbing; entry and exit rules are byte-identical, so any change is attributable to costs
alone. Averaged over 8 independent simulated tapes at baseline costs:

| Variant | Trades | Stop % | **Fee drag R** | Exp R | Win % | PF |
| --- | --- | --- | --- | --- | --- | --- |
| **V1 BASELINE (untouched)** | 126 | 0.55 | **0.247** | −0.317 | 40.7 | 0.51 |
| V2a stop ×2, 2 targets | 125 | 0.74 | 0.165 | −0.187 | 40.7 | 0.65 |
| V2b stop ×2, 1 target | 124 | 0.75 | 0.165 | −0.181 | 32.0 | 0.68 |
| V2c stop ×4, 1 target | 122 | 1.14 | 0.106 | −0.128 | 31.5 | 0.70 |
| **V2d stop ×6, 1 target** | 120 | 1.53 | **0.080** | **−0.096** | 31.4 | 0.71 |

**Fee drag −68 %; expectancy +0.221 R — almost exactly the recovered cost.** This confirms
the diagnosis: the V1 loss is mechanical cost, not rule quality. Note the win rate *falls*
(40.7 % → 31.4 %) while profit factor *rises* (0.51 → 0.71) — a textbook illustration of the
brief's own §35 warning that win rate alone proves nothing.

**The residual −0.096 R is expected and must not be read as a surviving defect:** the
simulated tape is a driftless random walk, so the theoretical ceiling for any rule set on
it is 0.00 R minus slippage. **V2 is not validated as profitable — only as
cost-repaired.** Whether any of these strategies has real edge is still **UNKNOWN**.

---

## G. Robustness

| Test | Status | Result |
| --- | --- | --- |
| Look-ahead / truncation invariance | **DONE** | PASS — 0 mismatches, all features, all 20 strategies |
| Cost sensitivity (6 points) | **DONE** | Edge inverts between 0.00 % and 0.02 % fee |
| Tape stability (12 seeds) | **DONE** | **0/12** tapes positive; mean −0.320 R, std 0.063 |
| Baseline reproducibility | **DONE** | Bit-for-bit, 121/121 trades |
| Slippage stress | **DONE** | −0.315 → −0.482 R at 0.05 % slippage |
| Out-of-sample | **NOT DONE** | No untouched OOS period exists |
| Walk-forward | **NOT DONE** | 21 trading days is too short to roll |
| Parameter neighbourhood | **NOT DONE** | Requires real data to be meaningful |
| Monte Carlo / bootstrap | **NOT DONE** | n too small |
| Multi-symbol | **NOT DONE** | BTC only |

The 12-seed result deserves emphasis: expectancy is **stable at −0.32 R with std 0.063 and
not one positive tape**. That stability is itself the proof that the loss is a deterministic
cost drag rather than bad luck.

---

## H. Final ranking

**Ranking the 20 strategies on performance would be malpractice at n=0–18 on simulated
data, and is deliberately refused.** The defensible ranking is by *structural readiness*:

| Tier | Strategies | Rationale |
| --- | --- | --- |
| **1 — testable once costs fixed** | L01, S01, L04, S04, L05, L07, S07, S02, S03, S06, L02 | Produce enough signals to reach 100 trades within ~4–12 months of one symbol |
| **2 — need signal-rate repair first** | L03, L06, L10, S10, S08 | 2–10 trades in 21 days; need multi-symbol or a confluence gate |
| **3 — structurally broken** | **L08, L09, S05, S09** | 0 trades. Conditions cannot co-occur. Must be rebuilt before any test |

---

## I. Correction plan

**Priority 1 — blocking (do before any further backtesting)**

1. **Fix the cost/stop mismatch.** Target fee drag ≤ 0.05 R. Options, in order of
   preference: maker (post-only) entries and limit take-profits; a single target instead of
   two (3 fee legs → 2); stop distance ≥ 2 % of price. Add a hard pre-trade rule rejecting
   any setup whose `stop_distance / price` is too small to clear costs at the configured
   fee tier.
2. **Add weighted confluence to the schema.** Add `weight` per condition and
   `min_confluence` per strategy; normalise to 0–100 %; keep a separate **mandatory**
   block that a high score can never override, plus explicit hard vetoes. This is a
   schema change to `spec.py` + `rules.py`, and it is what unlocks the sample size.
3. **Add a market-regime classifier** and a per-strategy regime-compatibility rule, so
   mean-reversion cannot fire into a strong trend and breakouts cannot fire into chop.

**Priority 2 — required for a valid verdict**

4. Acquire real Binance USDⓈ-M data on a machine with network access
   (`python -m btcscalp fetch` already implements this correctly).
5. Expand the universe beyond BTC, using the symbol list **as it existed** in each period
   (survivorship control), and record listing/delisting dates.
6. Add funding-rate and open-interest history so the 9 strategies with derivatives filters
   are tested **as specified** rather than with those filters silently disabled.
7. Split development / validation / untouched OOS chronologically; add walk-forward.
8. Persist a rejected-signal ledger (raw / eligible / rejected / expired / executed).

**Priority 3 — cleanups**

9. **MERGE** the 10 mirror pairs into 10 direction-parameterised strategies.
10. **REBUILD** L08, L09, S05, S09 (zero signals).
11. Fix the three engine defects in §D7; de-duplicate correlated conditions
    (`squeeze_on` vs `bb_width_rank`) so they stop counting as independent confirmations.
12. Re-baseline only after 1–3 are done, then re-run this audit.

**Deferred:** leverage tuning. Not until positive net expectancy is demonstrated on real
data, out-of-sample.

---

## J. Data & methodology manifest

| Item | Value |
| --- | --- |
| Audit subject | branch `copilot/fix-github-actions-job` @ `8259d6a` (PR #2) |
| Data source | **SIMULATED** — `btcscalp.data.synthetic_ohlcv`, seed 314, deterministic |
| Real market data | **NOT AVAILABLE** — all exchange/data hosts firewall-blocked |
| Symbol | `SIM-BTCUSDT` (BTC only) |
| Base interval | 5m; strategies run on 5m and 15m; HTF context 1h |
| Data window | 2026-07-15 → 2026-08-21 (10 944 bars); trading window 2026-08-01 → 2026-08-22 |
| Dataset fingerprint | `d03ea5ba7cdbfe2d` |
| Fees | 0.05 % taker per side (Binance USDⓈ-M VIP0) — **assumption** |
| Slippage | 0.02 % (×2 at weekends) — **assumption** |
| Funding | constant 0.01 % / 8 h at 00/08/16 UTC — **assumption**, real history unavailable |
| Maintenance margin | 0.4 % (BTCUSDT tier 1), isolated margin |
| Account | 1 000 USDT per strategy, 2–2.5 % risk, 6 % daily-loss breaker |
| Execution | signal on closed bar → fill at next bar open; stop beats target in the same fine bar |
| Timezone | UTC throughout, tz-naive after normalisation |
| Environment | Python 3, pandas 3.0.5, numpy 2.5.2, PyYAML 6.0.3; 55/55 project tests pass |

---

## K. Limitations

1. **No real-market result of any kind is reported.** Every performance number is from a
   deterministic random walk. It cannot show whether any strategy has edge.
2. The frictionless control returning ≈0.00 R is the *expected* null on a random walk and
   is evidence about the **engine**, not about the strategies.
3. No OOS, walk-forward, parameter-neighbourhood, Monte-Carlo, or multi-symbol testing.
4. Funding and open-interest filters were inactive; 9 strategies were not tested as written.
5. Per-loss category frequencies, regime attribution, portfolio-concentration analysis, and
   the rejected-signal ledger are **UNKNOWN** — not computable from available data.
6. Sharpe / Sortino / Calmar deliberately omitted: at n=6 per strategy they would mislead.
7. Only this repository was used. No other conversation informed any conclusion.

---

## CROSS-CHAT MASTER HANDOFF

**Conversation/topic:** `aeyea59ai-hub/ggt` — 20 BTC intraday leveraged strategies
(`btcscalp`), full audit + backtest attempt.

1. **Strategies discovered:** 20 — `L01–L10` long, `S01–S10` short. BTC-only, 5m/15m,
   ATR/swing stops, two scaled targets, break-even at 1 R, 8–15× leverage, 2–2.5 % risk.
2. **Strategies tested:** 20/20, but **on SIMULATED data only**. Real Binance backtest
   **NOT EXECUTED** — every exchange/data host is firewall-blocked in this environment.
3. **Trades per strategy:** median **6**, max **18** (`L01`), min **0**
   (`L08`,`L09`,`S05`,`S09`). Total 121. **0/20 reach the 100-trade floor.**
4. **Best three / worst three:** **REFUSED.** At n=0–18 on a random walk, any ranking is
   noise. The committed report's "best = L03" rests on **4 trades**.
5. **Recommended DELETE:** none on evidence.
6. **Recommended REBUILD:** `L08`, `L09`, `S05`, `S09` — zero signals; conditions cannot
   co-occur.
7. **Recommended MERGE:** all 10 mirror pairs (`L0n`↔`S0n`) → 10 direction-parameterised
   strategies.
8. **Recommended KEEP:** none yet — all **INSUFFICIENT EVIDENCE**.
9. **Main design errors:**
   - **Fee/stop mismatch (fatal, transfers to real data).** Fees = **−0.254 R/trade**;
     gross edge **+0.030 R**; net **−0.315 R**. Notional/risk = 254×, stop ≈0.39 % of
     price, 3 fee legs. A ~0.4 %-stop scalp cannot clear VIP-0 taker fees.
   - **Rigid AND-conjunction** starves the sample: 327 strict-AND bars vs 10 133 at ≥75 %
     confluence (**31×**). Schema has **no `weight`/`min_confluence`** — the brief's
     confluence model is inexpressible in V1.
   - **No market-regime gate.**
   - No OOS / walk-forward split; leverage applied before expectancy proven.
   - Stops realise **−1.40 R**, not −1.00 R (slippage + fees). Break-even win rate 57.6 %
     vs actual 41.3 %.
   - Correlated conditions double-counted as independent confirmations.
10. **Best improvements found:** V2 (stop ×6, single target) cuts fee drag
    **0.247 R → 0.080 R (−68 %)** and lifts expectancy **+0.221 R** with entry rules
    untouched. Rule quality was never the primary problem.
11. **Best / worst regimes:** **UNKNOWN** — no regime classifier exists.
12. **Best confluence range:** **UNKNOWN** — no confluence scoring exists. Available
    opportunity at ≥75 % is 31× the strict-AND rate.
13. **Data limitations:** no real Binance data; no funding history; no OI history; BTC only;
    21 trading days; one simulated tape as the committed baseline.
14. **Methodology limitations:** no OOS, no walk-forward, no parameter-neighbourhood test,
    no Monte-Carlo, no multi-symbol, no rejected-signal ledger.
15. **OOS results:** **NOT PERFORMED.**
16. **Walk-forward results:** **NOT PERFORMED.**
17. **Robustness that WAS performed:** 12-seed stability → **0/12 positive**, mean
    **−0.320 R**, std 0.063 (stable ⇒ deterministic cost drag, not variance). Cost
    sensitivity → edge inverts between 0.00 % and 0.02 % fee. Baseline reproduces
    **bit-for-bit**.
18. **Look-ahead:** **NONE DETECTED** — truncation-invariance test, 0 mismatches across all
    features and all 20 entry-signal series. Fractal pivots, RSI divergence, opening ranges
    and HTF EMAs are all correctly delayed. **This codebase's causality is a genuine
    strength worth carrying into any merged result.**
19. **Final ranking:** by structural readiness, not performance —
    Tier 1 (testable once costs fixed): L01,S01,L04,S04,L05,L07,S07,S02,S03,S06,L02 ·
    Tier 2 (need signal-rate repair): L03,L06,L10,S10,S08 ·
    Tier 3 (broken): L08,L09,S05,S09.
20. **Unique ideas worth preserving:**
    - The **truncation-invariance look-ahead test** — a cheap, general, reusable proof of
      causality that most backtest stacks lack. Reusable across any AI's strategy code.
    - **Expressing fee drag in R units** (`notional/risk × fee × legs`) as a *pre-trade
      admissibility filter*: it decides whether a stop distance is economically viable
      **before** any backtest is run, and is data-independent.
    - Strategies-as-data (YAML) with a closed operator set and no `eval`, which makes a
      strategy file structurally incapable of peeking at future bars.
    - Dataset SHA-256 fingerprinting to bind a report to its exact input.
    - Honest, prominent simulated-data labelling in the original report — the prior work
      did **not** fabricate results, and that should be recorded to its credit.

**One-line verdict:** the engine is trustworthy and verifiably look-ahead-free; the
strategy economics are not viable as written; no strategy can be kept or deleted on
evidence until the cost structure is repaired and a real multi-symbol Binance backtest of
≥100 trades per strategy is run.

---

### Reproducing this audit

The audit subject lives on the PR #2 branch; the scripts live here:

```bash
git worktree add --detach /tmp/src origin/copilot/fix-github-actions-job
pip install -r /tmp/src/requirements.txt

export BTCSCALP_ROOT=/tmp/src
python audit/lookahead_test.py             # causality proof
python audit/cost_and_tape_robustness.py   # cost sweep + 12-seed stability
python audit/sample_size_and_costs.py      # sample gap + fee arithmetic
python audit/conjunction_collapse.py       # AND-collapse vs confluence gate
python audit/v1_vs_v2.py                   # cost-structure correction
```
