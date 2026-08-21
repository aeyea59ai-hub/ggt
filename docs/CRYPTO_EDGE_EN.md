# What most BTC day traders never account for

Everything here changes the P&L in a measurable way and is missing from ordinary
indicator tutorials. Every number is either an exchange specification or a result
from `reports/august-2026/`.

---

## 1. Costs are the enemy, not the strategy

Across the 121 trades of the month test:

| measure | value |
|---|---|
| result **before** costs | **-0.06R** per trade |
| fees + funding | **0.25R** per trade |
| net | **-0.31R** per trade |

Your rules have to beat a quarter of a unit of risk before they make one dollar.

**Why:** scalping uses tight stops. A real example from the run:

```
equity 1,000 USDT, risk 2% = 20 USDT
stop = 1.2 x ATR ~ 0.26% of price
size = 20 / 0.26% = 7,700 USDT notional (~7.7x leverage)
round-trip taker fee = 0.1% x 7,700 = 7.7 USDT = 38% of the risk
```

**Tightening the stop increases the position size and the fee by the same factor.**
A tighter stop does not make the trade cheaper - it makes it more expensive.

### Fixes, ordered by impact
1. **Bigger targets.** A 1R target needs a >62% win rate; a 2.5R target needs ~35%.
   The exact figure per strategy is the "break-even win%" column in the report.
2. **Limit (maker) entries** at 0.02% instead of 0.05% - a 60% fee cut. The trade-off is
   missed fills on fast moves, so use it for pullback entries, not breakouts.
3. **Fewer trades.** Five excellent trades a month beat fifty mediocre ones; each extra
   trade is a 0.25R tax.
4. **Fee discounts** (referral / exchange-token payment) shave another 10-25%.

---

## 2. Funding is a discrete charge, not a drip

* Settled at exactly **00:00, 08:00 and 16:00 UTC** on Binance, Bybit and OKX.
* Close one second before the timestamp and you pay **nothing**.
* Normal rate ~0.01% per 8h; cap ±0.3% per settlement on BTCUSDT.
* Positive rate = **longs pay shorts**. Negative = the reverse.
* When the rate hits the cap, Binance shortens the interval to 1 hour - which is
  exactly when the market is moving violently.

**Practical maths:** crossing 08:00 UTC with funding at +0.05% costs 0.05% of the
*notional*, not of the equity. At 10x leverage that is 0.5% of your account instantly.

**As an indicator:** funding above +0.1% per 8h = crowded longs, favour shorts;
below -0.05% = crowded shorts, favour longs. The strategies already carry this filter
(`funding_rate_bp`) and switch it on automatically if your CSV has the column.

---

## 3. The liquidation price is not the stop - this is what kills small accounts

Exact isolated-margin formula:

```
long : liq = entry x (1 - 1/leverage) / (1 - MMR)
short: liq = entry x (1 + 1/leverage) / (1 + MMR)
MMR for BTCUSDT tier 1 = 0.40%
```

| leverage | approximate distance to liquidation |
|---|---|
| 5x | 19.7% |
| 10x | 9.6% |
| 20x | 4.6% |
| 50x | 1.6% |
| 100x | 0.6% |

**Working rule:** the liquidation distance must be at least **3x the stop distance**.
With a 0.3% stop, 50x (1.6% liquidation) is arithmetically survivable - but one news
candle clears both levels at once. Stay at or below 20x while you are learning, and
never open a leveraged position without a stop.

**The key insight:** in these strategies leverage is not a risk decision, it is an
*output*. Size comes from risk% and stop distance; leverage is whatever that implies.
The leverage cap exists only to stop the size exploding when the stop is very tight.

---

## 4. Sessions are in UTC, and the market is not homogeneous

| session | UTC | character |
|---|---|---|
| Asia | 00:00 - 08:00 | narrow range, accumulation, many false breaks |
| London | 07:00 - 16:00 | the first real range expansion |
| London/NY overlap | **13:00 - 17:00** | deepest liquidity, largest moves of the day |
| New York | 13:00 - 22:00 | trend continuation |

* **13:30 UTC** = US macro releases (CPI, NFP) → 2-5x normal volatility. Breakout rules do
  better here; mean-reversion rules get slaughtered.
* **Weekends**: order books are 2-4x thinner, slippage is worse and breakouts fail more
  often. The engine therefore doubles weekend slippage, and several strategies skip
  weekends entirely.

---

## 5. Classic TA applied wrongly to crypto

