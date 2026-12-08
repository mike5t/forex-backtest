# forex-backtest

A walk-forward backtesting harness for forex strategies, and the honest study it was
built to run.

The project exists to answer one uncomfortable question: **when a trading rule looks
good on a chart, does it still work on data the rule has never seen, after realistic
broker costs?** The answer here is no, for every strategy tested, and the value of the
repository is the machinery and the reporting that make that answer hard to argue
with: every choice is stated, every number is reproducible from committed code, and
the failure modes are measured per year rather than summarised away.

It is the analytical half of a pair of projects. The companion application shows the
data pipeline and the interface; this one shows the statistics: translating a rule
into tested code, splitting time correctly, and reporting what the numbers do and do
not support.

## The question the study asks

Three questions, in increasing order of rigor:

1. **Does a simple trend rule survive out of sample?** An EMA cross with an ATR stop
   (a deliberately plain toy strategy, not a recommendation) is optimised on a rolling
   four-week block and then traded untouched on the following unseen week, for the
   whole history. A negative result here validates the harness: it is not flattering
   everything it is shown.
2. **Does a specific discretionary-style rule survive?** A Liquidity Sweep / MSS / FVG
   Pine Script is translated line by line into the same harness and run at its written
   inputs on three timeframes, under two cost models. Nothing is tuned, so the
   in-sample/out-of-sample gap measures whether the edge is *stable*, not whether an
   optimiser overfitted.
3. **Can tuning rescue it?** The script's own four inputs are optimised over a
   108-combination grid, one calendar year at a time, and compared against the fixed
   inputs on identical windows. This is the study that measures overfitting directly.

## The data

* **Instrument and period.** Two pairs, GBPUSD and USDJPY, M1 bars from **2015-01-02 to
  2026-11-24** - nearly twelve years, about 4.43 million M1 bars per pair.
* **Source.** IC Markets M1 exports, one CSV per pair with columns
  `Date,Time,Open,High,Low,Close,Volume`, `Date` as `YYYYMMDD` and `Time` as `HH:MM:SS`
  in broker server time (normally GMT+2/GMT+3). Weekends are absent: a Friday close is
  followed by a Monday open roughly 48 hours later.
* **Not redistributed.** These are a broker's bars, not a public dataset, so they are
  not committed. `data/sample/` holds a small **synthetic** sample instead, generated
  deterministically by `scripts/make_sample_data.py`, so the code runs on a fresh
  clone with no credentials and no licensed data. Section *Rerunning* explains how to
  point the same code at your own export.

**Cleaning and alignment.** Each step is in `src/fbt/data.py` and covered by tests:

* Only the OHLC columns are read. `Date` and `Time` are parsed into a single
  broker-clock index, the frame is sorted, and exact duplicate timestamps are dropped
  (keeping the last row).
* OHLC is validated, not silently repaired: a NaN, a `High` below the `Open`/`Close`, or
  a `High < Low` raises. One inverted bar poisons every indicator after it, so failing
  loudly is the only safe behaviour.
* Resampling works **inside contiguous trading segments**. The series is cut where the
  clock jumps by more than a day, so a bucket can never merge Friday's close with
  Monday's open, and empty weekend bars are never invented. This is the single most
  common way a naive `resample()` quietly fabricates a gap-open trade.
* A bucket is kept only if its real bars cover at least 90% of the bucket's duration.
  Session-edge stubs and data holes are **dropped and counted**, not presented as full
  bars. GBPUSD M1 → M15 keeps 295,948 bars from 4,433,529 M1 bars across 626 segments
  and drops 593 partial buckets; M5 drops 4,420 of 889,385.
* Bars are labelled by **open time**, matching TradingView, so a translated Pine rule
  that reads `high[1]` reads the same bar in both engines.

Full per-pair bar counts and resample reports are in [`docs/PROOF.md`](docs/PROOF.md)
and [`docs/LIQUIDITY-SWEEP.md`](docs/LIQUIDITY-SWEEP.md).

## Method, and why each choice was made

**Strategy translation.** Each strategy is a Pine-shaped Python class with
`init` / `next_bar` / `entry` / `exit` hooks (`src/fbt/strategy.py`) running on
`backtesting.py`. The point is not "similar"; it is that every Pine construct has a
recorded mapping and every construct that could not be reproduced exactly is written
down with the direction of its bias (`docs/PINE-TRANSLATION.md`). For example
`process_orders_on_close = true` is reproduced exactly and pinned by a unit test,
because getting it wrong would let the entry bar's own high and low trigger the stop -
the difference between a real result and a flattering one.

