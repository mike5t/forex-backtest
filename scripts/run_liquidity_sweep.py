#!/usr/bin/env python
"""Honest walk-forward test of a Liquidity Sweep / MSS / FVG strategy.

The Pine source is ``strategies/pine/liquidity-sweep-mss-fvg.pine`` and the
translation is ``fbt.strategies.LiquiditySweepMssFvg``.  Nothing is tuned: the
optimiser's grid contains only the values the script was written with, so every
window uses the same inputs and the in-sample/out-of-sample gap measures how stable
the edge is period to period, not how much the optimiser overfitted.

Each (pair, timeframe, cost model) run uses the harness protocol with its defaults:
28-day training block, 7-day validation block, 7-day step, 3 days of warmup bars,
out-of-sample equity stitched into one curve.

Two cost models, so the cost of the costs is visible:

``realistic``
    The harness's retail forex numbers: the pair's typical spread, 0.2 pips slippage
    per fill, 7 USD per lot round-turn commission, 30:1 leverage.
``pine``
    Pine's own declaration as closely as the harness can: no spread (TradingView does
    not model one), ``slippage = 1`` tick (0.1 pip on both pairs), ``commission =
    0.01%`` of the filled order's value per side, and no leverage cap (Pine's
    ``margin_long = 0``), which stands in as 500:1.
``risknorm``
    A supplementary, scale-free account: realistic costs but 0.5% of current equity
    risked to the stop, the harness's default sizing.  Pine's fixed 1 lot is a very
    different position size on 1,000,000 USD (GBPUSD) than on 1,000,000 JPY (USDJPY),
    so this mode is the one that compares the setup across pairs instead of comparing
    account currencies.  It is a diagnostic, not Pine's script.

Both run 1 lot on 1,000,000 initial capital, which is Pine's ``default_qty_value = 1``
on a standard 100,000-unit contract and its ``initial_capital``, and both use
``process_orders_on_close`` fills (``trade_on_close=True``) like the Pine script.

Usage::

    python scripts/run_liquidity_sweep.py                 # M5, M15, H1; both pairs
    python scripts/run_liquidity_sweep.py --timeframes M5 --pairs GBPUSD
    python scripts/run_liquidity_sweep.py --start 2024-01-01 --end 2024-07-01
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fbt.costs import Costs  # noqa: E402
from fbt.data import SAMPLE_DIR, load_pair, pair_spec, resolve_data_dir  # noqa: E402
from fbt.report import write_report  # noqa: E402
from fbt.strategies import LiquiditySweepMssFvg  # noqa: E402
from fbt.walkforward import WalkForwardConfig, diagnostics_total, run_walkforward  # noqa: E402

PAIRS = ("GBPUSD", "USDJPY")
TIMEFRAMES = ("M5", "M15", "H1")
MODES = ("realistic", "pine", "risknorm")

#: Pine's strategy() header, mapped as far as the harness can express it.
NAN = float("nan")
INITIAL_CASH = 1_000_000.0
LOTS = 1.0
TICK_PIPS = 0.1  # Pine's slippage = 1 tick; both pairs quote a 0.1-pip tick here


def build_costs(mode: str, pair: str) -> Costs:
    """The two cost models, identical in sizing and inputs, different in costs."""
    spec = pair_spec(pair)
    common = {
        "initial_cash": INITIAL_CASH,
        "sizing": "fixed_lots",
        "lots": LOTS,
        "trade_on_close": True,  # Pine: process_orders_on_close = true
    }
    if mode == "realistic":
        return Costs(
            spread_pips=spec.typical_spread_pips,
            slippage_pips=0.2,
            commission_per_lot=7.0,
            commission_currency="USD",
            leverage=30.0,
            **common,
        )
    if mode == "pine":
        return Costs(
            spread_pips=0.0,
            slippage_pips=TICK_PIPS,
            commission_per_lot=0.0,
            commission_pct=0.01 / 100.0,  # strategy.commission.percent = 0.01
            leverage=500.0,  # Pine's margin_long = 0: effectively uncapped
            **common,
        )
    if mode == "risknorm":
        return Costs(
            spread_pips=spec.typical_spread_pips,
            slippage_pips=0.2,
            commission_per_lot=7.0,
            commission_currency="USD",
            leverage=30.0,
            initial_cash=INITIAL_CASH,
            sizing="fixed_risk",
            risk_pct=0.005,
            trade_on_close=True,
        )
    raise ValueError(f"unknown cost model {mode!r}; choose from {MODES}")


def cost_per_trade_pips(costs: Costs, pair: str, reference_price: float) -> float:
    """Round-turn cost of one 1-lot trade, converted to pips.

    Spread is charged once (the broker model adds it to the entry fill), slippage on
    both fills, commission on both fills.  Converting money back to pips makes the
    number comparable with the pips a trade wins or loses.
    """
    spec = pair_spec(pair)
    size = LOTS * spec.contract_size
    spread_money = costs.spread_fraction(spec, reference_price) * reference_price * size
    commission = costs.commission_fn(spec, reference_price)
    commission_money = commission(size, reference_price) + commission(-size, reference_price)
    return (spread_money + commission_money) / spec.pip_value_per_lot


def trade_cost_summary(trades: pd.DataFrame, pair: str, cost_pips: float) -> dict[str, float]:
    """Trade-level facts that matter most at M5: win size against cost."""
    spec = pair_spec(pair)
    if trades is None or len(trades) == 0:
        return {
            "trades": 0,
            "median_win_pips": NAN,
            "mean_win_pips": NAN,
            "median_loss_pips": NAN,
            "cost_per_trade_pips": cost_pips,
            "cost_over_median_win": NAN,
            "share_of_wins_below_cost": NAN,
            "gross_pips_won": 0.0,
            "gross_pips_lost": 0.0,
        }
    pnl = trades["PnL"].astype(float)
    direction = np.sign(trades["Size"].astype(float))
    move_pips = (
        direction * (trades["ExitPrice"].astype(float) - trades["EntryPrice"].astype(float))
        / spec.pip
    )
    wins = move_pips[pnl > 0]
    losses = move_pips[pnl < 0]
    median_win = float(wins.median()) if len(wins) else NAN
    return {
        "trades": len(trades),
        "median_win_pips": median_win,
        "mean_win_pips": float(wins.mean()) if len(wins) else NAN,
        "median_loss_pips": float(losses.median()) if len(losses) else NAN,
        "cost_per_trade_pips": cost_pips,
        "cost_over_median_win": cost_pips / median_win if median_win and median_win > 0 else NAN,
        "share_of_wins_below_cost": float((wins < cost_pips).mean() * 100.0) if len(wins) else NAN,
        "gross_pips_won": float(wins.sum()) if len(wins) else 0.0,
        "gross_pips_lost": float(losses.sum()) if len(losses) else 0.0,
    }


def run_one(
    *,
    pair: str,
    timeframe: str,
    mode: str,
    args: argparse.Namespace,
    out_root: Path,
) -> dict:
    started = time.perf_counter()
    costs = build_costs(mode, pair)
    config = WalkForwardConfig(
        pair=pair,
        timeframe=timeframe,
        train=args.train,
        validate=args.validate,
        warmup=args.warmup,
        costs=costs,
        progress=False,
    )
    frame, resample_report = load_pair(
        pair, timeframe, directory=args.data_dir,
        start=args.start, end=args.end, with_report=True,
    )
    result = run_walkforward(frame, LiquiditySweepMssFvg, config)
    out_dir = out_root / pair / timeframe / mode
    write_report(
        result, out_dir,
        title=f"Liquidity Sweep MSS FVG - {pair} {timeframe} ({mode} costs)",
    )

    reference = float(frame["Close"].median())
    cost_pips = cost_per_trade_pips(costs, pair, reference)
    trades = trade_cost_summary(result.trades, pair, cost_pips)

    record = {
        "pair": pair,
        "timeframe": timeframe,
        "mode": mode,
        "bars": len(frame),
        "first_bar": str(frame.index[0]),
        "last_bar": str(frame.index[-1]),
        "resample": resample_report.as_dict(),
        "windows": len(result.windows),
        "windows_failed": len(result.skipped),
        "ruin": result.ruin,
        "aggregate": result.aggregate,
        "degradation": result.degradation,
        "diagnostics": diagnostics_total(result.windows),
        "costs": result.costs,
        "trade_costs": trades,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
    (out_dir / "study_record.json").write_text(json.dumps(record, indent=2, default=str) + "\n")
    return record


def summarise(records: list[dict], out_root: Path, stem: str = "study") -> None:
    """One row per run, plus the cost-vs-win comparison the brief asks for."""
    rows = []
    for record in records:
        agg = record["aggregate"]
        deg = record["degradation"]
        costs = record["trade_costs"]
        diag = record["diagnostics"]
        rows.append(
            {
                "pair": record["pair"],
                "timeframe": record["timeframe"],
                "mode": record["mode"],
                "bars": record["bars"],
                "windows": record["windows"],
                "windows_failed": record["windows_failed"],
                "ruined": bool(record["ruin"]),
                "oos_return_pct": agg.get("return_pct"),
                "oos_annualized_pct": agg.get("annualized_return_pct"),
                "oos_max_dd_pct": agg.get("max_drawdown_pct"),
                "oos_profit_factor": agg.get("profit_factor"),
                "oos_win_rate_pct": agg.get("win_rate_pct"),
                "oos_trades": agg.get("trades"),
                "is_ann_mean_pct": deg.get("is_annualized_return_pct_mean"),
                "oos_ann_mean_pct": deg.get("oos_annualized_return_pct_mean"),
                "is_ann_median_pct": deg.get("is_annualized_return_pct_median"),
                "oos_ann_median_pct": deg.get("oos_annualized_return_pct_median"),
                "return_efficiency": deg.get("return_efficiency"),
                "oos_positive_windows_pct": deg.get("oos_positive_window_share_pct"),
                "is_sharpe_mean": deg.get("is_sharpe_mean"),
                "oos_sharpe_mean": deg.get("oos_sharpe_mean"),
                "cost_per_trade_pips": costs["cost_per_trade_pips"],
                "median_win_pips": costs["median_win_pips"],
                "cost_over_median_win": costs["cost_over_median_win"],
                "share_of_wins_below_cost_pct": costs["share_of_wins_below_cost"],
                "sweeps": diag.get("sweeps_long", 0) + diag.get("sweeps_short", 0),
                "structure_shifts": diag.get("structure_shifts_long", 0)
                + diag.get("structure_shifts_short", 0),
                "fvgs": diag.get("fvg_long", 0) + diag.get("fvg_short", 0),
                "signals": diag.get("signals_long", 0) + diag.get("signals_short", 0),
                "entries": diag.get("entries_long", 0) + diag.get("entries_short", 0),
                "expired": diag.get("setup_expired_long", 0)
                + diag.get("setup_expired_short", 0),
                "invalidated": diag.get("setup_invalidated_long", 0)
                + diag.get("setup_invalidated_short", 0),
                "cancelled_by_opposing": diag.get("setup_cancelled_by_opposing_long", 0)
                + diag.get("setup_cancelled_by_opposing_short", 0),
                "signals_while_in_position": diag.get("signals_while_in_position", 0),
                "elapsed_seconds": record["elapsed_seconds"],
            }
        )
    table = pd.DataFrame(rows)
    table.to_csv(out_root / f"{stem}_index.csv", index=False)
    numeric = table.select_dtypes(include=[np.number]).round(4)
    print(numeric.to_markdown(index=False))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", default=",".join(PAIRS))
    parser.add_argument("--timeframes", default=",".join(TIMEFRAMES))
    parser.add_argument("--modes", default=",".join(MODES))
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--train", default="28D")
    parser.add_argument("--validate", default="7D")
    parser.add_argument("--warmup", default="3D")
    parser.add_argument("--data-dir", default=None,
                        help="$FBT_DATA_DIR, else data/raw/, else the synthetic sample")
    parser.add_argument("--out", default=str(ROOT / "out" / "liquidity-sweep"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pairs = [p.strip().upper() for p in args.pairs.split(",") if p.strip()]
    timeframes = [t.strip().upper() for t in args.timeframes.split(",") if t.strip()]
    modes = [m.strip().lower() for m in args.modes.split(",") if m.strip()]
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    args.data_dir = str(resolve_data_dir(args.data_dir))
    print(f"data directory: {args.data_dir}", flush=True)
    if Path(args.data_dir) == SAMPLE_DIR:
        print(
            "WARNING: reading the committed SYNTHETIC sample. This exercises the "
            "pipeline; its numbers are not a market result.",
            flush=True,
        )

    # One set of aggregate files per invocation, so two pairs can run side by side
    # without overwriting each other's index.
    stem = f"study_{'-'.join(pairs)}"
    records: list[dict] = []
    for timeframe in timeframes:
        for pair in pairs:
            for mode in modes:
                print(f"\n=== {pair} {timeframe} {mode} ===", flush=True)
                record = run_one(
                    pair=pair, timeframe=timeframe, mode=mode, args=args, out_root=out_root
                )
                records.append(record)
                agg, deg, costs = record["aggregate"], record["degradation"], record["trade_costs"]
                print(
                    f"bars {record['bars']:,}  windows {record['windows']} "
                    f"(failed {record['windows_failed']})  "
                    f"OOS {agg['return_pct']:+.2f}%  DD {agg['max_drawdown_pct']:.2f}%  "
                    f"PF {agg['profit_factor']:.2f}  win {agg['win_rate_pct']:.1f}%  "
                    f"trades {int(agg['trades'])}  "
                    f"efficiency {deg.get('return_efficiency')}  "
                    f"cost {costs['cost_per_trade_pips']:.2f}p vs median win "
                    f"{costs['median_win_pips']:.2f}p  "
                    f"({record['elapsed_seconds']:.0f}s)",
                    flush=True,
                )
                # Persist after every run so a long study survives an interruption.
                (out_root / f"{stem}_records.json").write_text(
                    json.dumps(records, indent=2, default=str) + "\n"
                )

    summarise(records, out_root, stem)
    print(f"\nartefacts in {out_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
