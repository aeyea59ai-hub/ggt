# August 2026 backtest report - 20 BTC intraday strategies

> **WARNING - SIMULATED DATA.** This run used a deterministic simulated BTC tape because the machine that produced it had no access to exchange market data. The numbers below validate the *engine and the rules*, they are **not** real August performance. Re-run the exact same command with `--csv` (real klines) to get real numbers; nothing else in the pipeline changes.

```bash
# 1) download the real klines, including the warm-up weeks the indicators need
python -m btcscalp fetch --symbol BTCUSDT --interval 5m --start 2026-07-15 --end 2026-08-22 --out data/BTCUSDT-5m.csv
# 2) re-run this exact report on the real data
python -m btcscalp backtest --csv data/BTCUSDT-5m.csv --start 2026-07-15 --end 2026-08-22 --trade-start 2026-08-01 --equity 1000 --out reports/august-2026-real
```

## 1. Dataset

| field | value |
|---|---|
| source | synthetic |
| symbol | SIM-BTCUSDT |
| base timeframe | 5m |
| bars | 10944 |
| first bar | 2026-07-15 00:00:00 |
| last bar | 2026-08-21 23:55:00 |
| high / low | 63,325.14 / 51,511.08 |
| trading window | 2026-08-01 → 2026-08-22 |
| dataset fingerprint | 5a649dbe81210c6d |

## 2. Account and cost model

| field | value |
|---|---|
| equity per strategy | 1,000.00 USDT |
| taker fee | 0.050% / side |
| slippage | 0.020% |
| funding | 0.010% / 8h |
| maintenance margin | 0.40% |
| daily loss circuit breaker | 6.0% |

## 3. Headline

| field | value |
|---|---|
| strategies tested | 20 |
| strategies that actually fired | 16 |
| total trades | 121 |
| overall win rate | 41.32% |
| total net PnL | -765.04 USDT |
| long net PnL | -331.18 USDT |
| short net PnL | -433.86 USDT |
| best strategy | L03 |
| worst strategy | S04 |
| portfolio max drawdown | -3.68% |

## 4. Strategy ranking

| # | strategy | side | tf | trades | win% | avg R | net USDT | return% | maxDD% | PF | liq |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `L03` UTC opening-range breakout (long) | long | 15min | 4 | 75.0 | 0.41 | 40.80 | 4.08 | -1.38 | 3.83 | 0 |
| 2 | `L10` Break of structure with Fibonacci extension targets (long) | long | 15min | 2 | 100.0 | 0.55 | 27.73 | 2.77 | 0.00 | ∞ | 0 |
| 3 | `S10` Break of structure with Fibonacci extension targets (short) | short | 15min | 3 | 33.3 | 0.14 | 9.99 | 1.00 | -1.21 | 1.73 | 0 |
| 4 | `S08` Bollinger/Keltner squeeze breakdown (short) | short | 15min | 2 | 50.0 | 0.11 | 5.31 | 0.53 | -0.58 | 1.91 | 0 |
| 5 | `L08` Bollinger/Keltner squeeze breakout (long) | long | 15min | 0 | 0.0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0 |
| 6 | `L09` Pivot S1 bounce with higher-timeframe trend (long) | long | 15min | 0 | 0.0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0 |
| 7 | `S05` RSI bearish divergence at the upper Bollinger band (short) | short | 15min | 0 | 0.0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0 |
| 8 | `S09` Pivot R1 rejection under the higher-timeframe trend (short) | short | 15min | 0 | 0.0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0 |
| 9 | `S02` VWAP loss and rejection in a downtrend (short) | short | 5min | 6 | 66.7 | -0.08 | -11.20 | -1.12 | -3.43 | 0.81 | 0 |
| 10 | `L06` MACD zero-line cross with ADX trend confirmation (long) | long | 15min | 5 | 40.0 | -0.09 | -11.23 | -1.12 | -5.23 | 0.85 | 0 |
| 11 | `S06` MACD zero-line cross down with ADX confirmation (short) | short | 15min | 7 | 57.1 | -0.08 | -12.19 | -1.22 | -4.41 | 0.83 | 0 |
| 12 | `L05` RSI bullish divergence at the lower Bollinger band (long) | long | 15min | 9 | 55.6 | -0.29 | -27.25 | -2.73 | -9.89 | 0.72 | 0 |
| 13 | `L02` VWAP reclaim in an uptrend (long) | long | 5min | 6 | 50.0 | -0.35 | -43.28 | -4.33 | -5.80 | 0.50 | 0 |
| 14 | `S03` UTC opening-range breakdown (short) | short | 15min | 7 | 14.3 | -0.31 | -53.39 | -5.34 | -5.34 | 0.32 | 0 |
| 15 | `S01` Fibonacci Golden Pocket rejection (short) | short | 15min | 16 | 50.0 | -0.20 | -66.38 | -6.64 | -10.96 | 0.65 | 0 |
| 16 | `L04` Previous-day low liquidity sweep and reclaim (long) | long | 15min | 7 | 14.3 | -0.44 | -75.20 | -7.52 | -9.57 | 0.30 | 0 |
| 17 | `L01` Fibonacci Golden Pocket pullback (long) | long | 15min | 18 | 38.9 | -0.27 | -96.81 | -9.68 | -13.28 | 0.58 | 0 |
| 18 | `S07` Supertrend flip down with volume expansion (short) | short | 5min | 7 | 28.6 | -0.76 | -103.31 | -10.33 | -12.49 | 0.31 | 0 |
| 19 | `L07` Supertrend flip with volume expansion (long) | long | 5min | 8 | 25.0 | -0.97 | -145.94 | -14.59 | -16.66 | 0.12 | 0 |
| 20 | `S04` Previous-day high sweep and rejection - bull trap (short) | short | 15min | 14 | 28.6 | -0.64 | -202.69 | -20.27 | -22.64 | 0.12 | 0 |

