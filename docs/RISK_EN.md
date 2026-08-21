# Risk management for small capital with high leverage

> You said your capital is small and that you want to take more risk this period.
> This file does not stop you — it gives you the **real numbers** so the risk is a
> decision, not a hope.

---

## 1. The only formula you need

```
position size (BTC) = (equity × risk%) ÷ |entry price − stop price|
notional            = size × entry price
required leverage   = notional ÷ equity
```

**Example:** equity 1,000, risk 2% = 20 USDT. Entry 65,000, stop 64,800 (distance 200).

```
size     = 20 ÷ 200 = 0.10 BTC
notional = 0.10 × 65,000 = 6,500 USDT
leverage = 6,500 ÷ 1,000 = 6.5x
```

Leverage is an **output**, not a choice. Never say "I will enter with 20x". Say "I risk 2% and
my stop is here" — the leverage falls out of the maths. The `max_leverage` cap in each strategy
file exists only to stop the size exploding when the stop is unusually tight.

---

## 2. What "more risk" means mathematically

Account drawdown after a run of consecutive losses:

| Risk per trade | 5 losses | 10 losses | 15 losses | 20 losses |
|---|---|---|---|---|
| 1% | -4.9% | -9.6% | -14.0% | -18.2% |
| **2%** | **-9.6%** | **-18.3%** | -26.1% | -33.2% |
| **3%** | **-14.1%** | **-26.3%** | -36.7% | -45.6% |
| 5% | -22.6% | -40.1% | -53.7% | -64.2% |
| 10% | -41.0% | -65.1% | -79.4% | -87.8% |
| 20% | -67.2% | -89.3% | -96.5% | -98.8% |

The important question is: **how likely is a run of 5 or 7 losses?** Very likely:

| Win rate | P(5 losses in a row within 100 trades) | 7 in a row | 10 in a row |
|---|---|---|---|
| 40% | **97.6%** | 68.9% | 20.5% |
| 45% | **92.0%** | 49.7% | 10.1% |
| 50% | **81.0%** | 31.8% | 4.4% |
| 55% | **64.7%** | 17.9% | 1.7% |

So at a healthy 45% win rate, a 7-loss streak inside 100 trades is a **coin flip**. At 10% risk
per trade that single streak takes half your account.

### Recovery maths is not symmetric

| Drawdown | Gain needed to get back to flat |
|---|---|
| -10% | +11% |
| -20% | +25% |
| -30% | +43% |
| -50% | **+100%** |
| -70% | +233% |
| -90% | +900% |

Losing is always easier than recovering. That is why the rational ceiling on a small account is
**2–3% per trade**, not 10%.

---

## 3. Where to spend your appetite for risk usefully

Smart aggression is not a bigger loss per trade. It is:

| Instead of ❌ | Do this ✅ |
|---|---|
| 10% risk per trade | 2.5% risk on the single best setup of the day |
| 50x on everything | High leverage **only** when the stop is naturally tight (tight-range break) |
| 20 trades a day | 3 trades a day → saves ~4R of fees a month |
| Always taking 1R | Take 2–3R on the trend strategies (L03, L10, S08, S10) |
| Running all 20 strategies | Run 3: one trend, one mean-reversion, one liquidity |

**The maths:** raising risk multiplies volatility but does **not** change expectancy at all. If
expectancy is negative, higher risk only makes you lose faster. If it is positive, higher risk
can still wipe you out before the edge shows up.

---

## 4. Expectancy: the number that decides everything

```
expectancy (R) = (win% × avg win in R) − (loss% × avg loss in R) − cost in R
```

From the August test, cost = **0.25R**. Therefore:

| Win rate | Avg target | Gross expectancy | Net expectancy | Verdict |
|---|---|---|---|---|
| 40% | 1.0R | -0.20R | -0.45R | guaranteed loser |
| 40% | 2.0R | +0.20R | -0.05R | slow bleed |
| 40% | 3.0R | +0.60R | +0.35R | **winner** |
| 50% | 1.5R | +0.25R | 0.00R | break-even |
| 55% | 2.0R | +0.65R | +0.40R | **strong winner** |
| 60% | 1.0R | +0.20R | -0.05R | slow bleed |

**Conclusion:** high win rate with small targets loses money; low win rate with big targets makes
money. This is the exact opposite of what a new scalper feels.

---

## 5. Protection rules (already built into the engine)

| Rule | Default | Why |
|---|---|---|
| Risk per trade | 2 – 2.5% | so one losing streak cannot kill you |
| **Daily loss limit** | **-6%** (3 losers) | kills the revenge-trading day, the #1 small-account killer |
| Weekly loss limit (manual) | -12% | stop, review, never edit a strategy while losing |
| Monthly drawdown limit | -20% | halve risk until you recover |
| One position at a time per strategy | enforced in engine | prevents stacking the same risk 3× |
| Margin actually usable | 90% of equity (`margin_allocation`) | keeps a cushion against a wick |
| Liquidation distance (guideline) | ≥ 3× stop distance | so the stop always fires before liquidation |

The daily limit is really enforced via `ExecConfig.max_daily_loss_pct` (default 6%), and when it
triggers it appears in `summary.json` as `blocked_by_daily_loss`. The liquidation-distance rule is
a guideline you should check per trade — the engine simulates liquidation but does not refuse the
trade for you.

---

## 6. Problems specific to very small accounts

1. **Minimum order size.** Every contract has a minimum notional. With 200 USD equity, 1% risk
   and a 1% stop, your notional is 200 USD and the exchange may reject the order. Check the
   `MIN_NOTIONAL` filter of your contract before choosing your risk % (the engine defaults to
   `min_notional=5`; raise it to match your venue).
2. **Fees are proportional, but their psychological weight is not.** 0.25R on a 200 USD account is
   about one dollar — but it is still 25% of your expected profit.
3. **Do not use all equity as margin.** The engine caps margin usage at 90% (`margin_allocation`).
   The rest is your cushion against a sudden wick.
4. **Complexity is not your friend.** Three correlated strategies (say L01, L02 and L07 all long)
   losing together is -6% in one hour. Watch **correlation**, not the number of strategies.

---

## 7. A concrete plan for a 1,000 USD account

```
1. Pick only 3 strategies, from different families:
   - trend       : L03 or L06  (long)
   - mean revert : L01 or S01  (fibonacci)
   - liquidity   : L04 or S04  (stop hunt)
2. 2% risk per trade, maximum two open positions at once.
3. -6% daily loss limit: after three losers, close the platform until tomorrow.
4. Journal every trade in R, never in dollars.
5. After 30 trades compute expectancy. Below +0.1R? Stop and fix — do not size up.
6. Only raise risk after 100 trades with a stable positive expectancy.
```

**Final rule:** size up when the expectancy proves itself, not when you feel confident.
Confidence usually arrives right after a winning streak — which is exactly when mean reversion
in your own results is closest.

---

> Educational material, not financial advice. Leveraged trading can lose your entire capital.
