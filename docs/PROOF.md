# Proof run: an honest test of one toy strategy

This is the worked example the harness was built around: the EMA/ATR cross in
`src/fbt/strategies/ema_atr.py`, tested end to end on both pairs.
Nothing here was tuned to look good. A negative result is a successful proof; the
harness is the deliverable, and this example shows that it can say "no".

## What was run

* **Data**: IC Markets M1 exports, in full, from 2015-01-02 to 2026-11-24. Never
  copied into this repo; read from a local directory supplied with `--data-dir` or
  `$FBT_DATA_DIR`. The bars are a broker feed and are not redistributed here.
* **Timeframe**: M15, built by the segment-aware resampler. GBPUSD: 4,433,529 M1 bars
  became 295,948 M15 bars (626 trading segments, 593 partial buckets dropped).
  USDJPY: 4,431,415 M1 bars became 295,963 M15 bars (626 segments, 592 dropped).
* **Strategy**: `EmaAtrCross`, fast EMA crossing a slow EMA, entered next bar at
  market, stopped at `atr_mult * ATR(14)`, long and short, one position at a time.
  Nothing else: no session filter, no take profit, no trailing stop.
* **Optimisation**: `fast` in 8/12/16/20/26, `slow` in 40/50/65/80/100,
  `atr_mult` in 1.5/2.0/2.5/3.0 (100 combinations), maximising Sharpe on each
  four-week training block. The winning parameters are then frozen for the next,
  unseen week.
* **Windows**: rolling 28-day training, 7-day validation, 7-day step, 3 days of
  warmup bars with entries disabled before the measured block. The full history
  allows 617 windows per pair; GBPUSD's run stopped at 405 because the account hit
  the ruin floor in November 2022.
* **Costs**: the pair's typical spread (0.6 pips GBPUSD, 0.7 pips USDJPY), 0.2 pips
  slippage per fill, 7 USD per lot round-turn commission, 30:1 leverage.
* **Sizing**: fixed risk, 0.5% of current equity to the protective stop. Fixed lots
  is available with `--sizing fixed_lots --lots 0.1`; the fixed-lot variant was run
  first and produced the same conclusion, with the account ruined sooner.
* **Ruin rule**: the run stops if equity falls below 10% of the start, because
  later windows would test a strategy the account can no longer fund. GBPUSD hit
  this on the week ending 2022-11-04 (equity 994.85 of 10,000).

Reproduce with:

```bash
.venv/bin/python scripts/run_proof.py
```

Artefacts for each pair are written to `out/<PAIR>/`: `summary.md` (the readable
report), `summary.json`, `windows.csv` (every window's parameters and results),
`trades.csv`, `params.csv`, `equity_curve.csv` and `equity_curve.png`.

## GBPUSD result

Coverage: 405 weekly validation windows, 2015-01-30 to 2022-11-04, then ruin.
3,539 out-of-sample trades.

| statistic | out of sample |
|---|---|
| total return | **-90.05%** |
| annualised return | -25.72% |
| maximum drawdown | -91.13% |
| win rate | 22.58% |
| profit factor | 0.87 |
| expectancy per trade | -2.55 |

| overfitting check | in-sample | out-of-sample |
|---|---|---|
| median annualised return | 86.86% | **-30.35%** |
| mean Sharpe | 2.30 | -2.31 |
| mean profit factor | 1.72 | 1.37 |
| profitable windows | 84.69% | 40.49% |

Return efficiency (out-of-sample share of the in-sample annualised return, medians):
**-0.35**. The optimiser found a parameter set that made 87% a year on the training
weeks; the same parameters lost 30% a year on the weeks immediately after.

**Verdict: does not survive out of sample.** It loses money after costs, its profit
factor is below 1, fewer than half its windows are profitable, and the in-sample edge
does not transfer at all.

## USDJPY result

Coverage: all 617 weekly validation windows, 2015-01-30 to 2026-11-24 (the last one
is partial). 5,214 out-of-sample trades.

| statistic | out of sample |
|---|---|
| total return | **-74.07%** |
| annualised return | -10.80% |
| maximum drawdown | -82.14% |
| win rate | 23.48% |
| profit factor | 0.91 |
| expectancy per trade | -1.42 |

| overfitting check | in-sample | out-of-sample |
|---|---|---|
| median annualised return | 88.79% | **-21.82%** |
| mean Sharpe | 2.38 | -1.47 |
| mean profit factor | 1.79 | 1.80 |
| profitable windows | 82.14% | 42.37% |

Return efficiency (medians): **-0.25**.

**Verdict: does not survive out of sample.** Same shape as GBPUSD: a large in-sample
edge, a negative out-of-sample result, and a profit factor below 1 after costs.

## What this means

* The simple EMA/ATR cross does not survive walk-forward testing on either pair, on
  twelve years of M1 data, at realistic retail costs. That is a useful result: it
  means the harness is not flattering every strategy it sees.
* The overfitting measure is stark: in-sample Sharpe around 2.3 versus roughly -1.5
  to -2.3 out of sample, and a negative share of the in-sample return surviving. The
  optimiser was fitting the training month, as optimisers do.
* The 20-23% win rate with a profit factor just below 1 is the classic shape of a
  trend-following entry with no edge in the cost regime tested: many small stops,
  too few large winners to pay for them.
* Do not read the mean annualised return rows as evidence either way. A handful of
  extreme weeks can make a mean enormous in either direction. The median is the
  headline; both are shown for transparency.
* These numbers are specific to this strategy, this timeframe, these costs and this
  sizing model. Changing any of them changes the result; that is exactly why they are
  stated here and recorded per window in `windows.csv`.

## Caveats

* Costs are plausible retail numbers, not any specific account. With a wider
  spread or more slippage the result gets worse, not better.
* The account currency for USDJPY is JPY (the pair's quote currency), so its equity
  figures are in JPY. Percentage returns and all risk statistics are unaffected.
* The spread is charged once per round trip (backtesting.py applies its spread on the
  entry order), commission on both sides, and slippage on every fill. There is no
  swap/financing, no partial fill and no variable spread. These are disclosed in
  `src/fbt/costs.py`.
* The two pairs are separate runs with separate accounts, not a portfolio.