| common mistake | why it fails in crypto | what is used here instead |
|---|---|---|
| Gap strategies | there is no gap: the 23:55 close *is* the 00:00 open | not used at all |
| "The CME gap always fills" | CME moved to near-24/7 on 2026-05-29, so new gaps no longer form | prior-day high/low levels |
| RSI > 70 sell, < 30 buy | BTC stays above 70 for days in an uptrend; this is the fastest way to lose an account | **divergence only**, or 80/20 as an extreme |
| Pivots from a 09:30-16:00 session | there is no session in a 24/7 market | pivots from the full 00:00-24:00 UTC day |
| VWAP anchored to the week | meaningless for intraday | VWAP reset at 00:00 UTC |
| Fibonacci on wicks sometimes, bodies other times | a different answer every time = untestable | one fixed rule: wicks, on a leg confirmed by a 3-bar fractal |
| Stop just under the low | BTC pierces obvious levels by **0.1-0.5%** to take stops, then reverses | stop beyond the level + 0.25-0.3 x ATR |

**Deeper point:** the "stop hunt" is not a conspiracy - resting liquidity genuinely sits
under obvious lows and every market maker knows it. So the phenomenon was turned into two
dedicated strategies (L04 and S04): instead of being the prey, enter **after** the sweep.

---

## 6. Data that does not exist in equities and belongs in your decision

These are machine-readable streams you can feed straight into the system as extra CSV columns:

| data | how to read it | column in this project |
|---|---|---|
| **Open interest** | OI ↑ with price ↑ = new money backing the move. OI ↓ during a move = pure liquidation, do not chase | `oi_change_pct` |
| **Funding rate** | > 0.1% = crowded longs, < -0.05% = crowded shorts | `funding_rate_bp` |
| **Long/short account ratio** | > 70% long = crowded; top-trader vs global divergence is the strongest read | (easy to add) |
| **Liquidation heatmaps** | clusters act as magnets; after being swept price usually reverses → a take-profit zone | (easy to add) |
| **CVD** | new price high without a new CVD high = buyers exhausted | (easy to add) |
| **Spot/perp basis** | a large perp premium means the rally is leverage-driven and fragile | (easy to add) |
| **Stablecoin exchange inflows** | USDT arriving on exchanges = dry powder for buying | (easy to add) |

Sources: Coinglass, CryptoQuant, Coinalyze, Glassnode and the public Binance/Bybit/OKX endpoints.

> These filters are written as `optional: true`, so the strategies run without them and
> activate them automatically when the data is present. The report explicitly lists every
> filter that stayed inactive.

---

## 7. Backtest mistakes that turn a losing system into a beautiful lie

All of these are handled in this repository:

1. **Look-ahead bias** - using a candle that has not closed. Fix: signal on the closed bar,
   fill at the next open. There is an automated test that recomputes every feature on half
   the data and asserts the past values did not change.
2. **Repainting indicators** - fractal swing highs/lows are only known 3 bars later in real
   life. Most free indicators draw them in place instantly, which makes every Fibonacci
   backtest built on them fictional.
3. **Intrabar ambiguity** - if one candle touches both the stop and the target, which came
   first? Fix: replay the path on 5-minute bars, and when it is still ambiguous **assume the
   stop hit first**.
4. **Ignoring costs** - without fees, funding and slippage any random strategy looks flat.
5. **Overfitting** - testing 50 parameter sets and publishing the best is a guarantee of
   future failure. That is why the test here was published **before** any strategy was tuned.
6. **Sample size** - under 30 trades means nothing statistically; 100+ is the sane minimum.
   One month with 121 trades spread over 20 strategies is ~6 trades each → **not enough to
   judge any single one**.

---

## 8. Things an AI can exploit that a chart cannot

* **Machine-readable rules.** Every strategy is a YAML file, not prose. Any model can read,
  mutate and re-test it without "interpreting" it.
* **Dataset fingerprints.** Each report carries a SHA-256 of the price matrix, so two results
  can never be silently compared across different data.
* **R units instead of percentages.** They make a 0.2%-stop strategy comparable with a
  1.5%-stop one.
* **`summary.json`.** Every number in a machine format - hand it to a model and ask "which
  strategy is structurally weakest and why".
* **Optional filters are reported.** The system tells you which filter was inactive instead of
  silently dropping it.
* **Pre-flight validation.** `python -m btcscalp validate` tells you a rule references a
  non-existent indicator *before* you find out with real money.

---

> Educational research, not financial advice. Leveraged trading can lose your entire capital.
