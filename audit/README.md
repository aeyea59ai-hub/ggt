# Audit scripts

Reproducible evidence behind [`../FINAL_STRATEGY_AUDIT.md`](../FINAL_STRATEGY_AUDIT.md).

The code under audit — the `btcscalp` engine and the 20 strategy YAML files — lives on the
open PR branch `copilot/fix-github-actions-job`, not on this branch. Point
`BTCSCALP_ROOT` at a checkout of it:

```bash
git worktree add --detach /tmp/src origin/copilot/fix-github-actions-job
pip install -r /tmp/src/requirements.txt
export BTCSCALP_ROOT=/tmp/src

python audit/lookahead_test.py
python audit/cost_and_tape_robustness.py
python audit/sample_size_and_costs.py
python audit/conjunction_collapse.py
python audit/v1_vs_v2.py
```

If those branches are ever merged, the repository root becomes the default and the
environment variable is no longer needed.

| Script | Question it answers | Headline result |
| --- | --- | --- |
| `lookahead_test.py` | Does any feature or signal change once future bars are appended? | **No look-ahead detected** — 0 mismatches across all feature columns and all 20 entry-signal series |
| `cost_and_tape_robustness.py` | Is the loss caused by the rules or by the fees? Is it stable across tapes? | Edge inverts between 0.00 % and 0.02 % fee; **0/12** seeds positive, mean −0.320 R (std 0.063) |
| `sample_size_and_costs.py` | How much history is needed for 100 trades? What stop distance clears the fees? | ≈11.4 months on one symbol; a VIP0-taker scalp needs a **2–3 % stop** to get fee drag under 0.05 R |
| `conjunction_collapse.py` | Why do 4 strategies produce zero trades? | Strict AND yields 327 signal bars vs 10 133 at a ≥75 % confluence gate (**31×**) |
| `v1_vs_v2.py` | Does widening stops / cutting fee legs repair the drag? | Fee drag **0.247 R → 0.080 R** (−68 %), expectancy **+0.221 R**, entry rules untouched |

## Interpreting the output

All exchange and market-data hosts are firewall-blocked in the environment these scripts
were written in, so they run on the project's **deterministic simulated tape**. That has
two consequences, and mixing them up would invalidate every conclusion:

- **Expectancy figures are SIMULATED-ONLY.** A driftless random walk contains no
  exploitable structure, so the theoretical ceiling for any rule set on it is 0.00 R minus
  costs. These numbers cannot show whether a strategy has edge, and must never be quoted as
  BTC performance. The frictionless row in `cost_and_tape_robustness.py` is a *control*: it
  should land near 0.00 R, and if it ever does not, the engine is manufacturing edge that
  is not there.
- **Fee-drag, sample-size and conjunction figures TRANSFER TO REAL DATA.** They are
  arithmetic and combinatorial properties of the rule set
  (`fee drag in R = notional/risk × fee rate × fee legs`), independent of what price does.

To produce real results, run on a machine with network access using the project's own
fetcher (`python -m btcscalp fetch …`, public read-only endpoints, no API key required)
and re-run these scripts against the resulting CSV.
