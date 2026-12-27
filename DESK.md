# Trading research desk operating model

The goal is to evaluate **short-duration, long-only** strategies (intraday or
1–5 trading sessions) without depositing or risking real funds. Fast trades
are not evidence of fast income. Most strategies can fail; **no trade is a
valid decision**.

## Research inspiration, not authority

- [Four-role research/skeptic/risk/operator framework](https://x.com/ludoonchart/status/2135122639840821337)
- [Regime monitoring, shadow book, deterministic execution framework](https://x.com/eng_khairallah1/status/2136897533779587268)

Ideas are treated as hypotheses; neither social post demonstrates our own
future profitability. We use peer-reviewed research and primary provider
documentation where possible.

| Role | Job | Output |
|---|---|---|
| Researcher | Freeze a falsifiable strategy, inputs, holding interval, universe, costs, comparison and dates. Record every attempt. | Hypothesis + trial register |
| Skeptic | Reproduce independently; test null, alternative fill/cost assumptions, time splits and concentration. Never optimize against the sealed evaluation window. | Reasoned pass/reject, not a cherry-picked chart |
| Risk | Non-discretionary limits, validated data, no leverage, no short selling, 25% per instrument, 75% maximum exposure, halt on 15% day-end drawdown. Intraday risk marks/limits require minute-level verification before shadow promotion. | Pass or fail closed |
| Operator | Only runs an approved **simulated** strategy after separate verification; reconcile fills and daily ledger. | Paper observations or no-trade status |

## Promotion gates

1. **Trial registry:** freeze specs before reading outcomes; count every hypothesis and failed attempt.
2. **Chronology:** completed data only; next-bar or next-session fills; no leakage, duplicate, stale price or missing calendar session.
3. **Independent evaluation:** meaningful market/holding-window passive comparisons; development vs untouched prospective evidence.
4. **Statistical skepticism:** uncertainty, dependence, multiple-testing adjustment, no selection on a previously inspected holdout.
5. **Cost robustness:** widen spread/slippage/fees; reject if the alleged edge disappears.
6. **Parameter stability:** predeclared perturbations, no optimizing the best value from a large grid.
7. **Concentration and regimes:** walk-forward and leave-one-period/instrument-out analyses; track gaps, crash days and actual intraday drawdown.
8. **Placebo and operational test:** shuffled signal/control, deterministic replay, idempotent records and verified paper-only endpoint; no unreviewed real funds.

The current code examples are offline research tools, not approved strategies
or a live order engine. The private local report records evidence. Real orders
are never submitted on the owner's behalf. Separate secure credentials remain
in the owner's Mac Keychain; raw provider data, reports, trial outcomes and keys
are excluded from Git. Public source code is not permission to disclose market
data or account details.

A deterministic scheduler can run software by session, subject to machine and
provider uptime. AI research/review is scheduled, not literally continuous.
Until a strategy has credible forward evidence, the operator remains flat.

## Forward observational market radar
`python3 shadow_radar.py` captures the current NY trading session only, at
least 30 minutes after the calendar close, starting 28 December 2026.
It reads nine instruments' consolidated delayed market bars; the prior 14
sessions are warmup. It records the market and hypothetical results of the
three frozen **rejected** intraday models for research, not as trade signals.
No real or paper broker orders are placed. No missed date is backfilled as
forward evidence. `--rehearsal YYYY-MM-DD` checks historical data plumbing
without counting it as prospective evidence. Run `python3 desk_report.py`
to refresh the local report. A scheduled check requires the Mac to be
available and the paper Keychain credentials accessible; otherwise skip the
observation and record the gap. Do not publish the private data.
