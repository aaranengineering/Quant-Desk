# Aaran's Quant Desk

A zero-deposit, paper-only research experiment. Phase 1 is an offline
deterministic replay of **synthetic** data. Its results prove mechanics, not
profitability. No broker connection, live orders, AI API bill, or secrets.

## Run locally

```sh
python3 -m unittest discover -s tests -v
python3 quantdesk.py --output report
open report/index.html
```

The report contains a transaction ledger, daily equity, benchmark, sensitivity
to trading costs and a human-readable report. Synthetic series include market
drawdowns and a range of regimes. All prices and P&L are fictional USD.

## Desk roles

- Researcher: proposes a falsifiable hypothesis, documents the evidence and
  registers every trial before seeing holdout results.
- Skeptic: uses untouched historical data, walk-forward evaluation, higher costs,
  parameter perturbation, placebo and appropriate passive benchmarks. Rejects
  fragile performance and studies turnover and drawdowns.
- Risk: deterministic, long-only, no leverage, 25% maximum target weight per
  asset, 75% maximum target invested, 15% portfolio drawdown trading halt.
  Rejects missing, invalid, duplicate or stale bars. Boundaries may be exceeded
  by price drift between rebalances; actual live execution is not implemented.
- Operator: rebalances at the next completed session's open using only historical
  closes, deducts estimated fees/slippage, tracks cash, positions and each fill.
  No orders ever leave this program.

## Stages

1. Synthetic replay and unit tests (functional proof, no investment evidence).
2. Obtain permitted, verified adjusted historical market data with session
   calendar, corporate-action and currency treatment. Freeze strategy and
   test periods before evaluating unseen results. Compare against buy-and-hold,
   under stated costs and risk. Reject if evidence is weak.
3. Free Alpaca paper-only account, separate paper endpoint and keys, only after
   review. Shadow market for months; detect stale data, broken feeds, fill
   assumptions and reconcile positions. A code schedule is not continuous AI.
4. Review evidence, losses and actual capacity to bear risk. Aaran makes any
   real investment decisions and submits any live trades personally.

No connection to Silverlanee or house-moving savings.
