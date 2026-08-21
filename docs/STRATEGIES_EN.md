# The 20 strategies - full catalogue

Generated from `strategies/**/*.yaml`. Whatever is written here is literally what
the backtester executes - the documentation cannot drift from the code.

**How to read a strategy**

* `entry.all` - every condition must be true on the **closed** candle.
* `entry.any` - at least one of them must be true.
* `entry.none` - a veto: if any of these is true the setup is skipped.
* The order is filled at the **open of the next candle**, never at the signal candle's close.
* `R` = the distance from entry to stop. A 2R target is twice that distance.
* `x[1]` means "the value on the previous candle".


## Index

| # | name | side | tf | family |
|---|---|---|---|---|
| `L01` | Fibonacci Golden Pocket pullback (long) | long | 15min | fibonacci |
| `L02` | VWAP reclaim in an uptrend (long) | long | 5min | vwap |
| `L03` | UTC opening-range breakout (long) | long | 15min | breakout |
| `L04` | Previous-day low liquidity sweep and reclaim (long) | long | 15min | liquidity |
| `L05` | RSI bullish divergence at the lower Bollinger band (long) | long | 15min | momentum-reversal |
| `L06` | MACD zero-line cross with ADX trend confirmation (long) | long | 15min | trend-momentum |
| `L07` | Supertrend flip with volume expansion (long) | long | 5min | trend-following |
| `L08` | Bollinger/Keltner squeeze breakout (long) | long | 15min | volatility-breakout |
| `L09` | Pivot S1 bounce with higher-timeframe trend (long) | long | 15min | pivot-levels |
| `L10` | Break of structure with Fibonacci extension targets (long) | long | 15min | fibonacci |
| `S01` | Fibonacci Golden Pocket rejection (short) | short | 15min | fibonacci |
| `S02` | VWAP loss and rejection in a downtrend (short) | short | 5min | vwap |
| `S03` | UTC opening-range breakdown (short) | short | 15min | breakout |
| `S04` | Previous-day high sweep and rejection - bull trap (short) | short | 15min | liquidity |
| `S05` | RSI bearish divergence at the upper Bollinger band (short) | short | 15min | momentum-reversal |
| `S06` | MACD zero-line cross down with ADX confirmation (short) | short | 15min | trend-momentum |
| `S07` | Supertrend flip down with volume expansion (short) | short | 5min | trend-following |
| `S08` | Bollinger/Keltner squeeze breakdown (short) | short | 15min | volatility-breakout |
| `S09` | Pivot R1 rejection under the higher-timeframe trend (short) | short | 15min | pivot-levels |
| `S10` | Break of structure with Fibonacci extension targets (short) | short | 15min | fibonacci |

---

## L01 - Fibonacci Golden Pocket pullback (long)

**Basis:** Classic Fibonacci retracement trading: after an impulse leg up, price retraces into the 0.618-0.786 "golden pocket" of that leg and continues in the direction of the trend. Crypto adaptation: the swing leg is detected mechanically (3-bar fractal, confirmed 3 bars later - never repainted), the trend filter is the 200 EMA on the 15m plus the 1h EMA200, and invalidation is placed beyond the 0.786 instead of "below the low", because BTC routinely wicks 0.1-0.5% past obvious levels to hunt stops.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | fibonacci |
| session (UTC) | 01-22 |
| stop | below `fib_786` by 0.3 x ATR |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 24 candles |
| max leverage | 10x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - fib_dir == 1 — last confirmed leg was low -> high
  - close > ema200 — 15m trend is up
  - close > ema200_htf — 1h trend is up
  - touched_golden_pocket == 1 — this bar traded inside 0.618-0.786
  - close > fib_618 — and closed back above the 0.618
  - rsi14 > 40
  - funding_rate_bp < 8  _(optional)_ — skip when longs are crowded
- **ANY of:**
  - bull_engulf == 1
  - hammer == 1
  - is_bull_bar == 1

**Early exit conditions**

- **ANY of:**
  - close crosses below ema50 — structure lost

**Step-by-step playbook**

1. Context: on the 15m chart price must be above both the 15m EMA200 and the 1h EMA200. If not, this setup does not exist today.
2. Draw the Fibonacci from the last confirmed swing low to the last confirmed swing high (the bot uses a 3-bar fractal, so a swing is only valid 3 candles after it printed).
3. Trigger: a 15m candle trades inside 0.618-0.786 AND closes back above the 0.618, with a bullish body / engulfing / hammer.
4. Entry: market buy at the OPEN of the next 15m candle (00, 15, 30 or 45 of the hour). Do not chase mid-candle.
5. Stop: 0.3 x ATR(14) below the 0.786 level. Take profit: 50% at 1R, 50% at 2R; move the stop to breakeven once 1R is paid, then trail 2 x ATR.
6. Time exit: if the trade is not resolved within 24 candles (6 hours), close it at market - a pullback that has not continued has failed.
7. Position size: risk 2% of the account. Leverage is whatever makes that risk fit (cap 10x); with an ATR-wide stop this is usually 3-8x.

---

## L02 - VWAP reclaim in an uptrend (long)