**In-sample versus out-of-sample.** Parameters are chosen on a 28-day training block
and then **frozen** for the next 7 days, which the optimiser never sees. Only the
validation weeks are stitched into the performance curve. Fitting and scoring on the
same bars is the single largest source of fake edges in retail backtesting, so the
split is structural rather than a configurable convention.

**Per-year walk-forward.** The tuning study runs one calendar year at a time, newest
first, restarting the account each year. Years are therefore independent measurements
rather than one long compounding curve that one good year can dominate, and each
year's decision is made only from data before it.

**The statistics, and why each one.** All are computed in `src/fbt/metrics.py` and
written per window, not just in aggregate:

* **`R` - P&L divided by the money at risk at entry.** The scale-free measure of edge:
  it is comparable across account sizes, account currencies and position sizing, which
  percentage returns are not. A USDJPY account quoted in yen and a GBPUSD account
  quoted in dollars cannot be compared on return, but they can be compared on mean R.
* **t-statistic on mean R.** Answers "could this average be zero?" from the dispersion
  and the trade count, instead of eyeballing a total return. A -0.175R mean over 6,699
  trades at t = -11.3 is not a bad run of luck; a +0.009R mean at t = 0.2 is
  indistinguishable from a coin flip and is reported as such.
* **Maximum drawdown.** The number an account actually experiences, and the input to
  the ruin rule: a run stops below 10% of starting cash rather than measuring
  arithmetic on pennies.
* **Expectancy per trade** (mean R, and in currency). A strategy can show a positive
  total return and still lose per trade on a lucky tail; the per-trade average is what
  compounds.
* **Profit factor and win rate against the break-even hit rate.** At a 2:1 reward:risk
  the break-even hit rate is 33.3% before costs. M5 achieves 30.1%, which is the whole
  result in one comparison and is why the report leads with it.
* **Degradation between in-sample and out-of-sample** - the percentage-point gap in
  median annualised return, and *return efficiency* (the fraction of the in-sample
  return that survives out of sample). Return efficiency is reported as `None` when
  the in-sample median is not positive, because a ratio of two negatives is
  meaningless; the report says so instead of printing it.
* **Medians alongside means.** A handful of extreme weeks can make a mean annualised
  return enormous in either direction, so the median is the headline and the mean is
  shown next to it for transparency.
* **A mechanical verdict.** A run "survives" only if the stitched out-of-sample return
  is positive, profit factor is above 1.1, more than half the validation windows are
  profitable, and at least 40% of the in-sample annualised return survives. The rule
  is fixed in code before the results are seen, so the conclusion cannot be chosen
  after the fact.

**Costs are part of the test, not an afterthought.** Spread is required; commission
and slippage are explicit. Defaults are plausible retail numbers (0.6 pips spread
GBPUSD / 0.7 USDJPY, 0.2 pips slippage per fill, 7 USD per lot round turn, 30:1
leverage). `src/fbt/costs.py` documents the exact mapping onto the broker and the
approximations that remain.

## Results

Every figure below is taken from the committed reports; nothing is estimated or
rounded up. Full tables, per-window parameters and the setup funnel are in the linked
documents.

| study | pair / timeframe | out-of-sample result | trades | reading |
|---|---|---:|---:|---|
| Toy EMA/ATR cross, walk-forward 28d/7d | GBPUSD M15 | **-90.05%** total, max DD -91.13%, PF 0.87, expectancy -2.55 | 3,539 | no edge; the account hit the ruin floor in Nov 2022 |
| Toy EMA/ATR cross | USDJPY M15 | **-74.07%**, max DD -82.14%, PF 0.91, expectancy -1.42 | 5,214 | no edge |
| Liquidity Sweep, fixed inputs | GBPUSD M5 | **-13.35%**, max DD -13.44%, PF 0.82, mean R **-0.175** (t = -11.3) | 6,699 | loses, and significantly |
| Liquidity Sweep, fixed inputs, risk-normalised | USDJPY M5 | mean R **-0.167** (t = -6.4), PF 0.79 | 2,355 | loses at a position size the account can carry |
| Liquidity Sweep, fixed inputs | GBPUSD H1 | **+0.62%**, PF 1.03, mean R +0.009 (t = 0.2) | 674 | a coin flip; fails three of four criteria |
| Liquidity Sweep, 108-combination optimiser, 48 slice-years | 4 pair/timeframe slices × 12 years | tuned profitable in **14 of 48** slice-years, beat fixed inputs in **23 of 48**, mean R **-0.102** vs **-0.069** fixed | - | tuning did not help; on average it made things worse |