### 4.1 Signal ledger (why a signal did not become a trade)

*raw* = rule conditions true anywhere in the dataset (warm-up window included); *eligible* = inside the strategy's own session and the trading window. Every eligible signal that did not become a trade is booked under the reason it was dropped, so eligible = executed + rejected exactly.

| strategy | raw | eligible | executed | rejected | reasons |
|---|---|---|---|---|---|
| `L01` | 38 | 21 | 18 | 3 | position_open:3 |
| `L02` | 33 | 6 | 6 | 0 | - |
| `L03` | 10 | 4 | 4 | 0 | - |
| `L04` | 22 | 8 | 7 | 1 | position_open:1 |
| `L05` | 18 | 12 | 9 | 3 | position_open:3 |
| `L06` | 8 | 5 | 5 | 0 | - |
| `L07` | 29 | 8 | 8 | 0 | - |
| `L08` | 3 | 0 | 0 | 0 | - |
| `L09` | 1 | 0 | 0 | 0 | - |
| `L10` | 9 | 4 | 2 | 2 | position_open:2 |
| `S01` | 43 | 20 | 16 | 4 | position_open:4 |
| `S02` | 29 | 6 | 6 | 0 | - |
| `S03` | 10 | 7 | 7 | 0 | - |
| `S04` | 19 | 16 | 14 | 2 | position_open:2 |
| `S05` | 7 | 0 | 0 | 0 | - |
| `S06` | 9 | 7 | 7 | 0 | - |
| `S07` | 24 | 8 | 7 | 1 | daily_loss_limit:1 |
| `S08` | 5 | 2 | 2 | 0 | - |
| `S09` | 0 | 0 | 0 | 0 | - |
| `S10` | 10 | 3 | 3 | 0 | - |

## 5. Cost drag (the number scalpers ignore)

How much of one unit of risk (R) the round-trip fees and funding eat, and the win rate each strategy needs just to break even at its realised win/loss sizes.

| strategy | trades | gross R | cost (R) | net R | actual win% | break-even win% |
|---|---|---|---|---|---|---|
| `L01` | 18 | -0.028 | 0.242 | -0.270 | 38.9 | 51.1 |
| `S01` | 16 | 0.009 | 0.212 | -0.203 | 50.0 | 60.3 |
| `S04` | 14 | -0.430 | 0.205 | -0.636 | 28.6 | 74.3 |
| `L05` | 9 | 0.090 | 0.376 | -0.286 | 55.6 | 67.5 |
| `L07` | 8 | -0.565 | 0.402 | -0.967 | 25.0 | 70.8 |
| `S06` | 7 | 0.097 | 0.173 | -0.076 | 57.1 | 61.1 |
| `S03` | 7 | -0.226 | 0.082 | -0.308 | 14.3 | 33.6 |
| `L04` | 7 | -0.218 | 0.218 | -0.436 | 14.3 | 34.5 |
| `S07` | 7 | -0.349 | 0.409 | -0.758 | 28.6 | 56.5 |
| `S02` | 6 | 0.295 | 0.377 | -0.082 | 66.7 | 70.6 |
| `L02` | 6 | 0.040 | 0.394 | -0.354 | 50.0 | 65.9 |
| `L06` | 5 | 0.116 | 0.207 | -0.092 | 40.0 | 43.1 |
| `L03` | 4 | 0.548 | 0.141 | 0.407 | 75.0 | 43.1 |
| `S10` | 3 | 0.222 | 0.085 | 0.138 | 33.3 | 22.1 |
| `L10` | 2 | 0.716 | 0.165 | 0.551 | 100.0 | 0.0 |
| `S08` | 2 | 0.341 | 0.233 | 0.107 | 50.0 | 34.2 |

