# Liquidity Sweep / MSS / FVG: honest walk-forward test

The strategy is a Pine Script, recorded verbatim in
[`strategies/pine/liquidity-sweep-mss-fvg.pine`](../strategies/pine/liquidity-sweep-mss-fvg.pine)
and translated in
[`src/fbt/strategies/liquidity_sweep_mss_fvg.py`](../src/fbt/strategies/liquidity_sweep_mss_fvg.py).
It was run as written on M5 (the primary timeframe), M15 and H1, on GBPUSD and
USDJPY, over the full 2015-01-02 to 2026-11-24 history, as a walk-forward with the
harness defaults, under two cost models, plus a risk-normalised account as a
supplementary scale-free diagnostic. Nothing was tuned: the optimiser's grid
holds only the values the script was written with, so no parameter was ever fitted.

## The short answer

**No, there is no edge here.** Tested on eleven years of both pairs at the script's
own settings, the setup loses money, for a reason the funnel makes visible: it finds
a 2R winner 30% of the time when it needs 33% before costs and 38% after them. If the
chart showed a rising equity line, the display was doing the persuading: the same rules
at TradingView's own commission and slippage, with no spread at all, lose *more* than
the realistic retail model does, so the gap between the chart and this report cannot be
a costing artifact.

At M5, the script's primary timeframe, the loss is statistically
unambiguous: mean -0.175R per trade over 6,699 out-of-sample GBPUSD trades
(t = -11.3), and -0.167R over 2,355 USDJPY trades (t = -6.4) at a position size the
account can carry. At M15 it also loses, less badly. At H1 it is a coin flip: +0.009R
per trade over 674 trades (t = 0.2), which is indistinguishable from zero and fails
the harness's criteria anyway.

None of the eighteen runs survives out of sample under the harness's criteria.

The mechanism is not costs alone, and it is not the timeout. At zero cost the setup
is essentially a fair coin (gross +0.05R on GBPUSD H1, -0.03R on GBPUSD M5); the
spread and commission are what turn it into a loser, and they are 3% to 23% of the
risk per trade depending on timeframe. The M5 win rate is 33.0% against a 33.3%
break-even at a clean 2:1; after costs the realised winner is only 1.67R, which needs
a 37.5% hit rate, and the setup does not have it.

| question | answer |
|---|---|
| survives out of sample? | no, 0 of 18 runs pass the harness's four criteria |
| M5 out-of-sample return, GBPUSD, realistic costs | **-13.35%**, max drawdown -13.44%, PF 0.82, win rate 33.0%, 6,699 trades |
| M5 out-of-sample return, USDJPY, realistic costs | **-67.43%**, max drawdown -81.42%, PF 0.90, win rate 35.7%, 642 trades (see the sizing note: the 1-lot account ran out of margin) |
| setups that expired before entry at M5 | 7,180 of 121,487 sweeps (5.9%) on GBPUSD; 7,221 of 113,481 (6.4%) on USDJPY |
| is spread + commission larger than the median win at M5? | **no**. It is 1.70 pips against a 22.4-pip median win on GBPUSD (7.6%), and 1.91 against 21.3 (9.0%) on USDJPY. Only 0.5% of winners are smaller than the round-trip cost |
| does it have an edge before costs? | barely anything: gross mean R is -0.03 on GBPUSD M5, -0.00 on M15, +0.05 on H1; none is statistically distinguishable from zero |
| does Pine's own cost model flatter it? | **no, the opposite.** Pine's 0.01% commission costs 2.82 pips per lot round turn on GBPUSD against 1.70 for the realistic model, so the fidelity run is *worse* at every timeframe |

The follow-up question - can the four inputs be tuned into an edge - is answered in
[`LIQUIDITY-SWEEP-OPTIMISE.md`](LIQUIDITY-SWEEP-OPTIMISE.md): over 48 slice-years it
does not, and the tuned run earns a lower mean R than the untuned one.

## What was run

* **Data**: IC Markets M1 exports, read from a local directory supplied with
  `--data-dir` (or `$FBT_DATA_DIR`) and never copied into the repository. The bars are
  a broker feed and are not redistributed here; section 8 explains how to supply your
  own. The segment-aware resampler cuts the series at weekend and holiday gaps and
  drops partially covered buckets rather than inventing bars. Bar counts:
  M5 884,965 GBPUSD / 884,121 USDJPY; M15 295,948 / 295,963; H1 74,105 / 74,117. The
  M5 GBPUSD resample dropped 4,420 partially covered buckets out of 889,385 rather than
  presenting them as full bars.