What the numbers say together: **none of the 18** fixed-input Liquidity Sweep runs
passes the harness's criteria, and neither does the toy strategy. The fixed-input study loses at M5 and
M15 and is indistinguishable from zero at H1. The reason is visible in the funnel: at
M5 the setup finds a 2R winner 30.1% of the time against the 33.3% it needs before
costs, 68% of setups die when price takes out the sweep extreme, and only 5.9% expire
on the timeout - so the timeout is not the lever it looks like.

The overfitting measurement is the sharpest single result: for the toy strategy the
optimiser found parameter sets earning ~87-89% a year in-sample and the same
parameters lost 22-30% a year out of sample, with a negative share of the in-sample
return surviving. In the tuning study, consecutive-window parameter churn averaged
40% (worst 58%), and exactly 1 of 48 slice-years reached a mean R more than two
standard errors above zero - about what chance produces when 48 independent slices are
tested.

Two things are deliberately not claimed: that the H1 result is a small edge (it is
not - t = 0.2), and that one nominally significant year is evidence (it is not - with
48 slices, roughly two are expected by chance).

## Assumptions and their limits

Each assumption is stated where it bites, and the ones that could change a conclusion
are listed with their direction of bias:

* **Bar-level simulation, not tick-level.** There is no intra-bar path. When stop and
  target fall inside one bar, both engines resolve stop-first, which is the
  conservative choice against the strategy, never for it.
* **Broker clock, DST not modelled.** The exports are not timezone-tagged, so sessions
  are filtered in broker time. Pretending otherwise would be precision dressed up as
  accuracy.
* **No swap/financing, constant spread, no partial fills, no variable spread.**
  Disclosed in `src/fbt/costs.py`; each would make a marginal strategy worse.
* **Costs are plausible retail defaults, not one specific account.** Wider spreads
  worsen every result here.
* **The fixed-input study pins the optimiser.** So its in-sample/out-of-sample gap
  measures edge stability, not overfitting; the tuned study is the overfitting measure.
  Conflating the two is a common reporting error and the reports keep them separate.
* **USDJPY's fixed 1 lot on a 1,000,000 JPY account is degenerate** (margin rejections
  dominate). The risk-normalised rows exist for exactly this reason and are quoted for
  that pair.
* **Each yearly slice restarts the account.** Slice-years are independent measurements,
  not one eleven-year compounding curve.
* **The spread is charged at the entry fill**, which shrinks the realised reward:risk
  below 2.0 (mean winner +1.67R at M5). That biases the harness against the strategy at
  M5 and is negligible at H1.

## Testing and validation

The harness is validated at three levels, all runnable without data:

* **Unit tests** (`pytest`, no market data needed) cover the Pine indicator formulas
  including Wilder seeding, the cost mapping onto the broker, the strategy helpers,
  segment-aware resampling, per-window and aggregate metrics, the report writers, and
  the walk-forward window construction.
* **Translation tests** pin the constructs most likely to bias a result - for example
  that `process_orders_on_close` enters at the signal bar's close and price, and that
  a pivot becomes visible only on its confirmation bar.
* **An end-to-end test** runs the committed synthetic sample through the full pipeline,
  so the "clone and run it" path cannot silently rot. A real-data smoke test runs when
  an IC Markets export is present and skips cleanly when it is not.
* **The study validates itself.** The toy strategy's in-sample Sharpe of ~2.3 against
  an out-of-sample -1.5 to -2.3 is the harness demonstrating it can detect an
  overfitted rule; a harness that reported a positive result for it would be worthless.
* **Every run writes its evidence**: `windows.csv` (each window's chosen parameters and
  in-sample/out-of-sample statistics), `trades.csv` (every out-of-sample trade),
  `params.csv` (how often each value was chosen), `summary.json` and a readable
  `summary.md` with the mechanical verdict. Disagreement with a conclusion can be
  checked at trade level.

## Rerunning the study end to end, without credentials

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"          # add .[notebook] for Jupyter
.venv/bin/pytest                            # unit tests, no data needed
```

**Demo on the committed synthetic sample** (no credentials, no licensed data, ~15 s):

```bash
.venv/bin/python scripts/run_proof.py --pair GBPUSD
```

That read `data/sample/` automatically and wrote a full report to `out/GBPUSD/`. The
script prints a warning when it does this, and the warning matters: the sample is a
seeded random walk with slow drift regimes, so the toy strategy *will* look profitable
on it. That is an artefact of sixty days of synthetic trends and is exactly the trap
the real study is built to expose. **No number from the sample is a market result.**

**The real study**, on your own exports:

```bash
export FBT_DATA_DIR=/path/to/icmarkets/exports    # or pass --data-dir to each script