**Basis:** Institutional VWAP-reversion trading: intraday price that reclaims the session VWAP from below, while the trend is up, tends to continue toward the highs because VWAP is the benchmark large desks defend. Crypto adaptation: there is no exchange session, so VWAP is anchored to 00:00 UTC (the universal crypto daily boundary) and the setup is restricted to the London/New York hours where the volume that makes VWAP meaningful actually exists.

| field | value |
|---|---|
| side | long |
| timeframe | 5min |
| family | vwap |
| session (UTC) | 07-21 (Mon-Fri) |
| stop | 1.2 x ATR below entry |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | 2.5×ATR after 1R |
| time stop | 36 candles |
| max leverage | 15x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - close crosses above vwap — reclaim of the daily VWAP
  - ema50 > ema200 — intraday trend is up
  - close > ema50_htf — 1h structure is up
  - vol_ratio >= 1.2 — the reclaim needs participation
  - rsi14 > 50
- **NONE of:**
  - atr_pct > 1.2 — skip news-driven volatility spikes

**Early exit conditions**

- **ANY of:**
  - close crosses below vwap — reclaim failed

**Step-by-step playbook**

1. Only between 07:00 and 20:00 UTC, Monday-Friday. Outside those hours VWAP is a line drawn on nothing.
2. Context: EMA50 above EMA200 on the 5m and price above the 1h EMA50.
3. Trigger: a 5m candle closes above the daily VWAP after having been below it, on volume at least 1.2x the 20-bar average, RSI above 50.
4. Entry: market buy at the open of the next 5m candle. Skip the signal if ATR is above 1.2% of price (that is a news candle, not a trend).
5. Stop: 1.2 x ATR(14) below entry. Targets: 50% at 1R, 50% at 2R, breakeven after 1R, then trail 2.5 x ATR.
6. Hard exits: a 5m close back below VWAP, or 36 candles (3 hours) in the trade.
7. Risk 2% of the account, leverage cap 15x.

---

## L03 - UTC opening-range breakout (long)

**Basis:** Opening Range Breakout (Toby Crabel / Mark Fisher ACD): the first hour of the session defines a range, and a break of that range with expanding volume tends to run. Crypto adaptation: the "session open" is 00:00 UTC because that is where every exchange and charting platform starts the daily candle, so the opening range is 00:00-01:00 UTC; the breakout is only traded once the range window has closed and only while ADX confirms there is a trend to break into.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | breakout |
| session (UTC) | 01-19 (Mon-Fri) |
| stop | lowest low of the last 4 candles +/- 0.25 x ATR |
| targets | 50% @ 1R, 50% @ 2.5R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 20 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - close crosses above or0_high — first close above the 00-01 UTC range
  - vol_z >= 1.0 — breakout needs a volume expansion
  - adx14 >= 18
  - close > vwap — above the daily volume benchmark
  - oi_change_pct > 0  _(optional)_ — rising OI = new money

**Early exit conditions**

- **ANY of:**
  - close < or0_high — breakout failed back inside the range

**Step-by-step playbook**

1. At 01:00 UTC mark the high and low of the 00:00-01:00 UTC hour. That box is your range for the whole day.
2. Trigger: the first 15m candle that CLOSES above the range high, with a volume z-score >= 1, ADX >= 18 and price above the daily VWAP.
3. Entry: market buy at the open of the next 15m candle. Only one attempt per day - if it fails, the box is done.
4. Stop: below the lowest low of the last 4 candles minus 0.25 x ATR (this is usually just inside the range).
5. Targets: 50% at 1R, 50% at 2.5R, breakeven after 1R, trail 2 x ATR.
6. Exits: a 15m close back inside the range, or 20 candles (5 hours), whichever comes first.
7. Weekdays only. Risk 2.5%, leverage cap 12x.

---

## L04 - Previous-day low liquidity sweep and reclaim (long)

