#!/usr/bin/env python
"""Generate a small synthetic M1 sample so the study can be rerun without credentials.

The real study in ``docs/`` was measured on eleven years of IC Markets M1 exports.
Those bars are a broker feed and are not redistributed with this repository, so a
fresh clone has nothing to read.  This script writes a deterministic synthetic
stand-in in exactly the export layout the loader expects::

    Date,Time,Open,High,Low,Close,Volume

with ``Date`` as ``YYYYMMDD``, ``Time`` as ``HH:MM:SS`` in broker clock, one row per
M1 bar, and no weekend rows.  ``data/sample/`` contains a committed run of this
script so ``scripts/run_proof.py`` works out of the box.

What the sample is good for
---------------------------
Checking that the pipeline runs end to end: loading, segment-aware resampling, the
walk-forward loop, the optimiser, cost handling, metrics, charts and reports.  It
exercises every code path the real data does.

What it is not
--------------
Evidence about any strategy.  The prices are a seeded random walk with a slow drift
regime and an intraday volatility profile.  There is no market microstructure, no
weekend gap risk, no news, and therefore no tradeable edge to find.  Any number this
sample produces is a mechanics check, not a result, and must not be quoted as one.

Usage::

    python scripts/make_sample_data.py                      # 60 days, both pairs
    python scripts/make_sample_data.py --days 40 --plain     # uncompressed
    python scripts/make_sample_data.py --out /tmp/sample
"""

from __future__ import annotations

import argparse
import gzip
import io
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

#: Per-pair synthetic starting prices and M1 volatility, chosen only to keep the
#: generated prices in a plausible range for each instrument's number of digits.
PAIR_START = {"GBPUSD": 1.27000, "USDJPY": 149.000, "EURUSD": 1.08000,
              "AUDUSD": 0.66000, "USDCAD": 1.36000}
PAIR_DIGITS = {"GBPUSD": 5, "USDJPY": 3, "EURUSD": 5, "AUDUSD": 5, "USDCAD": 5}
PAIR_MINUTE_VOL = {"GBPUSD": 0.000035, "USDJPY": 0.000040, "EURUSD": 0.000030,
                   "AUDUSD": 0.000028, "USDCAD": 0.000030}


def _intraday_profile(rng: np.random.Generator, minutes: int) -> np.ndarray:
    """Relative volatility by minute of the broker day.

    Two humps - the London open and the London/New York overlap - so the resampler
    and the strategies see realistic quiet and busy stretches rather than flat noise.
    """
    hour = np.arange(minutes) / 60.0
    london = np.exp(-0.5 * ((hour - 9.0) / 1.6) ** 2)
    overlap = np.exp(-0.5 * ((hour - 15.0) / 2.0) ** 2)
    flat = np.exp(-0.5 * ((hour - 12.0) / 6.0) ** 2)
    profile = 0.35 + 1.6 * london + 1.9 * overlap + 0.5 * flat
    return profile * (1.0 + 0.03 * rng.standard_normal(minutes))


def generate_pair(
    pair: str,
    *,
    start: date,
    days: int,
    seed: int,
) -> list[tuple[datetime, float, float, float, float, int]]:
    """Return ``(timestamp, open, high, low, close, volume)`` rows for one pair."""
    rng = np.random.default_rng(seed)
    price = PAIR_START[pair]
    digits = PAIR_DIGITS[pair]
    minute_vol = PAIR_MINUTE_VOL[pair]

    # A slow drift regime that flips every few days, so trends exist to be traded and
    # to be missed; it is a random walk, not a forecast.
    drift_scale = minute_vol * 0.12
    drift = 0.0
    drift_left = 0

    rows: list[tuple[datetime, float, float, float, float, int]] = []
    day = start
    produced = 0
    while produced < days:
        if day.weekday() >= 5:  # the exports contain no Saturday or Sunday bars
            day += timedelta(days=1)
            continue
        profile = _intraday_profile(rng, 1440)
        for minute in range(1440):
            if drift_left <= 0:
                drift = drift_scale * rng.standard_normal()
                drift_left = int(rng.integers(1_500, 6_000))
            drift_left -= 1

            open_ = price
            # Four sub-minute steps give an honest intrabar high and low.
            steps = minute_vol * profile[minute] * rng.standard_normal(4) + drift / 4.0
            path = open_ + np.cumsum(steps) * open_
            close = float(path[-1])
            high = float(max(path.max(), open_, close))
            low = float(min(path.min(), open_, close))
            volume = int(rng.integers(20, 900))

            open_ = round(open_, digits)
            high = round(max(high, open_, close), digits)
            low = round(min(low, open_, close), digits)
            close = round(close, digits)
            rows.append(
                (datetime(day.year, day.month, day.day, minute // 60, minute % 60),
                 open_, high, low, close, volume)
            )
            price = close
        produced += 1
        day += timedelta(days=1)
    return rows


def write_export(rows, path: Path, *, compress: bool, digits: int) -> None:
    """Write one export.  The gzip header carries no timestamp, so the committed
    sample is byte-for-byte reproducible from this script."""
    fmt = f"{{:.{digits}f}}"
    buffer = io.StringIO()
    buffer.write("Date,Time,Open,High,Low,Close,Volume\n")
    for stamp, open_, high, low, close, volume in rows:
        buffer.write(
            f"{stamp:%Y%m%d},{stamp:%H:%M:%S},"
            f"{fmt.format(open_)},{fmt.format(high)},"
            f"{fmt.format(low)},{fmt.format(close)},{volume}\n"
        )
    payload = buffer.getvalue().encode("ascii")
    if compress:
        path.write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
    else:
        path.write_bytes(payload)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(ROOT / "data" / "sample"),
                        help="output directory (default: data/sample)")
    parser.add_argument("--pairs", default="GBPUSD,USDJPY")
    parser.add_argument("--days", type=int, default=60,
                        help="trading days to generate per pair (default 60)")
    parser.add_argument("--start", default="2015-01-01")
    parser.add_argument("--seed", type=int, default=20150101)
    parser.add_argument("--plain", action="store_true",
                        help="write .csv instead of .csv.gz")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    start = date.fromisoformat(args.start)

    for index, pair in enumerate(p.strip().upper() for p in args.pairs.split(",") if p.strip()):
        rows = generate_pair(pair, start=start, days=args.days, seed=args.seed + index * 7919)
        suffix = ".csv" if args.plain else ".csv.gz"
        path = out / f"sample{pair}_icmarkets-M1-No Session{suffix}"
        write_export(rows, path, compress=not args.plain, digits=PAIR_DIGITS[pair])
        first, last = rows[0][0], rows[-1][0]
        size = path.stat().st_size / 1024
        print(f"{pair}: {len(rows):,} M1 bars {first:%Y-%m-%d} .. {last:%Y-%m-%d} "
              f"-> {path} ({size:,.0f} KiB)")
    print("\nSynthetic data. It exercises the pipeline; it says nothing about a market.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