.venv/bin/python scripts/run_proof.py                          # toy strategy, both pairs
.venv/bin/python scripts/run_liquidity_sweep.py                # fixed inputs, 3 TFs, 2 cost models
.venv/bin/python scripts/run_liquidity_sweep_optimise.py --years 2026   # tuned, per year
```

Exports must be named `*<PAIR>_icmarkets-M1-No Session.csv` (or `.csv.gz`); the newest
matching file is used, so a dated filename works. If no export is found the loader
names the directory it checked and tells you how to generate the sample instead.

**Regenerate or resize the sample:**

```bash
.venv/bin/python scripts/make_sample_data.py --days 40 --plain --out /tmp/sample
```

The eighteen fixed-input runs took about 35 minutes of wall clock on the machine
that produced the reports; the twelve-year per-year tuning study is longer. Both print progress per year and write each year's artefacts
as soon as it finishes, so an interrupted study keeps what it has.

## What this sample cannot prove

Stated plainly, because a negative result is only as useful as its scope:

* **It cannot prove the rule fails everywhere.** It shows that these rules, at these
  inputs, on this broker's bars, in this cost regime, over this period, do not have an
  edge. A different cost structure, a trend filter, or a different filter entirely is
  untested - and the reports list those as hypotheses, clearly marked as not run.
* **It cannot prove a positive result would have been real, either.** Bar-level
  simulation with constant costs and no intrabar path is not a tick replay. The
  disclosed biases happen to point against the strategies here, which strengthens the
  negative conclusion and would weaken a positive one.
* **It cannot rule out a lucky period.** It is the opposite risk that is measured: the
  per-year and per-window tables show the result is not one bad year, but no backtest
  can rule out that a future regime differs from every past one.
* **The translation is not bar-for-bar identical to TradingView.** The differences are
  enumerated with their direction in [`docs/LIQUIDITY-SWEEP.md`](docs/LIQUIDITY-SWEEP.md)
  section 6; bar boundaries and weekend handling differ, so trade-for-trade matching is
  not possible.
* **The synthetic sample proves mechanics only.** It shows the pipeline runs, the
  resampler does not fabricate bars, the walk-forward splits time correctly and the
  reports are produced. It says nothing whatsoever about forex.

## Layout

```
src/fbt/data.py            M1 loader, validated OHLC, segment-aware resampling, sessions
src/fbt/indicators.py      Pine ta.* equivalents (exact formulas, Wilder seeding)
src/fbt/strategy.py        Pine-shaped base class: init / next_bar / entry / exit
src/fbt/costs.py           spread, slippage, commission, lot and fixed-risk sizing
src/fbt/walkforward.py     rolling windows, optimisation, stitched out-of-sample curve
src/fbt/metrics.py         per-window and aggregate statistics, degradation
src/fbt/report.py          equity curve, tables, CSV/JSON/Markdown, mechanical verdict
src/fbt/strategies/        one module per translated Pine script
scripts/run_proof.py       the toy-strategy demonstration run
scripts/run_liquidity_sweep.py            fixed inputs, three timeframes, two cost models
scripts/run_liquidity_sweep_optimise.py   the 108-combination tuning study, per year
scripts/make_sample_data.py               deterministic synthetic sample generator
data/sample/               committed synthetic M1 sample (the real bars are not shipped)
docs/PROOF.md              toy-strategy results, in full
docs/LIQUIDITY-SWEEP.md    fixed-input results, setup funnel, translation fidelity
docs/LIQUIDITY-SWEEP-OPTIMISE.md   per-year tuning results and parameter churn
docs/PINE-TRANSLATION.md   how each Pine construct maps, and what does not
docs/template_strategy.py  starting point for a new translation
tests/                     unit tests, plus the end-to-end sample run
```

Reading order for the analytical argument: [`docs/PROOF.md`](docs/PROOF.md) (does the
harness say no?), [`docs/LIQUIDITY-SWEEP.md`](docs/LIQUIDITY-SWEEP.md) (why this rule
loses), [`docs/LIQUIDITY-SWEEP-OPTIMISE.md`](docs/LIQUIDITY-SWEEP-OPTIMISE.md) (does
tuning help?).
