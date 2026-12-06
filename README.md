# forex-backtest

Backtesting and walk-forward optimisation for the captain's forex strategies.

The strategies arrive as Pine Script from TradingView. This project's job is to turn each one
into a faithful `backtesting.py` strategy class, then test it honestly: rolling
train/validate windows, parameters optimised on the training block and applied untouched to
the next unseen block, with the out-of-sample results stitched into one equity curve.

## Data

M1 bars exported from IC Markets, 2015-01-01 to 2026-11-24, live outside this repo:

    /home/miket5/github/firstmate/data/forexmind-scoreboard/raw/
      2026.11.24GBPUSD_icmarkets-M1-No Session.csv
      2026.11.24USDJPY_icmarkets-M1-No Session.csv
      ... (AUDUSD, EURUSD, USDCAD also present)

Columns: `Date,Time,Open,High,Low,Close,Volume`, one row per M1 bar, ~4.4 million rows per
pair. They are never committed here; `data/raw` is gitignored and the loader takes a path.

## Layout

    src/fbt/          the harness (loader, resampler, walk-forward, metrics, reporting)
    strategies/       one module per strategy, translated from Pine
    notebooks/        the Jupyter notebooks the captain runs
    out/              results: equity curves, stats tables, per-window records (gitignored)

## Status

Skeleton only. The harness, the data loader and the first translated strategy are built by
the first task; see `docs/PLAN.md` once it lands.