**Basis:** Stop-hunt / liquidity-sweep reversal (Wyckoff spring, "turtle soup" in Linda Raschke's Street Smarts). Resting stop-loss and liquidation orders pile up just under the obvious previous-day low; price is pushed through them, the orders are filled, and price snaps back. Crypto adaptation: this is far more frequent than in equities because leverage clusters are public (liquidation heatmaps) and the market is 24/7 - so the level to sweep is the previous UTC day low, and the entry requires a close back ABOVE the level in the same candle, not just a wick.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | liquidity |
| session (UTC) | 24/7 |
| stop | lowest low of the last 3 candles +/- 0.35 x ATR |
| targets | 40% @ 1R, 60% @ 2R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1.5R |
| time stop | 16 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - sweep_pdl == 1 — wick below the prior day low then close above it
  - close > prev_day_low
  - lower_wick_ratio >= 0.3 — rejection wick
  - rsi14 > 25
  - funding_rate_bp < 0  _(optional)_ — shorts crowded = better fuel
- **ANY of:**
  - hammer == 1
  - bull_engulf == 1
  - is_bull_bar == 1

**Early exit conditions**

- **ANY of:**
  - close < prev_day_low — the sweep was a real breakdown

**Step-by-step playbook**

1. Every day at 00:00 UTC write down yesterday's low. That single number is the whole setup.
2. Trigger: a 15m candle wicks BELOW yesterday's low but CLOSES back above it, with a lower wick at least 30% of the candle range.
3. Entry: market buy at the open of the next 15m candle.
4. Stop: below the low of the last 3 candles minus 0.35 x ATR - i.e. below the sweep wick, not at it.
5. Targets: 40% at 1R, 60% at 2R (the natural magnet is the day's VWAP, then yesterday's high).
6. Invalidation: any 15m close back below yesterday's low - the level really did break. Time stop 16 candles (4 hours).
7. This setup fires at any hour, including weekends, because liquidations do not sleep. Risk 2.5%, leverage cap 12x.

---

## L05 - RSI bullish divergence at the lower Bollinger band (long)

**Basis:** Momentum-divergence reversal (Cardwell / Elder): price prints a lower low while RSI prints a higher low, meaning the selling force is decreasing; combined with a touch of the lower Bollinger band (a 2-sigma statistical extreme) it marks exhaustion. Crypto adaptation: plain "RSI below 30 = buy" is the single most misapplied rule in crypto - BTC can hold RSI under 30 for days in a downtrend - so oversold alone is NOT an entry here; the divergence must be confirmed by a swing low that is 3 bars old, which makes the signal late but real.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | momentum-reversal |
| session (UTC) | 24/7 |
| stop | lowest low of the last 5 candles +/- 0.4 x ATR |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | no |
| time stop | 20 candles |
| max leverage | 8x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - rsi_div_bull == 1 — confirmed higher RSI low vs lower price low
  - bb_lower is within N*ATR of close 0.8 — price is at the 2-sigma band
  - rsi14 < 48
  - close > low — not closing on the lows
- **ANY of:**
  - hammer == 1
  - bull_engulf == 1
  - close > bb_lower

**Early exit conditions**

- **ANY of:**
  - close crosses above bb_upper — reached the opposite band
  - rsi14 > 70

**Step-by-step playbook**

1. Wait for price to make a new local low that is at or below the lower Bollinger band (20, 2).
2. Compare the RSI(14) reading at that low with the RSI at the previous swing low. It must be HIGHER while price is LOWER. The swing is only valid 3 candles after it printed.
3. Trigger candle: closes off its low, ideally a hammer or bullish engulfing, RSI still below 48.
4. Entry: market buy at the open of the next 15m candle.
5. Stop: below the lowest low of the last 5 candles minus 0.4 x ATR.
6. Targets: 50% at 1R, 50% at 2R. Free exits: a close above the upper Bollinger band or RSI above 70. Time stop 20 candles (5 hours).
7. This is a counter-trend trade: risk 2%, leverage cap 8x - lower than the trend strategies on purpose.

---

## L06 - MACD zero-line cross with ADX trend confirmation (long)

**Basis:** Appel's MACD used the way it was designed - the zero-line cross (not the signal line) marks the moment the fast EMA overtakes the slow EMA, i.e. a genuine trend change - filtered by Wilder's ADX so it is only taken when a trend actually exists. Crypto adaptation: MACD signal-line crosses fire dozens of times a day on BTC and are pure noise, so only the zero-line cross is traded, ADX must be >= 20 with +DI above -DI, and the trade is time-capped because intraday BTC trends decay quickly.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | trend-momentum |
| session (UTC) | 06-22 |
| stop | 1.5 x ATR below entry |
| targets | 40% @ 1R, 60% @ 2.5R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 32 candles |
| max leverage | 10x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - macd crosses above 0 — fast EMA overtakes slow EMA
  - macd_hist > 0
  - adx14 >= 20 — a trend exists
  - di_plus > di_minus
  - close > ema50
  - vol_ratio >= 1.0

**Early exit conditions**

- **ANY of:**
  - macd crosses below macd_signal — momentum rolled over

**Step-by-step playbook**

1. Chart: 15m, MACD(12,26,9) plus ADX(14). Trade only between 06:00 and 21:00 UTC.
2. Trigger: the MACD line crosses from below zero to above zero (histogram positive), ADX >= 20, +DI above -DI, price above EMA50, volume at least average.
3. Entry: market buy at the open of the next 15m candle.
4. Stop: 1.5 x ATR(14) below entry.
5. Targets: 40% at 1R, 60% at 2.5R; breakeven after 1R and then a 2 x ATR trail - this is a trend trade, let it run.
6. Exits: MACD crossing back below its signal line, or 32 candles (8 hours).
7. Risk 2%, leverage cap 10x.

---

## L07 - Supertrend flip with volume expansion (long)

**Basis:** Supertrend (ATR-band trend follower, Olivier Seban) flipping from red to green is a mechanical, non-repainting trend-change signal. Crypto adaptation: on a 5m BTC chart Supertrend flips constantly in chop, so the flip is only accepted when it comes with a volume expansion (>=1.3x the 20-bar average) and agrees with the 1h EMA50 - i.e. the fast signal must be endorsed by a slower clock.

| field | value |
|---|---|
| side | long |
| timeframe | 5min |
| family | trend-following |
| session (UTC) | 06-22 |
| stop | 1.2 x ATR below entry |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 48 candles |
| max leverage | 15x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - st_dir crosses above 0 — Supertrend flips to bullish
  - vol_ratio >= 1.3
  - close > ema50_htf — agrees with the 1h trend
  - rsi14 > 50
- **NONE of:**
  - is_weekend == 1 — thin weekend books produce fake flips

**Early exit conditions**

- **ANY of:**
  - st_dir crosses below 0 — Supertrend flipped back

**Step-by-step playbook**

1. Chart: 5m with Supertrend(10, 3). Trade 06:00-21:00 UTC, weekdays only.
2. Trigger: the Supertrend line flips below price (red to green) on a candle whose volume is >= 1.3x the 20-bar average, price above the 1h EMA50, RSI above 50.
3. Entry: market buy at the open of the next 5m candle.
4. Stop: 1.2 x ATR(14) below entry (usually just under the Supertrend line).
5. Targets: 50% at 1R, 50% at 2R, breakeven after 1R then trail 2 x ATR.
6. Exit immediately if the Supertrend flips back to red, or after 48 candles (4 hours).
7. Risk 2%, leverage cap 15x. This one produces the most signals - respect the daily loss limit.

---

## L08 - Bollinger/Keltner squeeze breakout (long)

**Basis:** The TTM Squeeze (John Carter): when the Bollinger Bands contract INSIDE the Keltner Channels, volatility is compressed and the release usually produces a fast directional move. Crypto adaptation: BTC compresses most often during the Asian session and releases on the London/NY open, so the squeeze is measured on 15m but only traded from 06:00 UTC onward, and the release must be a close outside the upper band on above-average volume - not merely the squeeze ending.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | volatility-breakout |
| session (UTC) | 06-21 |
| stop | 1.5 x ATR below entry |
| targets | 50% @ 1.5R, 50% @ 3R |
| breakeven | 1R |
| trailing stop | 2.5×ATR after 1.5R |
| time stop | 24 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - squeeze_on[1] == 1 — previous bar was still compressed
  - close crosses above bb_upper — release to the upside
  - vol_z >= 1.0
  - ema9 > ema21
  - bb_width_rank < 0.5 — volatility still historically low

**Early exit conditions**

- **ANY of:**
  - close crosses below bb_mid — back to the mean = move is over

**Step-by-step playbook**

1. Chart: 15m with Bollinger(20,2) and Keltner(20,1.5). The squeeze is ON while the Bollinger bands sit inside the Keltner channels.
2. Trigger: the FIRST candle after a squeeze that closes above the upper Bollinger band, volume z-score >= 1, EMA9 above EMA21.
3. Entry: market buy at the open of the next 15m candle. Between 06:00 and 20:00 UTC only.
4. Stop: 1.5 x ATR(14) below entry.
5. Targets: 50% at 1.5R, 50% at 3R - squeeze releases are the one setup worth holding for a bigger multiple; trail 2.5 x ATR after 1.5R.
6. Exit: a close back below the Bollinger midline, or 24 candles (6 hours).
7. Risk 2.5%, leverage cap 12x.

---

## L09 - Pivot S1 bounce with higher-timeframe trend (long)

**Basis:** Floor-trader pivot points: P = (H+L+C)/3 of the previous session, S1 = 2P - H. S1 is the first statistically significant support of the day and is used as a bounce level when the higher-timeframe trend is up. Crypto adaptation: the "previous session" is the previous 00:00-24:00 UTC day (there is no exchange close), and price must actually TRADE at S1 and close back above it - in a 24/7 market levels are pierced far more often than they are respected exactly.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | pivot-levels |
| session (UTC) | 01-22 |
| stop | lowest low of the last 4 candles +/- 0.3 x ATR |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | no |
| time stop | 20 candles |
| max leverage | 10x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - pivot_s1 is touched by the bar — the bar's range covers S1
  - close > pivot_s1 — closed back above it
  - close > ema50_htf — 1h trend still up
  - rsi14 between [30, 60]
  - lower_wick_ratio >= 0.25
- **NONE of:**
  - close < pivot_s2 — S1 already failed

**Early exit conditions**

- **ANY of:**
  - close crosses above pivot_p — mean reversion to the pivot done

**Step-by-step playbook**

1. At 00:00 UTC compute the pivots from yesterday's H/L/C: P = (H+L+C)/3, S1 = 2P - H, S2 = P - (H-L). Draw S1 and P on the chart.
2. Context: price must still be above the 1h EMA50 - S1 bounces in a downtrend are how accounts die.
3. Trigger: a 15m candle whose range touches S1 but which closes above S1, with a lower wick >= 25% of the range and RSI between 30 and 60.
4. Entry: market buy at the open of the next 15m candle.
5. Stop: below the low of the last 4 candles minus 0.3 x ATR.
6. Targets: 50% at 1R, 50% at 2R; the natural target is the pivot P itself - the trade auto-closes on a close above P.
7. Skip the setup entirely if price is already below S2. Time stop 20 candles. Risk 2%, leverage cap 10x.

---

## L10 - Break of structure with Fibonacci extension targets (long)

**Basis:** Measured-move / break-of-structure trading: when price closes above the last confirmed swing high, the up leg is assumed to repeat, and the 1.272 and 1.618 Fibonacci extensions of that leg become the objective targets (1.272 = sqrt of 1.618). Crypto adaptation: because BTC produces frequent one-candle fake breakouts, the break must CLOSE above the swing high with above-average volume and ADX >= 18, and the stop goes under the retracement low that produced the break rather than a fixed percentage.

| field | value |
|---|---|
| side | long |
| timeframe | 15min |
| family | fibonacci |
| session (UTC) | 01-21 |
| stop | lowest low of the last 6 candles +/- 0.25 x ATR |
| targets | 50% @ 1.2R, 50% @ 2.5R |
| breakeven | 1R |
| trailing stop | 2.5×ATR after 1.2R |
| time stop | 28 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - fib_dir == 1 — the reference leg is an up leg
  - close crosses above fib_leg_high — break of the leg high
  - vol_ratio >= 1.2
  - adx14 >= 18
  - close > vwap
  - oi_change_pct > 0  _(optional)_ — rising OI confirms real breakout

**Early exit conditions**

- **ANY of:**
  - close crosses below ema21 — momentum gone

**Step-by-step playbook**

1. Identify the last confirmed up leg (swing low -> swing high). Draw the Fibonacci extensions: 1.272 and 1.618 projected from that leg.
2. Trigger: a 15m candle CLOSES above the swing high, volume >= 1.2x average, ADX >= 18, price above the daily VWAP.
3. Entry: market buy at the open of the next 15m candle.
4. Stop: below the lowest low of the last 6 candles minus 0.25 x ATR (that is the pullback that launched the break).
5. Targets: the engine books 50% at 1.2R and 50% at 2.5R; on your chart those correspond closely to the 1.272 and 1.618 extensions - use whichever is nearer to a round number/liquidity cluster.
6. Exit: close below EMA21, or 28 candles (7 hours).
7. Risk 2.5%, leverage cap 12x.

---

## S01 - Fibonacci Golden Pocket rejection (short)

**Basis:** The mirror of the classic Fibonacci retracement trade: after an impulse leg down, price retraces into the 0.618-0.786 golden pocket of that leg and the downtrend resumes. Crypto adaptation: shorts are structurally different from longs on a perpetual - you are paid funding when the crowd is long, and stop hunts above obvious highs are the norm, so the invalidation sits beyond the 0.786 plus an ATR buffer and the optional funding filter prefers taking the short when longs are crowded (funding > +0.005% per 8h).

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | fibonacci |
| session (UTC) | 01-22 |
| stop | above `fib_786` by 0.3 x ATR |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 24 candles |
| max leverage | 10x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - fib_dir == -1 — last confirmed leg was high -> low
  - close < ema200 — 15m trend is down
  - close < ema200_htf — 1h trend is down
  - touched_golden_pocket == 1 — this bar traded inside 0.618-0.786
  - close < fib_618 — and closed back below the 0.618
  - rsi14 < 60
  - funding_rate_bp > 0.5  _(optional)_ — longs crowded = short fuel
- **ANY of:**
  - bear_engulf == 1
  - shooting_star == 1
  - is_bear_bar == 1

**Early exit conditions**

- **ANY of:**
  - close crosses above ema50 — structure reclaimed

**Step-by-step playbook**

1. Context: price below the 15m EMA200 AND below the 1h EMA200. Shorting above these is fighting the tape.
2. Draw the Fibonacci from the last confirmed swing HIGH down to the last confirmed swing LOW; the golden pocket 0.618-0.786 is your sell zone.
3. Trigger: a 15m candle trades inside the pocket and CLOSES back below the 0.618, with a bearish body / bearish engulfing / shooting star.
4. Entry: market SELL (open short) at the open of the next 15m candle.
5. Stop: 0.3 x ATR ABOVE the 0.786 level. Targets: 50% at 1R, 50% at 2R, breakeven after 1R, then trail 2 x ATR.
6. Time exit: 24 candles (6 hours). Shorts that stall get squeezed - do not marry them.
7. Leverage: cap 10x, risk 2%. Remember you PAY funding if the rate is negative and you RECEIVE it when it is positive.

---

## S02 - VWAP loss and rejection in a downtrend (short)

**Basis:** The mirror of the VWAP reclaim: price that loses the daily VWAP while the trend is down tends to keep trading below it, because VWAP becomes the level short desks defend and long desks are underwater. Crypto adaptation: VWAP is anchored to 00:00 UTC, the trade is restricted to London/NY hours, and an ATR filter removes news candles where the "VWAP loss" is just a spike that snaps straight back and stops you out.

| field | value |
|---|---|
| side | short |
| timeframe | 5min |
| family | vwap |
| session (UTC) | 07-21 (Mon-Fri) |
| stop | 1.2 x ATR above entry |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | 2.5×ATR after 1R |
| time stop | 36 candles |
| max leverage | 15x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - close crosses below vwap — loses the daily VWAP
  - ema50 < ema200 — intraday trend is down
  - close < ema50_htf — 1h structure is down
  - vol_ratio >= 1.2
  - rsi14 < 50
- **NONE of:**
  - atr_pct > 1.2 — skip news-driven spikes

**Early exit conditions**

- **ANY of:**
  - close crosses above vwap — VWAP reclaimed so the thesis is dead

**Step-by-step playbook**

1. Only 07:00-20:00 UTC on weekdays.
2. Context: EMA50 below EMA200 on the 5m and price below the 1h EMA50.
3. Trigger: a 5m candle closes BELOW the daily VWAP after being above it, volume >= 1.2x average, RSI below 50.
4. Entry: market sell at the open of the next 5m candle. Skip if ATR > 1.2% of price.
5. Stop: 1.2 x ATR above entry. Targets: 50% at 1R, 50% at 2R, breakeven after 1R, trail 2.5 x ATR.
6. Hard exits: a 5m close back above VWAP, or 36 candles (3 hours).
7. Risk 2%, leverage cap 15x.

---

## S03 - UTC opening-range breakdown (short)

**Basis:** Opening Range Breakdown - the short side of Crabel/Fisher's ORB. The 00:00-01:00 UTC hour defines the day's initial balance and a close below it with volume expansion tends to extend. Crypto adaptation: the 00:00 UTC anchor replaces the equity session open; downside breaks in crypto are faster than upside ones because leveraged longs get liquidated into them, so the second target is set further away (2.5R) and the trailing stop is looser.

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | breakout |
| session (UTC) | 01-19 (Mon-Fri) |
| stop | highest high of the last 4 candles +/- 0.25 x ATR |
| targets | 50% @ 1R, 50% @ 2.5R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 20 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - close crosses below or0_low — first close below the 00-01 UTC range
  - vol_z >= 1.0
  - adx14 >= 18
  - close < vwap
  - oi_change_pct > 0  _(optional)_ — rising OI = real breakdown

**Early exit conditions**

- **ANY of:**
  - close > or0_low — breakdown failed back inside the range

**Step-by-step playbook**

1. At 01:00 UTC mark the high and low of the 00:00-01:00 UTC hour.
2. Trigger: the first 15m candle that CLOSES below the range low, volume z-score >= 1, ADX >= 18, price below the daily VWAP.
3. Entry: market sell at the open of the next 15m candle. One attempt per day.
4. Stop: above the highest high of the last 4 candles plus 0.25 x ATR.
5. Targets: 50% at 1R, 50% at 2.5R, breakeven after 1R, trail 2 x ATR.
6. Exits: a 15m close back inside the range, or 20 candles (5 hours).
7. Weekdays only. Risk 2.5%, leverage cap 12x.

---

## S04 - Previous-day high sweep and rejection - bull trap (short)

**Basis:** The bull-trap mirror of the turtle-soup / Wyckoff upthrust: buy-stops and short liquidations cluster just above the obvious previous-day high; price is pushed through them, the fuel is consumed, and price falls back. Crypto adaptation: liquidation clusters above the high are visible to everyone on heatmaps, which makes the sweep MORE likely, and the entry demands a close back BELOW the level in the same candle so a genuine breakout is not shorted.

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | liquidity |
| session (UTC) | 24/7 |
| stop | highest high of the last 3 candles +/- 0.35 x ATR |
| targets | 40% @ 1R, 60% @ 2R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1.5R |
| time stop | 16 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - sweep_pdh == 1 — wick above the prior day high then close below it
  - close < prev_day_high
  - upper_wick_ratio >= 0.3 — rejection wick
  - rsi14 < 75
  - funding_rate_bp > 1  _(optional)_ — crowded longs to squeeze
- **ANY of:**
  - shooting_star == 1
  - bear_engulf == 1
  - is_bear_bar == 1

**Early exit conditions**

- **ANY of:**
  - close > prev_day_high — it was a real breakout

**Step-by-step playbook**

1. Every day at 00:00 UTC write down yesterday's high.
2. Trigger: a 15m candle wicks ABOVE yesterday's high but CLOSES back below it, upper wick at least 30% of the range.
3. Entry: market sell at the open of the next 15m candle.
4. Stop: above the high of the last 3 candles plus 0.35 x ATR - above the sweep wick, never at it.
5. Targets: 40% at 1R, 60% at 2R (the magnet is the daily VWAP, then yesterday's low).
6. Invalidation: any 15m close back above yesterday's high. Time stop 16 candles (4 hours).
7. Fires at any hour including weekends. Risk 2.5%, leverage cap 12x.

---

## S05 - RSI bearish divergence at the upper Bollinger band (short)

**Basis:** Bearish momentum divergence (Cardwell / Elder): price makes a higher high while RSI makes a lower high, so the buying force is fading; a touch of the upper Bollinger band adds the 2-sigma statistical extreme. Crypto adaptation: "RSI above 70 = short" is the classic way retail accounts get liquidated in a bull leg - BTC can hold RSI above 70 for days - so overbought alone is not an entry, only a CONFIRMED divergence against a swing high that is already 3 bars old.

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | momentum-reversal |
| session (UTC) | 24/7 |
| stop | highest high of the last 5 candles +/- 0.4 x ATR |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | no |
| time stop | 20 candles |
| max leverage | 8x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - rsi_div_bear == 1 — confirmed lower RSI high vs higher price high
  - bb_upper is within N*ATR of close 0.8
  - rsi14 > 52
  - close < high — not closing on the highs
  - funding_rate_bp > 1  _(optional)_
- **ANY of:**
  - shooting_star == 1
  - bear_engulf == 1
  - close < bb_upper

**Early exit conditions**

- **ANY of:**
  - close crosses below bb_lower
  - rsi14 < 30

**Step-by-step playbook**

1. Wait for price to make a new local high at or above the upper Bollinger band (20, 2).
2. The RSI(14) at that high must be LOWER than at the previous swing high while price is HIGHER. The swing is confirmed only 3 candles later.
3. Trigger candle: closes off its high, ideally a shooting star or bearish engulfing, RSI still above 52.
4. Entry: market sell at the open of the next 15m candle.
5. Stop: above the highest high of the last 5 candles plus 0.4 x ATR.
6. Targets: 50% at 1R, 50% at 2R. Free exits: a close below the lower band or RSI under 30. Time stop 20 candles.
7. Counter-trend short: risk 2%, leverage cap 8x. This is the setup where a squeeze hurts most - never widen the stop.

---

## S06 - MACD zero-line cross down with ADX confirmation (short)

**Basis:** Appel's MACD zero-line cross to the downside - the fast EMA falls below the slow EMA, i.e. the intraday trend has actually changed - filtered by Wilder's ADX so the signal is only taken inside a real trend. Crypto adaptation: only the zero cross is used (signal-line crosses are noise on BTC), -DI must lead +DI, and the position is time-capped because short squeezes on BTC are violent and fast.

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | trend-momentum |
| session (UTC) | 06-22 |
| stop | 1.5 x ATR above entry |
| targets | 40% @ 1R, 60% @ 2.5R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 32 candles |
| max leverage | 10x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - macd crosses below 0
  - macd_hist < 0
  - adx14 >= 20
  - di_minus > di_plus
  - close < ema50
  - vol_ratio >= 1.0

**Early exit conditions**

- **ANY of:**
  - macd crosses above macd_signal

**Step-by-step playbook**

1. Chart: 15m, MACD(12,26,9) and ADX(14), 06:00-21:00 UTC.
2. Trigger: the MACD line crosses from above zero to below zero, histogram negative, ADX >= 20, -DI above +DI, price below EMA50, volume at least average.
3. Entry: market sell at the open of the next 15m candle.
4. Stop: 1.5 x ATR above entry.
5. Targets: 40% at 1R, 60% at 2.5R, breakeven after 1R, then a 2 x ATR trail.
6. Exits: MACD crossing back above its signal line, or 32 candles (8 hours).
7. Risk 2%, leverage cap 10x.

---

## S07 - Supertrend flip down with volume expansion (short)

**Basis:** Supertrend flipping from green to red is a mechanical, non-repainting signal that the ATR band has been broken to the downside. Crypto adaptation: the flip alone is noise on a 5m BTC chart, so it must arrive with >=1.3x average volume and agree with the 1h EMA50; weekends are excluded because thin books produce flips that reverse instantly.

| field | value |
|---|---|
| side | short |
| timeframe | 5min |
| family | trend-following |
| session (UTC) | 06-22 |
| stop | 1.2 x ATR above entry |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | 2×ATR after 1R |
| time stop | 48 candles |
| max leverage | 15x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - st_dir crosses below 0 — Supertrend flips bearish
  - vol_ratio >= 1.3
  - close < ema50_htf
  - rsi14 < 50
- **NONE of:**
  - is_weekend == 1

**Early exit conditions**

- **ANY of:**
  - st_dir crosses above 0

**Step-by-step playbook**

1. Chart: 5m with Supertrend(10,3), 06:00-21:00 UTC, weekdays only.
2. Trigger: the Supertrend line flips above price (green to red) on a candle with volume >= 1.3x the 20-bar average, price below the 1h EMA50, RSI below 50.
3. Entry: market sell at the open of the next 5m candle.
4. Stop: 1.2 x ATR above entry (just above the Supertrend line).
5. Targets: 50% at 1R, 50% at 2R, breakeven after 1R, then trail 2 x ATR.
6. Exit immediately on a flip back to green, or after 48 candles (4 hours).
7. Risk 2%, leverage cap 15x.

---

## S08 - Bollinger/Keltner squeeze breakdown (short)

**Basis:** TTM Squeeze (John Carter) resolving to the downside: compressed volatility (Bollinger inside Keltner) releasing below the lower band. Crypto adaptation: downside releases in BTC are amplified by long liquidations, which is why the second target is 3R; the entry still requires a CLOSE outside the band plus a volume expansion, otherwise you are shorting the wick of a fake breakdown.

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | volatility-breakout |
| session (UTC) | 06-21 |
| stop | 1.5 x ATR above entry |
| targets | 50% @ 1.5R, 50% @ 3R |
| breakeven | 1R |
| trailing stop | 2.5×ATR after 1.5R |
| time stop | 24 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - squeeze_on[1] == 1
  - close crosses below bb_lower
  - vol_z >= 1.0
  - ema9 < ema21
  - bb_width_rank < 0.5

**Early exit conditions**

- **ANY of:**
  - close crosses above bb_mid

**Step-by-step playbook**

1. Chart: 15m, Bollinger(20,2) inside Keltner(20,1.5) = squeeze on.
2. Trigger: the FIRST candle after the squeeze that closes below the lower Bollinger band, volume z-score >= 1, EMA9 below EMA21.
3. Entry: market sell at the open of the next 15m candle, 06:00-20:00 UTC.
4. Stop: 1.5 x ATR above entry.
5. Targets: 50% at 1.5R, 50% at 3R; trail 2.5 x ATR after 1.5R.
6. Exit: a close back above the Bollinger midline, or 24 candles (6 hours).
7. Risk 2.5%, leverage cap 12x.

---

## S09 - Pivot R1 rejection under the higher-timeframe trend (short)

**Basis:** Floor-trader pivots: R1 = 2P - L is the first significant resistance of the day and is faded when the higher-timeframe trend is down. Crypto adaptation: the pivots are computed from the previous 00:00-24:00 UTC day, and the candle must actually trade at R1 and close back below it, because in a 24/7 market a level is pierced far more often than it is touched exactly.

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | pivot-levels |
| session (UTC) | 01-22 |
| stop | highest high of the last 4 candles +/- 0.3 x ATR |
| targets | 50% @ 1R, 50% @ 2R |
| breakeven | 1R |
| trailing stop | no |
| time stop | 20 candles |
| max leverage | 10x |
| risk per trade | 2% |

**Entry conditions**

- **ALL of:**
  - pivot_r1 is touched by the bar
  - close < pivot_r1
  - close < ema50_htf — 1h trend still down
  - rsi14 between [40, 70]
  - upper_wick_ratio >= 0.25
- **NONE of:**
  - close > pivot_r2 — R1 already failed as resistance

**Early exit conditions**

- **ANY of:**
  - close crosses below pivot_p

**Step-by-step playbook**

1. At 00:00 UTC compute P = (H+L+C)/3 of yesterday, R1 = 2P - L, R2 = P + (H-L). Draw R1 and P.
2. Context: price must be below the 1h EMA50.
3. Trigger: a 15m candle whose range touches R1 but closes below it, upper wick >= 25% of the range, RSI between 40 and 70.
4. Entry: market sell at the open of the next 15m candle.
5. Stop: above the high of the last 4 candles plus 0.3 x ATR.
6. Targets: 50% at 1R, 50% at 2R; the natural target is P, and the trade auto-closes on a close below P.
7. Skip if price is already above R2. Time stop 20 candles. Risk 2%, leverage cap 10x.

---

## S10 - Break of structure with Fibonacci extension targets (short)

**Basis:** Measured move on the short side: a close below the last confirmed swing low says the down leg is repeating, and the 1.272 / 1.618 Fibonacci extensions of that leg become the objective targets. Crypto adaptation: the break must CLOSE below the level with above-average volume and ADX >= 18 to filter the one-candle fake breakdowns that BTC produces constantly, and the stop sits above the retracement high that produced the break.

| field | value |
|---|---|
| side | short |
| timeframe | 15min |
| family | fibonacci |
| session (UTC) | 01-21 |
| stop | highest high of the last 6 candles +/- 0.25 x ATR |
| targets | 50% @ 1.2R, 50% @ 2.5R |
| breakeven | 1R |
| trailing stop | 2.5×ATR after 1.2R |
| time stop | 28 candles |
| max leverage | 12x |
| risk per trade | 2.5% |

**Entry conditions**

- **ALL of:**
  - fib_dir == -1 — the reference leg is a down leg
  - close crosses below fib_leg_low — break of the leg low
  - vol_ratio >= 1.2
  - adx14 >= 18
  - close < vwap
  - oi_change_pct > 0  _(optional)_

**Early exit conditions**

- **ANY of:**
  - close crosses above ema21

**Step-by-step playbook**

1. Identify the last confirmed down leg (swing high -> swing low) and project the 1.272 and 1.618 extensions below it.
2. Trigger: a 15m candle CLOSES below the swing low, volume >= 1.2x average, ADX >= 18, price below the daily VWAP.
3. Entry: market sell at the open of the next 15m candle.
4. Stop: above the highest high of the last 6 candles plus 0.25 x ATR.
5. Targets: 50% at 1.2R and 50% at 2.5R, which sit close to the 1.272 and 1.618 extensions on the chart.
6. Exit: a close back above EMA21, or 28 candles (7 hours).
7. Risk 2.5%, leverage cap 12x. Downside breaks are fast - if it does not move within 2 candles, it is not the trade.

---

> Educational research, not financial advice. Leveraged trading can lose your entire capital.
