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

## Historical research adapter (not yet connected)

```sh
python3 historical.py
```

Use a **paper-only** Alpaca key and secret in the secure terminal prompts (not
in chat, source code, shell history, or a GitHub commit). The adapter only reads
the paper market calendar and historical daily bars. It validates every
symbol's market-session coverage, follows pagination, and uses all-adjusted
consolidated SIP historical prices when entitled, falling back to IEX only if
complete and consistently aligned to all requested sessions. No subscription upgrade.
If neither feed has complete data, fail closed with missing/extra session diagnostics.

The fixed hypothesis uses the 2017–2021 development period and 2022–2025 holdout.
A buy-and-hold SPY comparator, equal-weight passive comparator and doubled-cost
sensitivity are included. The initial historical read is not proof of alpha;
further walk-forward, perturbation, placebo and paper validation are required.
Only the private local research report is saved, with a data fingerprint; no raw
provider data in the repository. Current universe is deliberately a fixed
surviving sample, which limits conclusions. See the official
[historical bars](https://docs.alpaca.markets/us/reference/stockbars) and
[market calendar](https://docs.alpaca.markets/us/reference/legacycalendar) docs.

## Development lab

Original momentum-v1 is retained unchanged. The lab preregisters three
additional published-research-inspired hypotheses and tests only 2017–2021.
The previously inspected 2022–2025 holdout is prohibited in this lab. All runs
are compared with passive 75% exposure (zero cash interest assumed), stressed
costs and risk limits. A passing screen is only a candidate for additional
robustness/forward testing, not evidence of future profitability.

```sh
python3 research_lab.py
```

The first run prompts for paper-only keys, saves verified historical development
bars in an ignored, private local cache, and writes the private report under
`historical-output/`. Neither raw data nor credentials go to GitHub; later runs
use the cached bars without authentication. `--refresh` deliberately re-downloads.

```sh
python3 allocation_lab.py
```

Two distinct, predeclared risk-allocation hypotheses (volatility targeting and
inverse-volatility allocation) use the existing development cache, no API key
prompt and no holdout data. Compare identical windows with the passive benchmark
and cost stress. These are simplified unlevered variants, not replications of
the cited academic strategies. All results remain private locally.

## Academic and official issuer evidence

The research desk also examines the publicly downloadable Kenneth French
academic portfolios and iShares issuer monthly NAV total returns. The original
publisher pages identify the datasets; downloads live only under the ignored
`.research-cache/` directory and resulting reports under ignored
`historical-output/`. Those are **descriptive research** and **retrospective
monthly approximations**, not replicas of investable academic portfolios or
validated executable strategies. Monthly drawdowns can materially understate
daily risk, so these runs cannot qualify a strategy for the paper operator.

## Optional Mac Keychain storage (paper credentials only)

The owner can avoid retyping keys by running:

```sh
python3 paper_credentials.py setup
```

Apple's native hidden password prompts store two entries in the local login
Keychain. The program checks the paper-only account with a GET; it never prints
the keys or account details. Subsequent research scripts use the Keychain pair
when both exist, or explicit environment variables if both are present. The
user can remove the Quant Desk paper entries using Keychain Access and revoke the
paper keys at Alpaca. Do not put keys in .env files, GitHub, shell history or
chat. This doesn't make the keys accessible while the Mac is offline, and
doesn't enable live trading or automatic broker order submission.
