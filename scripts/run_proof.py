#!/usr/bin/env python
"""Run the full walk-forward proof on a pair's M1 history.

This is the end-to-end example: load the IC Markets M1 export, resample it, optimise
the EMA/ATR strategy on rolling four-week blocks, apply the parameters untouched to
the next week, stitch the out-of-sample curve and write every artefact to ``out/``.

Usage::

    python scripts/run_proof.py                    # both pairs, full history
    python scripts/run_proof.py --pair GBPUSD
    python scripts/run_proof.py --start 2024-01-01 --end 2025-01-01 --out /tmp/try

The data is read from ``$FBT_DATA_DIR``, a local ``data/raw/`` checkout, or the
committed synthetic sample, in that order, and is never copied into the repository.

Sizing defaults to 0.5% fixed risk so that the weekly out-of-sample returns compound
meaningfully; pass ``--sizing fixed_lots --lots 0.1`` to test a constant lot size.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fbt.costs import Costs  # noqa: E402
from fbt.data import SAMPLE_DIR, load_pair, pair_spec, resolve_data_dir  # noqa: E402
from fbt.report import verdict, write_report  # noqa: E402
from fbt.strategies import EmaAtrCross  # noqa: E402
from fbt.walkforward import WalkForwardConfig, run_walkforward  # noqa: E402

PROOF_PAIRS = ("GBPUSD", "USDJPY")


def _round_or_none(value, digits: int):
    return None if value is None else round(value, digits)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", default="both", help="GBPUSD, USDJPY or 'both'")
    parser.add_argument("--timeframe", default="M15")
    parser.add_argument("--start", default=None, help="inclusive, e.g. 2022-01-01")
    parser.add_argument("--end", default=None, help="inclusive, default: all history")
    parser.add_argument("--train", default="28D")
    parser.add_argument("--validate", default="7D")
    parser.add_argument("--warmup", default="3D")
    parser.add_argument("--data-dir", default=None,
                        help="$FBT_DATA_DIR, else data/raw/, else the synthetic sample")
    parser.add_argument("--out", default=str(ROOT / "out"))
    parser.add_argument("--spread-pips", type=float, default=None)
    parser.add_argument("--slippage-pips", type=float, default=0.2)
    parser.add_argument("--commission-per-lot", type=float, default=7.0)
    parser.add_argument("--sizing", choices=["fixed_risk", "fixed_lots"],
                        default="fixed_risk",
                        help="fixed_risk (default) keeps chained percentage returns "
                             "comparable; fixed_lots trades a constant lot size")
    parser.add_argument("--lots", type=float, default=0.10)
    parser.add_argument("--risk-pct", type=float, default=0.005,
                        help="fraction of equity risked per trade for fixed_risk")
    parser.add_argument("--leverage", type=float, default=30.0)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pairs = PROOF_PAIRS if args.pair == "both" else (args.pair.upper(),)
    out_root = Path(args.out)
    exit_code = 0
    data_dir = resolve_data_dir(args.data_dir)
    print(f"data directory: {data_dir}", flush=True)
    if data_dir == SAMPLE_DIR:
        print(
            "WARNING: reading the committed SYNTHETIC sample. This exercises the "
            "pipeline; its numbers are not a market result.",
            flush=True,
        )

    for pair in pairs:
        spec = pair_spec(pair)
        costs = Costs(
            spread_pips=args.spread_pips if args.spread_pips is not None
            else spec.typical_spread_pips,
            slippage_pips=args.slippage_pips,
            commission_per_lot=args.commission_per_lot,
            commission_currency="USD",
            leverage=args.leverage,
            sizing=args.sizing,
            lots=args.lots,
            risk_pct=args.risk_pct,
        )
        config = WalkForwardConfig(
            pair=pair,
            timeframe=args.timeframe,
            train=args.train,
            validate=args.validate,
            warmup=args.warmup,
            costs=costs,
            progress=not args.quiet,
        )

        print(f"\n=== {pair} {args.timeframe} ===", flush=True)
        started = time.perf_counter()
        frame, resample_report = load_pair(
            pair, args.timeframe, directory=data_dir,
            start=args.start, end=args.end, with_report=True,
        )
        print(
            f"bars {len(frame):,}  {frame.index[0]:%Y-%m-%d} .. {frame.index[-1]:%Y-%m-%d}  "
            f"dropped partial {resample_report.dropped_partial:,}  "
            f"segments {resample_report.segments}",
            flush=True,
        )

        result = run_walkforward(frame, EmaAtrCross, config)
        out_dir = out_root / pair
        paths = write_report(result, out_dir, title=f"EMA/ATR cross - {pair} {args.timeframe}")
        call = verdict(result)
        agg = result.aggregate
        deg = result.degradation

        if result.ruin:
            print(
                f"RUIN after {pd.Timestamp(result.ruin['val_end']):%Y-%m-%d}: "
                f"equity {result.ruin['equity']:,.2f}",
                flush=True,
            )
        print(
            f"windows {len(result.windows)}  "
            f"OOS return {agg['return_pct']:+.2f}%  "
            f"max DD {agg['max_drawdown_pct']:.2f}%  "
            f"PF {agg['profit_factor']:.2f}  "
            f"trades {int(agg['trades'])}  "
            f"win {agg['win_rate_pct']:.1f}%",
            flush=True,
        )
        print(
            "degradation: "
            f"IS ann. mean {deg['is_annualized_return_pct_mean']:+.1f}% -> "
            f"OOS {deg['oos_annualized_return_pct_mean']:+.1f}%  "
            f"efficiency {_round_or_none(deg['return_efficiency'], 2)}  "
            f"OOS profitable windows {deg['oos_positive_window_share_pct']:.0f}%",
            flush=True,
        )
        print(f"VERDICT: {call['statement']}", flush=True)
        print(f"outputs: {out_dir}  ({time.perf_counter() - started:.0f}s)", flush=True)
        if not call["survives"]:
            exit_code = 0  # a negative result is a successful proof
        print("artefacts: " + ", ".join(p.name for p in paths.values()), flush=True)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