**Average result before costs -0.06R, average cost 0.25R, so net -0.31R per trade.** This is the most important line in the whole report: with scalp-sized stops the round trip eats about a quarter of the risk, so a strategy has to beat 0.25R before it makes a single dollar. The fixes: bigger targets (2R+), maker (limit) entries at 0.02% instead of 0.05%, a fee discount, or simply fewer and better trades.

## 6. Best strategy in detail

**`L03` - UTC opening-range breakout (long)**

Basis: Opening Range Breakout (Toby Crabel / Mark Fisher ACD): the first hour of the session defines a range, and a break of that range with expanding volume tends to run. Crypto adaptation: the "session open" is 00:00 UTC because that is where every exchange and charting platform starts the daily candle, so the opening range is 00:00-01:00 UTC; the breakout is only traded once the range window has closed and only while ADX confirms there is a trend to break into.

| field | value |
|---|---|
| trades | 4 |
| wins / losses | 3 / 1 |
| win rate | 75.0% |
| net PnL | 40.80 USDT |
| return | 4.08% |
| profit factor | 3.83 |
| average R | 0.41 |
| max drawdown | -1.38% |
| average leverage | 4.5x |
| avg bars held | 12.8 |
| fees / funding | 14.26 / 0.28 |
| exit reasons | time_stop:2, signal_exit:1, breakeven_stop:1 |

### First 10 trades

| entry (UTC) | exit (UTC) | entry | stop | exit | lev | R | net USDT | reason |
|---|---|---|---|---|---|---|---|---|
| 2026-08-03 14:45:00 | 2026-08-03 19:45:00 | 58,935.63 | 57,481.06 | 60,269.32 | 2x | 0.87 | 21.80 | time_stop |
| 2026-08-12 14:00:00 | 2026-08-12 19:00:00 | 54,581.90 | 54,197.53 | 55,148.79 | 4x | 1.09 | 27.78 | time_stop |
| 2026-08-19 08:45:00 | 2026-08-19 11:00:00 | 60,108.10 | 59,579.44 | 59,877.18 | 4x | -0.55 | -14.44 | signal_exit |
| 2026-08-20 14:00:00 | 2026-08-20 14:15:00 | 62,591.32 | 62,346.21 | 62,578.80 | 8x | 0.22 | 5.66 | breakeven_stop |

## 7. Day by day (all strategies)

| day | trades | net USDT |
|---|---|---|
| 2026-08-01 | 3 | -81.05 |
| 2026-08-02 | 3 | -49.56 |
| 2026-08-03 | 4 | -55.38 |
| 2026-08-04 | 8 | -63.47 |
| 2026-08-05 | 5 | -88.78 |
| 2026-08-06 | 5 | 8.17 |
| 2026-08-07 | 7 | -96.11 |
| 2026-08-08 | 7 | -16.34 |
| 2026-08-09 | 3 | -80.67 |
| 2026-08-10 | 9 | 40.68 |
| 2026-08-11 | 1 | 6.00 |
| 2026-08-12 | 7 | 38.12 |
| 2026-08-13 | 8 | -121.15 |
| 2026-08-14 | 7 | 16.39 |
| 2026-08-15 | 2 | 8.41 |
| 2026-08-16 | 4 | -24.10 |
| 2026-08-17 | 4 | 8.69 |
| 2026-08-18 | 10 | -115.01 |
| 2026-08-19 | 8 | -78.30 |
| 2026-08-20 | 7 | 44.16 |
| 2026-08-21 | 9 | -65.74 |

## 8. Notes and limitations

- No parameter was tuned to these results - this is the first, untouched run of the published rules (that is what makes it an honest out-of-sample style test).
- Signals are taken on the close of a bar and filled at the **next** bar's open; stops and targets are replayed on the 5-minute bars inside each signal bar.
- When a stop and a target sit inside the same 5-minute bar, the stop is assumed to hit first.
- Fees, slippage and 8-hourly funding are charged on every trade; liquidation is simulated with a 0.4% maintenance margin on isolated margin.
- Each strategy is run on its own independent equity, so the ranking is a fair like-for-like comparison.
- A ~3 week window is a small sample: with 10-40 trades per strategy the ranking is dominated by luck. Treat it as a filter for broken rules, not as proof of edge.
- The simulated tape is close to a random walk, so **no** strategy can show a real edge on it - by construction. What this run does prove is that every rule fires, that the risk/exit machinery behaves, and exactly how much the cost model eats. The ranking becomes meaningful only after you re-run it on real klines.
- Filters skipped (data not supplied): `funding_rate_bp`, `oi_change_pct`

> Educational research, not financial advice. Leveraged trading can lose your entire capital.
