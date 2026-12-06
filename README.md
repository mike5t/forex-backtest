# forex-backtest

Backtesting and walk-forward optimisation for the captain's forex strategies.

The strategies arrive as Pine Script from TradingView. This project turns each one into
a faithful `backtesting.py` strategy class, then tests it honestly: rolling
train/validate windows, parameters optimised on the training block and applied
untouched to the next unseen block, with the out-of-sample results stitched into one
continuous equity curve.

## Data

M1 bars exported from IC Markets, 2015-01-01 to 2026-11-24, live outside this repo:

    /home/miket5/github/firstmate/data/forexmind-scoreboard/raw/
      2026.11.24GBPUSD_icmarkets-M1-No Session.csv
      2026.11.24USDJPY_icmarkets-M1-No Session.csv
      ... (AUDUSD, EURUSD, USDCAD also present)

Columns: `Date,Time,Open,High,Low,Close,Volume`, one row per M1 bar, ~4.4 million rows
per pair. They are never committed here; `data/raw` is gitignored and the loader takes
a path (defaulting to the directory above).

The resampler cuts the series into contiguous trading segments first, so a bucket can
never merge Friday's close with Monday's open. Buckets that are only partly covered by
real bars (session edges, data holes) are dropped and counted rather than presented as
full bars. Bars are labelled by open time, like TradingView.

## Quick start

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # add .[notebook] for Jupyter
.venv/bin/pytest                          # unit tests, no data needed
.venv/bin/python scripts/run_proof.py     # both pairs, full history, writes out/
```

Or open `notebooks/walkforward.ipynb` and run the cells; it is the same pipeline with
the numbers and the equity curve rendered inline.

Proof runs write to `out/<PAIR>/`:

    equity_curve.png   stitched out-of-sample curve + per-window returns
    windows.csv        every window's chosen parameters and IS/OOS statistics
    trades.csv         every out-of-sample trade
    params.csv         how often each parameter value was chosen
    summary.json       machine-readable aggregate, degradation and costs
    summary.md         readable report with a mechanical survive/fail verdict

`out/` is gitignored: results are generated, not committed.

## Layout

    src/fbt/data.py          M1 loader, segment-aware resampling, sessions, pair specs
    src/fbt/indicators.py    Pine ta.* equivalents (exact formulas, incl. Wilder seeding)
    src/fbt/strategy.py      Pine-shaped PineStrategy: init / next_bar / entry / exit
    src/fbt/costs.py         spread, slippage, commission, lot and fixed-risk sizing
    src/fbt/walkforward.py   rolling windows, optimisation, stitched OOS curve
    src/fbt/metrics.py       per-window and aggregate stats, degradation
    src/fbt/report.py        equity curve, tables, CSV/JSON/Markdown, verdict
    src/fbt/strategies/      one module per translated Pine script
    scripts/run_proof.py     end-to-end demonstration run
    scripts/run_liquidity_sweep.py  the captain's own strategy, three timeframes, two cost models
    scripts/run_liquidity_sweep_optimise.py  the same strategy with the optimiser on, one calendar year at a time
    notebooks/               the captain's entry point
    docs/PINE-TRANSLATION.md how each Pine construct maps, and what does not
    docs/template_strategy.py starting point for a translation
    tests/                   unit tests for the layers above

## The proof strategy

`EmaAtrCross` (`src/fbt/strategies/ema_atr.py`) is a deliberately simple example: an
EMA cross with an ATR stop, long and short, one position at a time. It is not a
recommendation and it is not tuned until it looks good. The proof run reports whether
it survives out of sample on GBPUSD and USDJPY, including a negative answer if that is
what the data says. It does not survive on either pair: see `docs/PROOF.md` for the
numbers and `out/<PAIR>/summary.md` for the full report of the last run.

## The captain's strategies

`LiquiditySweepMssFvg` (`src/fbt/strategies/liquidity_sweep_mss_fvg.py`) is the
translation of the captain's Liquidity Sweep / MSS / FVG script. The Pine source it was
translated from is recorded in `strategies/pine/liquidity-sweep-mss-fvg.pine`, and
`docs/LIQUIDITY-SWEEP.md` holds the walk-forward results for M5, M15 and H1 on GBPUSD
and USDJPY under a realistic retail cost model and Pine's own, together with the setup
funnel, the in-sample/out-of-sample degradation and everything the translation could
not reproduce exactly. It does not survive out of sample on any of the eighteen runs;
the per-trade analysis in that document is the useful part.
`docs/LIQUIDITY-SWEEP-OPTIMISE.md` is the follow-up that turns the optimiser on over
a 108-combination grid of the script's own four inputs, year by year: tuning does not
rescue it either, and the report says by how much it makes things worse.

## Costs are part of the test

A backtest without costs is fiction, so `Costs` requires the spread and takes
commission and slippage explicitly. The defaults (0.6 pips + 0.2 pips slippage +
7 USD per lot round turn on GBPUSD) are plausible retail numbers, not the captain's
exact account. The proof run uses fixed-risk sizing (0.5% of equity to the stop) by
default, because chained out-of-sample percentage returns only make sense when the
position scales with equity; `--sizing fixed_lots --lots 0.1` tests a constant lot
size instead. Orders the broker cannot margin are skipped, never silently shrunk, and
a run stops at `ruin_fraction` (10% of starting cash) instead of measuring arithmetic
on pennies. Check `src/fbt/costs.py` for the precise mapping onto
`backtesting.py`'s broker and for the approximations that remain (spread charged once
per trade, slippage on every fill, no swap or partial fills).

## Adding a strategy

Copy `docs/template_strategy.py`, translate the Pine script as described in
`docs/PINE-TRANSLATION.md`, add the class to `src/fbt/strategies/__init__.py`, and run
the notebook or `scripts/run_proof.py` against it. Record any approximation that could
not be reproduced faithfully in the strategy module's docstring.