* **Protocol**: the harness defaults. 28-day training block, 7-day validation block,
  7-day step, 3 days of warmup bars with entries disabled before the measured block,
  rolling through the whole history, validation equity stitched into one out-of-sample
  curve, ruin stop at 10% of starting cash. 617 windows per full-history run.
* **The optimiser is pinned**: `PARAM_RANGES` contains exactly one value per input
  (`pivot_length = 3`, `structure_length = 5`, `max_wait_bars = 30`,
  `reward_risk = 2.0`), so every window runs the script as written. The walk-forward
  machinery is unchanged, but there is nothing to fit, which changes what the
  in-sample/out-of-sample gap means: it measures whether the edge is stable from one
  period to the next, not how much an optimiser overfitted. With a fitted grid the
  in-sample numbers would look better and the gap bigger; with the defaults it is an
  honest stability check.
* **Sizing and fills**: Pine's `default_qty_value = 1` is one standard lot (100,000
  units) on `initial_capital = 1,000,000`, which is the size the harness trades.
  `process_orders_on_close = true` is reproduced with `trade_on_close=True`: the
  signal bar's own close is the entry price and the bracket is first evaluated on the
  following bar.
* **Timeframes**: M5 primary (the script's own timeframe), then M15 and H1 because the
  setups are structural rather than intraday. The 30-bar clock is 2h30m on M5, 7h30m
  on M15 and 30h on H1; section 2 reports what that actually costs.
* **Two cost models, same sizing, so the difference is purely cost**:
  * `realistic`: the harness's retail numbers, spread 0.6 pips GBPUSD / 0.7 USDJPY,
    0.2 pips slippage per fill, 7 USD per lot round-turn commission, 30:1 leverage.
    Round trip 1.70 pips (GBPUSD) / 1.91 (USDJPY at the 11-year median price).
  * `pine`: Pine's declaration as closely as the harness can express it. No spread
    (TradingView does not model one), `slippage = 1` tick (0.1 pip on both pairs),
    `commission = 0.01%` of the filled order's value per side, and no leverage cap
    (Pine's `margin_long = 0`), stood in as 500:1. Round trip 2.82 pips (GBPUSD) /
    2.51 (USDJPY).
* **A third, supplementary account model, `risknorm`**: realistic costs but 0.5% of
  current equity risked to the stop, the harness's default sizing. Pine's fixed 1 lot
  is a small position on 1,000,000 USD and a very large one on 1,000,000 JPY, so this
  mode is the one that compares the setup across pairs instead of comparing account
  currencies. It is a diagnostic, not Pine's script.
* **Verdict rule**: the harness survives a strategy only if the stitched out-of-sample
  return is positive, profit factor is above 1.1, more than half the validation windows
  are profitable, and at least 40% of the in-sample annualised return survives
  (`return_efficiency > 0.4`).

Artefacts for every run are written under `<--out>/<PAIR>/<TF>/<MODE>/`:
`summary.md`, `summary.json`, `windows.csv` (per-window parameters and IS/OOS stats),
`trades.csv`, `equity_curve.png`, plus `study_record.json` with the setup funnel.
The consolidated table is `results/study_combined.csv`.

## 1. Out-of-sample results

All eighteen runs, stitched out-of-sample curve. Return, drawdown and PF are the
harness's own definitions; "R" is the trade's P&L over the money at risk at entry, so
it is independent of account size. A run marked "ruin" stopped at the 10% floor.

### M5 (primary)

| pair | costs | OOS return | max DD | PF | win rate | trades | mean R | t | verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| GBPUSD | realistic | **-13.35%** | -13.44% | 0.82 | 33.0% | 6,699 | -0.175 | -11.3 | fails all 4 |
| GBPUSD | pine | **-21.01%** | -21.08% | 0.73 | 32.8% | 6,699 | -0.303 | -18.1 | fails all 4 |
| GBPUSD | risknorm | -90.13% (ruin, 198/617 windows) | -90.35% | 0.74 | 32.2% | 2,161 | -0.188 | -6.9 | fails all 4 |
| USDJPY | realistic | **-67.43%** | -81.42% | 0.90 | 35.7% | 642 | -0.133 | -2.7 | fails all 4 |
| USDJPY | pine | -98.27% (ruin, 63/617 windows) | -98.87% | 0.85 | 35.5% | 625 | -0.209 | -3.8 | fails all 4 |
| USDJPY | risknorm | -90.68% (ruin, 220/617 windows) | -90.72% | 0.79 | 34.2% | 2,355 | -0.167 | -6.4 | fails all 4 |

The two GBPUSD M5 rows at Pine's own sizing (1 lot on 1,000,000 USD) and full history
are the headline: **the strategy loses 13.4% of the account over 11 years at realistic
retail costs, with a 13.4% peak-to-trough drawdown, a 0.82 profit factor and a mean
loss of 0.175R per trade over 6,699 trades.** That last number has a t-statistic of
-11.3: this is not a bad run of luck.

The USDJPY 1-lot rows need the sizing caveat below, but the `risknorm` row removes it:
with 0.5% risk per trade the USDJPY account still ruins, because -0.167R per trade over
2,355 trades is an unstoppable bleed regardless of position size. The harness's ruin
floor is what stops these runs, which is the rule working as designed: a fixed lot size
the account can no longer fund is not a strategy anyone can trade.

### M15

| pair | costs | OOS return | max DD | PF | win rate | trades | mean R | t | verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| GBPUSD | realistic | -3.53% | -4.42% | 0.91 | 34.5% | 2,443 | -0.089 | -3.4 | fails all 4 |
| GBPUSD | pine | -6.32% | -6.85% | 0.85 | 34.3% | 2,443 | -0.156 | -5.7 | fails all 4 |
| GBPUSD | risknorm | -70.71% | -71.62% | 0.85 | 34.5% | 2,443 | -0.089 | -3.4 | fails all 4 |
| USDJPY | realistic | -69.54% | -75.06% | 0.79 | 30.9% | 204 | -0.181 | -1.9 | fails all 4 |
| USDJPY | pine | -90.74% (ruin, 127/617) | -93.50% | 0.89 | 35.0% | 468 | -0.100 | -1.5 | fails all 4 |
| USDJPY | risknorm | -65.74% | -69.86% | 0.86 | 35.9% | 2,302 | -0.080 | -3.0 | fails all 4 |

M15 is a smaller loss per trade than M5 but still negative, and the `risknorm` rows
show that the negative edge compounds to a 65% to 71% loss when the position is sized
to the account. The USDJPY "realistic" 1-lot row is degenerate: only 204 trades survive
the margin filter out of 4,986 signals, so its numbers are not evidence about the setup
(see the sizing note).

### H1

| pair | costs | OOS return | max DD | PF | win rate | trades | mean R | t | verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| GBPUSD | realistic | +0.62% | -2.67% | 1.03 | 40.8% | 674 | +0.009 | 0.2 | fails PF, windows, efficiency |
| GBPUSD | pine | -0.15% | -3.00% | 0.99 | 39.9% | 674 | -0.016 | -0.3 | fails all 4 |
| GBPUSD | risknorm | +2.05% | -18.01% | 1.01 | 40.8% | 674 | +0.009 | 0.2 | fails PF, windows, efficiency |
| USDJPY | realistic | -62.08% | -84.51% | 0.96 | 40.5% | 556 | +0.008 | 0.1 | fails all 4 |
| USDJPY | pine | -100.00% (ruin, 532/617) | -100.00% | 0.93 | 40.1% | 556 | -0.011 | -0.2 | fails all 4 |
| USDJPY | risknorm | +1.01% | -13.47% | 1.00 | 40.7% | 664 | +0.006 | 0.1 | fails PF, windows, efficiency |

H1 is the only timeframe that does not clearly lose, and it does not clearly win
either: +0.009R per trade with a t-statistic of 0.2 is a coin flip. The profit factor
is 1.03, a third of the weeks are profitable out of sample, and the drawdown
(-18.0% under risk-normalised sizing) is large next to a +2.05% return. A quarter of
the H1 trades never reach either bracket and are closed at the end of the validation
week (27.4% at H1 against 5.5% at M5), so the H1 per-trade statistics are also the
noisiest. Calling this an edge would be exactly the mistake the walk-forward is
designed to catch.

## 2. The M5 questions, one at a time

### 2.1 How many setups expire before they trigger?

| pair (M5, realistic) | sweeps | structure shifts | FVGs | signals | entries | expired (30 bars) | invalidated (price beyond sweep) | cancelled by opposing setup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | 121,487 | 43,959 | 33,404 | 15,899 | 6,705 | 7,180 (5.9%) | 83,627 (68.8%) | 14,291 (11.8%) |
| USDJPY | 113,481 | 41,086 | 31,642 | 15,137 | 643 | 7,221 (6.4%) | 77,667 (68.4%) | 13,011 (11.5%) |

The timeout is not what kills these setups. **5.9% of sweeps on GBPUSD and 6.4% on
USDJPY expire on the 30-bar clock at M5**, and the share barely changes with
timeframe (6.0% on M15, 5.4% to 5.8% on H1) even though the clock runs from 2h30m to
30 hours. The dominant killer is price taking out the sweep extreme, which ends 68% to
69% of setups at every timeframe, followed by a setup being cancelled by the opposing
direction's structure shift (11% to 12%).

So shortening or lengthening `maxWaitBars` will move almost nothing; the setup is
killed by the market, not by the clock. The 30-bar default is not the reason M5 loses.

Signals and entries differ because a signal that fires while a position is already open
is not taken (`strategy.position_size == 0` is Pine's gate): 3,336 such signals on
GBPUSD, 5,858 more during the warmup bars where the harness disables entries, and the
remainder on USDJPY are orders the broker could not margin in the 1-lot account.

### 2.2 Is the cost per trade larger than the median win?

No, not at M5 and not anywhere else.

| run | round-trip cost (pips) | median win (pips) | cost / median win | median risk (pips) | cost / median risk | winners smaller than cost |
|---|---:|---:|---:|---:|---:|---:|
| GBPUSD M5 realistic | 1.70 | 22.4 | 7.6% | 13.3 | 12.8% | 0.5% |
| GBPUSD M5 pine | 2.82 | 23.4 | 12.1% | 12.5 | 22.6% | 0.1% |
| USDJPY M5 realistic | 1.91 | 21.3 | 9.0% | 12.8 | 14.9% | 0.4% |
| USDJPY M5 pine | 2.51 | 22.2 | 11.3% | 11.8 | 21.3% | 0.0% |
| GBPUSD M15 realistic | 1.70 | 38.0 | 4.5% | 23.0 | 7.4% | 0.7% |
| GBPUSD H1 realistic | 1.70 | 67.2 | 2.5% | 52.5 | 3.2% | 1.8% |

The spreads and commissions here are not eating the wins: the median winner is 8.8 to
40 times the round-trip cost, and fewer than 2% of winners are smaller than the cost.
Measured against the *risk* per trade, however, the cost is 12.8% of the median stop
distance at M5 on GBPUSD (22.6% at Pine's costs), 7.4% at M15 and 3.2% at H1. Because
the stop is the sweep extreme, M5 stops are tight: a quarter of them are under 9 pips.
That is enough to matter.

It is also why the two cost models diverge most at M5, as expected: Pine's 0.01%
commission on a full lot is 13 USD per side, which is 2.6 pips per round turn, against
a realistic all-in 1.7 pips (0.6 spread + 0.4 slippage + 0.7 commission) and Pine's own
all-in 2.8 (2.6 commission + 0.2 slippage). At M5 the Pine model is 66% more expensive
per trade than the realistic one and turns a -13.4% result into -21.0%. At H1, where
the median stop is 52 pips, the same cost difference is 3.2% against 5.5% of risk and
the results are within 0.8 percentage points of each other. The cost weight scales
with 1/timeframe, as expected; the direction of the finding is
just that it is not the main problem.

The honest accounting: the round trip costs 0.148R per trade on average at M5 on
GBPUSD (1.70 pips against a mean risk of 16.2, and the risk distribution is skewed:
a quarter of the stops are under 9 pips, so the small-risk trades pay a much bigger
share of R). At Pine's costs it is 0.272R. Mean net R is -0.175 and mean gross R is
-0.027. **Costs are roughly 0.15R of the 0.18R loss, but the gross strategy is not
profitable either.** At zero cost it is a break-even coin flip, not a winner.

## 3. Degradation: in-sample against out-of-sample

Because the optimiser is pinned to a single value per input, in-sample and
out-of-sample runs use identical parameters. The gap below is therefore not
overfitting shrinkage; it is how much the same edge changed from the four-week block
to the next unseen week.

| pair | TF | costs | IS median annualised | OOS median annualised | gap (pp) | IS mean Sharpe | OOS mean Sharpe | IS profitable windows | OOS profitable windows |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M5 | realistic | -1.20% | -1.55% | +0.36 | -1.77 | -2.39 | 27.9% | 37.7% |
| GBPUSD | M5 | pine | -1.84% | -2.41% | +0.57 | -2.73 | -3.58 | 20.6% | 32.1% |
| GBPUSD | M5 | risknorm | -43.07% | -48.61% | +5.54 | -3.09 | -3.51 | 14.6% | 29.8% |
| USDJPY | M5 | realistic | -57.64% | 0.00% | -57.64 | -1.40 | -1.32 | 35.4% | 4.7% |
| USDJPY | M5 | pine | -52.60% | -62.42% | +9.82 | -0.89 | -1.78 | 41.3% | 42.9% |
| USDJPY | M5 | risknorm | -39.49% | -43.47% | +3.98 | -2.65 | -3.30 | 25.5% | 35.5% |
| GBPUSD | M15 | realistic | -0.40% | -0.50% | +0.10 | -0.74 | -1.19 | 42.4% | 43.8% |
| GBPUSD | M15 | pine | -0.62% | -0.76% | +0.14 | -1.09 | -1.66 | 38.3% | 41.7% |
| GBPUSD | M15 | risknorm | -8.51% | -11.22% | +2.71 | -0.89 | -1.36 | 40.7% | 43.0% |
| USDJPY | M15 | realistic | -17.51% | 0.00% | -17.51 | -0.26 | -1.72 | 45.9% | 3.7% |
| USDJPY | M15 | pine | -39.68% | -76.30% | +36.62 | -0.43 | -1.26 | 40.9% | 40.9% |
| USDJPY | M15 | risknorm | -7.25% | -9.12% | +1.87 | -0.80 | -1.38 | 41.2% | 43.3% |
| GBPUSD | H1 | realistic | -0.23% | 0.00% | -0.23 | -0.34 | -0.97 | 46.8% | 34.4% |
| GBPUSD | H1 | pine | -0.27% | 0.00% | -0.27 | -0.44 | -1.11 | 45.3% | 33.6% |
| GBPUSD | H1 | risknorm | -1.08% | 0.00% | -1.08 | -0.32 | -1.02 | 42.0% | 33.9% |
| USDJPY | H1 | realistic | -9.13% | 0.00% | -9.13 | +0.03 | -0.90 | 46.6% | 28.4% |
| USDJPY | H1 | pine | -16.52% | 0.00% | -16.52 | -0.08 | -0.92 | 45.0% | 32.8% |
| USDJPY | H1 | risknorm | -0.78% | 0.00% | -0.78 | -0.06 | -0.89 | 47.7% | 33.0% |

Two things are worth reading carefully.

**The harness's "return efficiency" is undefined in every row** because the
in-sample median annualised return is negative or zero. Dividing a negative
out-of-sample return by a negative in-sample return would produce a meaningless
positive ratio, so `fbt.metrics.degradation` reports `None` and the mechanical verdict
fails that criterion. The percentage-point gap is the usable degradation figure here,
and it is small where the strategy is small: the strategy was already losing in the
training month, so there was nothing to overfit and nothing to decay. That is not
reassuring, it is the other failure mode: a consistently negative edge.

**Where the OOS median is exactly 0.00%** (the USDJPY 1-lot H1 rows and the USDJPY
"realistic" M15 row), the median validation week simply had no trade, so the median
return is zero and the annualised figure is zero. Those rows belong to the degenerate
1-lot-on-1M-JPY account, not to a statement about the strategy.

The single large degradation is USDJPY M15 Pine (in-sample -39.7% a year, out of
sample -76.3% a year): same parameters, much worse period.

## 4. The edge, without the account size in the way

Mean R per trade is the cleanest cross-pair, cross-timeframe measure, because it is
independent of position size and account currency.

| pair | TF | run | trades | mean R (net) | t | mean R (gross) | mean R, resolved only |
|---|---|---|---:|---:|---:|---:|---:|
| GBPUSD | M5 | realistic 1 lot | 6,699 | -0.175 | -11.3 | -0.027 | -0.192 |
| GBPUSD | M15 | realistic 1 lot | 2,443 | -0.089 | -3.4 | -0.002 | -0.114 |
| GBPUSD | H1 | realistic 1 lot | 674 | +0.009 | +0.2 | +0.046 | -0.100 |
| USDJPY | M5 | risknorm | 2,355 | -0.167 | -6.4 | +0.015 | -0.184 |
| USDJPY | M15 | risknorm | 2,302 | -0.080 | -3.0 | +0.023 | -0.112 |
| USDJPY | H1 | risknorm | 664 | +0.006 | +0.1 | +0.056 | -0.064 |

For USDJPY the risk-normalised run is quoted because the 1-lot runs are distorted by
margin rejections (section 5); on GBPUSD both account models take the same signals, so
the R statistics are identical and only the percentage returns differ. The M5 rows
cover fewer windows than the rest because the risk-normalised account hits the ruin
floor at window 198 (GBPUSD) and 220 (USDJPY) of 617.

"Gross" adds the round-trip cost back per trade, i.e. what the same trades would have
paid at zero spread and zero commission. "Resolved only" drops the trades the harness
closed at the end of a validation block (5.5% of M5 trades, 27.4% of H1 trades).

Read together: the strategy is a coin flip at best before costs, slightly negative
after costs at M5 and M15, and every sample that is free of the block-end artefact
(the "resolved only" column) is negative. The M5 measurement is the strongest in the
study and it says the setup is worse than a coin flip: 6,699 trades, -0.175R each,
t = -11.3, split almost evenly between longs (-0.183R) and shorts (-0.167R), so it is
not a directional bias in one direction of the pair.

How the trades ended, GBPUSD realistic costs:

| TF | at target | at stop | neither (block end) | median risk | median hold |
|---|---:|---:|---:|---:|---:|
| M5 | 30.1% | 64.4% | 5.5% | 13.3 pips | 20 bars |
| M15 | 29.1% | 60.5% | 10.3% | 23.0 pips | 18 bars |
| H1 | 22.7% | 49.9% | 27.4% | 52.5 pips | 18 bars |

With a 2:1 target the break-even hit rate is 33.3% before costs. M5 achieves 30.1%,
which is the whole story: the setup finds 2R winners about as often as chance, minus
one or two points. Raising the timeframe raises the realised reward per winner (the
mean winning trade is +1.67R at M5 after costs and +1.91R at H1) but lowers the hit
rate, and the two effects cancel to roughly zero.

## 5. The two cost runs, compared

Both runs use Pine's own sizing (1 lot on 1,000,000) and Pine's close fills, so the
only difference is the cost model. Pine's declaration is not the cheaper one:

| run | realistic | pine (Pine's own) | difference |
|---|---:|---:|---:|
| GBPUSD M5 OOS return | -13.35% | -21.01% | -7.66 pp |
| GBPUSD M15 OOS return | -3.53% | -6.32% | -2.79 pp |
| GBPUSD H1 OOS return | +0.62% | -0.15% | -0.77 pp |
| USDJPY M5 OOS return | -67.43% | -98.27% (ruin) | -30.84 pp |
| round-trip cost, GBPUSD | 1.70 pips | 2.82 pips | +66% |
| round-trip cost, USDJPY | 1.91 pips | 2.51 pips | +31% |

If anything the TradingView backtest was *pessimistic* about costs, not optimistic:
`commission_value = 0.01` percent is 13 USD per side on a 130,000 USD lot, while a raw
retail account pays about 3.50 USD per side plus a 0.6-pip spread. The TradingView chart
was therefore not flattered by free trading. The gap it hid is the spread. The spread
is real, 0.6 pips or 4.5% of the median M5 stop, but it is not what makes the strategy
lose: section 4 shows it losing before costs too.

The sizing assumption deserves stating: Pine's `default_qty_value = 1` is read here as
one standard lot (100,000 base-currency units), which is how a CFD forex symbol such as
IC Markets' quotes `1` on TradingView. If the data feed instead treats one
contract as one unit, the absolute P&L shrinks by 100,000, but every percentage here is
scale-invariant (costs scale with size too), so the conclusion is unchanged.

### The USDJPY sizing caveat, stated plainly

Pine's `currency` default is the instrument's own currency, which for a forex symbol is
normally its quote currency, so `initial_capital = 1,000,000` is 1,000,000 USD on
GBPUSD and 1,000,000 JPY on USDJPY,
where one lot is about 15,000,000 JPY of notional. A 1-lot position on that account
needs half the equity as margin at 30:1, so once the account falls it can no longer
fund its own lot size: the USDJPY 1-lot M5 run had 8,586 orders rejected by the broker
against 642 trades, and the M15 run 2,928 rejected against 204. Those rows are not
evidence about the setup, which is why the `risknorm` rows exist. They confirm the
conclusion at a position size the account can actually carry: -0.167R per trade at M5,
-0.080R at M15, +0.006R at H1. On TradingView the same script on a JPY-denominated
symbol would have shown a far more violent equity curve than on GBPUSD for exactly this
reason, and that difference is account currency, not signal quality.

## 6. What could not be reproduced exactly from the Pine

Every one of these is disclosed in the module docstring as well.

**Reproduced exactly**

* `process_orders_on_close = true`. The harness now supports it
  (`Costs(trade_on_close=True)`): the market order fills at the signal bar's close and
  the bracket is first evaluated on the next bar, so the entry bar's own high and low
  cannot trigger the stop or target. This was the item most likely to bias the result
  and it is a real reproduction, not an approximation; a unit test pins the entry time
  and price to the signal bar.
* Pivot confirmation timing. `ta.pivothigh(high, 3, 3)` returns `high[3]` only on the
  bar where the third bar to the right closes. The translated arrays carry the value on
  that confirmation bar, so the state machine can never see a swing before Pine would.
* The state machine itself: sweep from idle only, the MSS close against
  `ta.lowest(low[1], 5)` / `ta.highest(high[1], 5)`, the first same-direction FVG with
  `low = high` and `high = low[2]` (mirrored for bullish), the cancel-opposing rule in
  both places, the timeout and sweep-extreme invalidation checked before anything else
  on the bar, the retest requiring `bar_index > zoneBar` and both `close` beyond the
  zone and `close` beyond `open`, entry at the close, stop at the sweep extreme,
  `rewardRisk` target, `pyramiding = 0` behind a `position_size == 0` gate, the
  direction filter, and the both-sides-on-one-bar ambiguity guard.
* `strategy.commission.percent`, via `Costs(commission_pct=0.0001)`: the same fraction
  of the filled order's value on every fill.

**Different, with the direction of the bias**

* **Stop and target inside the same bar.** `backtesting.py` resolves an ambiguous bar
  stop-first on both sides. Pine's broker emulator also assumes the worst case, but it
  is an assumption in both engines, so a different resolution would have flattered the
  result, never hurt it.
* **Pivot ties.** The translation requires the candidate to be strictly higher (lower)
  than every bar on both sides, so a plateau of equal highs or lows produces no pivot.
  TradingView does not document its tie rule. Skipping a tied pivot only delays the
  liquidity reference by a bar or two; direction unknown, magnitude small on
  tick-indexed FX.
* **Spread placement.** The harness charges the round trip at the entry fill, so the
  entry sits 0.7 pips (realistic) below or above the signal close while the stop and
  target stay at fixed prices. The net round-trip cost is right, but it shrinks the
  realised reward:risk below 2.0: the mean winning trade is +1.67R at M5 rather than
  +2.0R. Pine, with no spread, would show the full 2R. This biases the harness's M5
  result *against* the strategy; at H1, where the stop is 50 pips, it is negligible.
* **Slippage on take-profit fills.** The harness charges slippage on every fill
  including passive limits; Pine charges it on market and stop fills only. Slightly
  against the strategy.
* **Block-end closes.** `finalize_trades` closes whatever is open on the last bar of
  each measured block. That is 5.5% of M5 trades but 27.4% of H1 trades, and on this
  sample those H1 closures averaged +0.30R, which flatters H1 relative to an
  always-in-market account. Direction: against the "H1 is break-even" reading.
* **No swap/financing, constant spread, no partial fills, no variable spread, no
  tick-level path inside a bar.** Both engines share the first three; the last two are
  approximations in both.
* **Display-only Pine sections** (labels, measurement boxes, plots, dashboard and
  signal tables, alerts) were not transcribed and do not affect orders. The exported
  source ends after the long-entry block and says so.
* **Bars are not TradingView's bars.** They are IC Markets M1 aggregated into M5 / M15
  / H1 by the segment-aware resampler, which drops partially covered buckets (4,420 of
  889,385 M5 buckets on GBPUSD). TradingView's own bar boundaries and
  weekend handling will differ slightly, so bar-for-bar trade matching is not possible.

**Verdict on fidelity**: the translation is faithful enough that the numbers mean
something. The two differences that could matter at M5 (spread-at-entry shrinking the
realised R, and slippage on limits) both work against the strategy, so if anything the
true Pine result on those trades would be marginally *less* bad than the realistic-cost
column while the Pine-cost column already charges more commission. None of the
disclosed differences is large enough to turn a -0.175R edge into a positive one.

## 7. What would be worth testing next (not run)

Listed only because the strategy fails. No parameter hunting was done, and none of
these was tested. They are hypotheses a second iteration could carry into the same
pipeline, with the same honest protocol:

1. **`rewardRisk` 1.0 to 1.5.** The measured hit rate at M5 is 30.1% with a realised
   win of 1.67R. The break-even hit rate at 1.5R is 40%, and the M5 win rate at the
   stop/target split suggests a nearer target would be reached far more often. This is
   the single most promising input to test, and the fixed 2R default is the least
   defensible choice in the script.
2. **A trend or higher-timeframe filter.** Every timeframe shows ~69% of setups dying
   when price takes out the sweep extreme, which is what happens when a sweep is
   traded against the prevailing flow. Sweeps in the direction of an H4/D1 bias (or
   only after a daily level) are the obvious filter, and it is a structural change, not
   a curve fit.
3. **`pivotLength` 5 or 7.** A 3-bar pivot is noise on M5; the "liquidity reference" is
   often the high of the last half hour. Longer pivots mean fewer, more meaningful
   sweeps, and the funnel would tell you immediately how many setups survive the
   change.
4. **`structureLength` 3 versus 8.** The MSS lookback is currently 5 bars. At 3 the
   shift confirms on almost any displacement; at 8 it requires a real swing. The
   in-sample/out-of-sample table would show whether the extra selectivity is real.
5. **The MSS bar's displacement.** Requiring a body larger than, say, 1 ATR on the
   structure-shift bar is the usual way this pattern is filtered, and it is a rule, not
   a fitted parameter.
6. **Session filter.** Restricting entries to London and New York would cut the number
   of M5 setups sharply (sweeps are a session-liquidity idea) and would also cut the
   cost drag per unit of movement. The harness supports it (`fbt.data.Session` with the
   broker clock documented).
7. **Do not test `maxWaitBars`.** 5.9% of setups expire on the clock at M5 against 69%
   killed by price; it is not the lever it looks like.

## 8. Reproducing

```bash
# the whole study: M5, M15, H1 on both pairs under all three cost/sizing models
.venv/bin/python scripts/run_liquidity_sweep.py

# one slice, e.g. the primary M5 result
.venv/bin/python scripts/run_liquidity_sweep.py --pairs GBPUSD --timeframes M5 \
    --modes realistic,pine --out /tmp/ls

# the supplementary risk-normalised account
.venv/bin/python scripts/run_liquidity_sweep.py --modes risknorm

# the tests that pin the translation
.venv/bin/python -m pytest tests/test_liquidity_sweep.py
```

The runs read M1 exports from `$FBT_DATA_DIR`, then `data/raw/`, then the committed
synthetic sample, in that order; `--data-dir` overrides all three. Exports must be
named `*<PAIR>_icmarkets-M1-No Session.csv` (plain CSV or `.csv.gz`). If none is
found the loader names the directory it checked and points at
`scripts/make_sample_data.py`, which generates a deterministic synthetic sample so
the pipeline can be exercised end to end without the broker's data.

The study ran on 2026-12-06 and took about 35 minutes wall clock for the eighteen
walk-forward runs on this machine, split into one process per pair.
