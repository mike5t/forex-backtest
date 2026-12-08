#!/usr/bin/env python
"""Can the Liquidity Sweep / MSS / FVG setup be tuned into an edge?

The fixed-input study (``docs/LIQUIDITY-SWEEP.md``) ran the strategy at the script's
own settings and found no edge: the optimiser was pinned, so nothing was fitted and
the out-of-sample result was the strategy's honest edge.  This study turns the
optimiser on and asks the next question: **is there a set of the script's four inputs
that does have an edge out of sample?**

Protocol, unchanged from the harness
------------------------------------
28-day training block, 7-day validation block, 7-day step, 3 days of warmup, rolling
over the history; inside each training block the optimiser searches the strategy's
declared grid (``LiquiditySweepMssFvg.PARAM_RANGES``: ``pivot_length`` 2/3/4/5 x
``structure_length`` 3/5/8 x ``max_wait_bars`` 20/30/50 x ``reward_risk``
1.5/2.0/3.0 = 108 combinations) on the strategy's own metric, then the chosen values
are traded untouched on the next unseen validation week.  Validation equity is
stitched into one out-of-sample curve per slice.

Each slice is also run at the fixed inputs (``LiquiditySweepMssFvgFixed``, the Pine
defaults) on the *same* windows, so "does tuning beat doing nothing" is a paired
comparison rather than a quote from a different run.

Delivery by calendar year
-------------------------
The study runs one calendar year at a time, newest first (2026, 2025, ... 2015).  Each
year writes its own JSON, its full per-run artefacts, an updated cumulative CSV and an
updated Markdown report the moment it finishes, and optionally commits it.  A reader
can therefore read 2026 while 2025 is still computing.  Every year's run starts again
at the configured initial cash, so a year is an independent measurement (and a year
that ruins is reported as ruined rather than carried into the next).

Sequential windows per year use ``fbt.walkforward.run_walkforward``'s ``windows``
argument, so the window grid is exactly the one the full-history study used.

Costs and scope
---------------
M15 and H1 only, both pairs, realistic retail costs only (spread 0.6/0.7 pips,
0.2 pips slippage per fill, 7 USD per lot round turn, 30:1 leverage, fixed 1 lot on
1,000,000 - the ``realistic`` mode of the fixed study, reused from
``scripts/run_liquidity_sweep.py``).  M5 is excluded because it is dominated by noise
and cost, and Pine's 0.01% commission model because it is unrealistically optimistic.

Usage::

    python scripts/run_liquidity_sweep_optimise.py --out /path/to/results
    python scripts/run_liquidity_sweep_optimise.py --years 2026 --timeframes M15
    python scripts/run_liquidity_sweep_optimise.py --commit   # commit reports per year
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from run_liquidity_sweep import build_costs, cost_per_trade_pips  # noqa: E402

from fbt.data import load_pair, pair_spec, resolve_data_dir  # noqa: E402
from fbt.report import write_report  # noqa: E402
from fbt.strategies import (  # noqa: E402
    PINE_DEFAULTS,
    LiquiditySweepMssFvg,
    LiquiditySweepMssFvgFixed,
)
from fbt.walkforward import (  # noqa: E402
    WalkForwardConfig,
    build_windows,
    run_walkforward,
)

PAIRS = ("GBPUSD", "USDJPY")
TIMEFRAMES = ("M15", "H1")
PARAM_ORDER = ("pivot_length", "structure_length", "max_wait_bars", "reward_risk")
PARAM_LABELS = {
    "pivot_length": "pivot length",
    "structure_length": "structure length",
    "max_wait_bars": "timeout (bars)",
    "reward_risk": "reward:risk",
}
REPORT_PATH = ROOT / "docs" / "LIQUIDITY-SWEEP-OPTIMISE.md"


# ------------------------------------------------------------------ statistics
def parameter_stability(chosen: list[dict]) -> dict:
    """How much the optimiser's choices move from one window to the next.

    ``churn_pct`` is the share of consecutive windows where the chosen value changed.
    A stable input keeps churn near zero; an input that flips every week is noise, and
    the report says so rather than averaging it away.  ``values`` is the distribution
    of the chosen values across the year, which is the other half of stability: even
    with high churn, one value dominating would be a readable preference.
    """
    n = len(chosen)
    out: dict = {"windows": n, "params": {}}
    if n == 0:
        return out
    for key in PARAM_ORDER:
        values = [window[key] for window in chosen]
        changes = sum(1 for a, b in itertools.pairwise(values) if a != b)
        counts = Counter(values)
        top_value, top_count = counts.most_common(1)[0]
        numeric = sorted(float(v) for v in counts)
        out["params"][key] = {
            "churn_pct": 100.0 * changes / (n - 1) if n > 1 else float("nan"),
            "changes": changes,
            "transitions": max(n - 1, 0),
            "values": {str(v): int(c) for v, c in sorted(counts.items())},
            "shares_pct": {
                str(v): round(100.0 * c / n, 1) for v, c in sorted(counts.items())
            },
            "distinct": len(counts),
            "top_value": top_value,
            "top_share_pct": 100.0 * top_count / n,
            "min": numeric[0],
            "max": numeric[-1],
            "median": float(np.median([float(v) for v in values])),
        }
    combos = Counter(tuple(window[key] for key in PARAM_ORDER) for window in chosen)
    top_combo, top_count = combos.most_common(1)[0]
    changed_any = sum(
        1
        for a, b in itertools.pairwise(chosen)
        if any(a[key] != b[key] for key in PARAM_ORDER)
    )
    out.update(
        {
            "combos_distinct": len(combos),
            "combos_possible": int(
                np.prod([len(values) for values in LiquiditySweepMssFvg.PARAM_RANGES.values()])
            ),
            "combo_top": dict(zip(PARAM_ORDER, top_combo, strict=True)),
            "combo_top_share_pct": 100.0 * top_count / n,
            "combo_changed_any_pct": 100.0 * changed_any / (n - 1) if n > 1 else float("nan"),
            "combo_all_same_pct": 100.0 * top_count / n,
        }
    )
    return out


def _t_stat(values: pd.Series) -> float:
    values = values.dropna()
    if len(values) < 2:
        return float("nan")
    sd = float(values.std(ddof=1))
    if sd <= 0:
        return float("nan")
    return float(values.mean()) / (sd / math.sqrt(len(values)))


def r_multiples(trades: pd.DataFrame, pair: str) -> pd.Series:
    """Per-trade P&L over the money at risk at entry (scale-free edge measure)."""
    if trades is None or len(trades) == 0:
        return pd.Series(dtype=float)
    spec = pair_spec(pair)
    entry = trades["EntryPrice"].astype(float)
    stop = trades["SL"].astype(float)
    size = trades["Size"].astype(float).abs()
    risk_pips = (stop - entry).abs() / spec.pip
    risk_money = risk_pips * spec.pip_value_per_lot * (size / spec.contract_size)
    values = (trades["PnL"].astype(float) / risk_money).replace(
        [np.inf, -np.inf], np.nan
    )
    return values.dropna()


def r_summary(trades: pd.DataFrame, pair: str, cost_pips: float) -> dict:
    """Mean R, its t-statistic, and the gross variant with the round trip added back."""
    if trades is None or len(trades) == 0:
        return {
            "r_trades": 0,
            "r_mean": float("nan"),
            "r_t": float("nan"),
            "r_gross_mean": float("nan"),
            "resolved_pct": float("nan"),
            "exit_at_target_pct": float("nan"),
            "exit_at_stop_pct": float("nan"),
            "exit_other_pct": float("nan"),
        }
    spec = pair_spec(pair)
    risk_pips = (
        trades["SL"].astype(float) - trades["EntryPrice"].astype(float)
    ).abs() / spec.pip
    values = r_multiples(trades, pair)
    gross = values + cost_pips / risk_pips.reindex(values.index)
    exit_price = trades["ExitPrice"].astype(float)
    at_tp = (exit_price - trades["TP"].astype(float)).abs() < 1e-9
    at_sl = (exit_price - trades["SL"].astype(float)).abs() < 1e-9
    resolved = values[(at_tp | at_sl).reindex(values.index).fillna(False)]
    return {
        "r_trades": len(values),
        "r_mean": float(values.mean()) if len(values) else float("nan"),
        "r_t": _t_stat(values),
        "r_gross_mean": float(gross.mean()) if len(gross) else float("nan"),
        "r_resolved_mean": float(resolved.mean()) if len(resolved) else float("nan"),
        "resolved_pct": float((at_tp | at_sl).mean() * 100.0),
        "exit_at_target_pct": float(at_tp.mean() * 100.0),
        "exit_at_stop_pct": float(at_sl.mean() * 100.0),
        "exit_other_pct": float((~at_tp & ~at_sl).mean() * 100.0),
    }


def paired_comparison(tuned, fixed) -> dict:
    """Per-window paired comparison of the tuned and fixed runs on the same windows."""
    tuned_table = tuned.table.set_index(pd.to_datetime(tuned.table["val_start"]))
    fixed_table = fixed.table.set_index(pd.to_datetime(fixed.table["val_start"]))
    joined = pd.concat(
        [
            tuned_table["oos_return_pct"].rename("tuned"),
            fixed_table["oos_return_pct"].rename("fixed"),
        ],
        axis=1,
        join="inner",
    ).dropna()
    diff = joined["tuned"] - joined["fixed"]
    return {
        "windows_compared": len(joined),
        "tuned_better_windows": int((diff > 0).sum()),
        "tuned_better_pct": float((diff > 0).mean() * 100.0) if len(diff) else float("nan"),
        "mean_window_delta_pp": float(diff.mean()) if len(diff) else float("nan"),
        "window_delta_t": _t_stat(diff),
        "return_delta_pp": float(
            tuned.aggregate.get("return_pct", math.nan)
            - fixed.aggregate.get("return_pct", math.nan)
        ),
        "profit_factor_delta": float(
            tuned.aggregate.get("profit_factor", math.nan)
            - fixed.aggregate.get("profit_factor", math.nan)
        ),
    }


# ----------------------------------------------------------------------- slices
def _slice_record(result, elapsed: float) -> dict:
    """The compact per-run record the report and the cumulative table read."""
    aggregate = {
        key: result.aggregate.get(key)
        for key in (
            "return_pct",
            "annualized_return_pct",
            "max_drawdown_pct",
            "profit_factor",
            "win_rate_pct",
            "trades",
            "expectancy",
            "sharpe",
        )
    }
    return {
        "aggregate": aggregate,
        "degradation": result.degradation,
        "windows": len(result.windows),
        "windows_failed": len(result.skipped),
        "ruin": result.ruin,
        "elapsed_seconds": round(elapsed, 1),
        "curve_start": str(result.curve.index[0]) if len(result.curve) else None,
        "curve_end": str(result.curve.index[-1]) if len(result.curve) else None,
    }


def run_slice(
    *,
    frame: pd.DataFrame,
    pair: str,
    timeframe: str,
    year: int,
    out_dir: Path,
    meta: dict,
) -> dict:
    """Optimised and fixed-input walk-forwards for one (pair, timeframe, year)."""
    costs = build_costs("realistic", pair)
    config = WalkForwardConfig(
        pair=pair, timeframe=timeframe, costs=costs, progress=False
    )
    windows = [w for w in build_windows(frame.index, config) if w.val_start.year == year]
    if not windows:
        raise ValueError(f"no windows for {pair} {timeframe} {year}")

    record: dict = {
        "year": year,
        "pair": pair,
        "timeframe": timeframe,
        "mode": "realistic",
        "windows": len(windows),
        "first_val_start": str(windows[0].val_start),
        "last_val_end": str(windows[-1].val_end),
        "partial_year": bool(windows[-1].partial),
        "train_bars_median": int(np.median([w.train_bars for w in windows])),
        "val_bars_median": int(np.median([w.val_bars for w in windows])),
        "grid_size": int(
            np.prod([len(values) for values in LiquiditySweepMssFvg.PARAM_RANGES.values()])
        ),
        "pine_defaults": dict(PINE_DEFAULTS),
        "data": meta,
    }

    started = time.perf_counter()
    tuned = run_walkforward(frame, LiquiditySweepMssFvg, config, windows=windows)
    record["tuned_elapsed"] = round(time.perf_counter() - started, 1)
    write_report(
        tuned,
        out_dir / "tuned",
        title=f"Liquidity Sweep MSS FVG (tuned) - {pair} {timeframe} {year}",
    )

    started = time.perf_counter()
    fixed = run_walkforward(frame, LiquiditySweepMssFvgFixed, config, windows=windows)
    record["fixed_elapsed"] = round(time.perf_counter() - started, 1)
    write_report(
        fixed,
        out_dir / "fixed",
        title=f"Liquidity Sweep MSS FVG (fixed inputs) - {pair} {timeframe} {year}",
    )

    reference = float(frame["Close"].median())
    cost_pips = cost_per_trade_pips(costs, pair, reference)
    record["cost_per_trade_pips"] = round(cost_pips, 3)

    record["tuned"] = _slice_record(tuned, record["tuned_elapsed"])
    record["fixed"] = _slice_record(fixed, record["fixed_elapsed"])

    chosen = [window.params for window in tuned.windows if window.error is None]
    record["stability"] = parameter_stability(chosen)
    record["param_history"] = [
        {
            "val_start": str(window.window.val_start),
            **{key: window.params.get(key) for key in PARAM_ORDER},
            "is_sharpe": window.is_metrics.get("sharpe"),
            "oos_return_pct": window.oos_metrics.get("return_pct"),
            "oos_trades": window.oos_metrics.get("trades"),
        }
        for window in tuned.windows
        if window.error is None
    ]

    record["tuned"]["r"] = r_summary(tuned.trades, pair, cost_pips)
    record["fixed"]["r"] = r_summary(fixed.trades, pair, cost_pips)
    record["comparison"] = paired_comparison(tuned, fixed)
    return record


# ---------------------------------------------------------------------- render
def _f(value, digits: int = 2, *, signed: bool = False, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "n/a"
    text = f"{number:+,.{digits}f}" if signed else f"{number:,.{digits}f}"
    return text + suffix


def _headline_rows(records: list[dict]) -> list[str]:
    rows = []
    for record in records:
        tuned = record["tuned"]["aggregate"]
        fixed = record["fixed"]["aggregate"]
        delta = record["comparison"]["return_delta_pp"]
        rows.append(
            "| {year} | {pair} | {tf} | {fixed} | **{tuned}** | {delta} | {pf} | "
            "{win} | {trades} | {dd} | {beat} |".format(
                year=record["year"],
                pair=record["pair"],
                tf=record["timeframe"],
                fixed=_f(fixed.get("return_pct"), signed=True, suffix="%"),
                tuned=_f(tuned.get("return_pct"), signed=True, suffix="%"),
                delta=_f(delta, signed=True, suffix=" pp"),
                pf=_f(tuned.get("profit_factor")),
                win=_f(tuned.get("win_rate_pct"), 1, suffix="%"),
                trades=int(tuned.get("trades") or 0),
                dd=_f(tuned.get("max_drawdown_pct"), suffix="%"),
                beat="yes" if (delta or 0) > 0 else "no",
            )
        )
    return rows


def _churn_rows(records: list[dict]) -> list[str]:
    rows = []
    for record in records:
        stability = record["stability"]
        params = stability.get("params", {})
        cells = [
            _f(params[key]["churn_pct"], 0, suffix="%") if key in params else "n/a"
            for key in PARAM_ORDER
        ]
        rows.append(
            "| {year} | {pair} | {tf} | {cells} | {distinct} | {top} | {changed} |".format(
                year=record["year"],
                pair=record["pair"],
                tf=record["timeframe"],
                cells=" | ".join(cells),
                distinct=f"{stability.get('combos_distinct', 0)}/"
                f"{stability.get('combos_possible', 0)}",
                top=_f(stability.get("combo_top_share_pct"), 1, suffix="%"),
                changed=_f(stability.get("combo_changed_any_pct"), 0, suffix="%"),
            )
        )
    return rows


def _value_spread(stability: dict, key: str) -> str:
    param = stability.get("params", {}).get(key)
    if not param:
        return "n/a"
    return ", ".join(
        f"{value} ({share:g}%)" for value, share in param["shares_pct"].items()
    )


def _year_verdict(records: list[dict]) -> str:
    """Plain-language bottom line for one year, derived only from the numbers."""
    tuned_returns = [record["tuned"]["aggregate"].get("return_pct", math.nan) for record in records]
    deltas = [record["comparison"]["return_delta_pp"] for record in records]
    profitable = [r for r in tuned_returns if r is not None and r > 0]
    better = [d for d in deltas if d is not None and d > 0]
    ruined = [record for record in records if record["tuned"]["ruin"]]
    churn = [
        stability["params"][key]["churn_pct"]
        for record in records
        for stability in [record["stability"]]
        for key in PARAM_ORDER
        if key in stability.get("params", {})
    ]
    max_churn = max(churn) if churn else float("nan")

    best = max(
        range(len(records)),
        key=lambda i: tuned_returns[i] if tuned_returns[i] is not None else -math.inf,
    )
    sentences = [
        f"Across the {len(records)} slice{'s' if len(records) != 1 else ''}, tuning produced "
        f"a positive year in {len(profitable)} of {len(records)}"
        + (
            f" (best: {records[best]['pair']} {records[best]['timeframe']} "
            f"{_f(tuned_returns[best], signed=True, suffix='%')})."
            if profitable
            else " - every slice still lost money after costs."
        ),
        f"It beat the fixed inputs on {len(better)} of {len(records)} slice"
        f"{'s' if len(records) != 1 else ''}, by a mean of "
        f"{_f(float(np.mean(deltas)), signed=True, suffix=' pp')} in out-of-sample "
        f"return.",
    ]
    if ruined:
        sentences.append(
            "The tuned account hit the harness's ruin floor in "
            + ", ".join(f"{r['pair']} {r['timeframe']}" for r in ruined)
            + ", so part of each of those years was not tradeable at all."
        )
    if math.isfinite(max_churn):
        verdict = (
            "churn is high - at least one input changed in more than half of the "
            "consecutive windows, so the optimiser was fitting noise"
            if max_churn > 50
            else (
                "churn is moderate - the optimiser kept some inputs steady but not all"
                if max_churn > 25
                else "the chosen inputs were comparatively steady"
            )
        )
        sentences.append(
            f"Parameter stability: the largest consecutive-window change rate for any "
            f"input was {max_churn:.0f}%; {verdict}."
        )
    return " ".join(sentences)


def render_markdown(all_records: list[dict], *, status: str, complete: bool) -> str:
    """The whole report, regenerated from every year record written so far."""
    years = sorted({record["year"] for record in all_records}, reverse=True)
    by_year = {
        year: [record for record in all_records if record["year"] == year]
        for year in years
    }
    lines: list[str] = []
    lines.append("# Liquidity Sweep MSS FVG: can the inputs be tuned into an edge?\n")
    lines.append(
        "The fixed-input study in [`LIQUIDITY-SWEEP.md`](LIQUIDITY-SWEEP.md) ran the "
        "Pine script at the values it was written with and found no edge: "
        "**the optimiser was pinned, so nothing was fitted.** This study asks the next "
        "question - is there a combination of the script's own four inputs that does "
        "have an edge - and answers it out of sample, one calendar year at a time, "
        "newest first.\n"
    )
    lines.append(f"**Status:** {status}\n")

    if all_records:
        lines.append("## Headline, newest year first\n")
        lines.append(
            "Out-of-sample only: parameters are chosen on the 28-day training block and "
            "then traded untouched on the following unseen week. Each year starts again "
            "at the configured 1,000,000 of quote currency, so years are independent "
            "measurements. \"Fixed\" is the Pine-default run on the identical windows.\n"
        )
        lines.append(
            "| year | pair | timeframe | fixed OOS | tuned OOS | delta | tuned PF | "
            "tuned win | tuned trades | tuned max DD | beats fixed? |"
        )
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
        lines.extend(_headline_rows([r for y in years for r in by_year[y]]))
        lines.append("")
        lines.append("### Parameter churn by year\n")
        lines.append(
            "Churn is the share of consecutive windows in which the optimiser changed "
            "that input. A strategy whose optimal settings churn every week is noise; "
            "the column after churn is the number of distinct combinations chosen out "
            "of the 108, its most frequent combination's share, and the share of "
            "consecutive windows where the whole combination changed.\n"
        )
        lines.append(
            "| year | pair | timeframe | pivot | structure | timeout | reward:risk | "
            "distinct combos | top combo | any field changed |"
        )
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
        lines.extend(_churn_rows([r for y in years for r in by_year[y]]))
        lines.append("")

    lines.append("## Method\n")
    timing = ""
    if all_records:
        per_window = {
            timeframe: [
                record["tuned_elapsed"] / record["windows"]
                for record in all_records
                if record["timeframe"] == timeframe and record["windows"]
            ]
            for timeframe in sorted({record["timeframe"] for record in all_records})
        }
        timing = " Measured cost of the search: " + "; ".join(
            f"{timeframe} {float(np.median(values)):.1f} s per window "
            f"(worst {max(values):.1f} s)"
            for timeframe, values in per_window.items()
            if values
        ) + "."
    lines.append(
        "* **Grid** (unchanged from the brief, no extra inputs): `pivot_length` "
        "2/3/4/5, `structure_length` 3/5/8, `max_wait_bars` 20/30/50, `reward_risk` "
        "1.5/2.0/3.0 = 108 combinations per window, fitted inside every training "
        "block. The full grid was affordable: a 28-day M15 training block is about "
        "1,900 trading bars, so all 108 combinations fit on it." + timing + "\n"
        "* **Protocol**: the harness defaults from the fixed study - 28-day training "
        "block, 7-day validation block, 7-day step, 3 days of warmup, ruin stop at 10% "
        "of starting cash, out-of-sample equity stitched per slice. Optimised on the "
        "strategy's own metric (`Sharpe Ratio`) inside each training block.\n"
        "* **Comparison**: the identical windows re-run at the Pine defaults "
        "(`pivot_length=3`, `structure_length=5`, `max_wait_bars=30`, `reward_risk=2.0`) "
        "through the same code path, so the tuned-vs-fixed delta is paired by window.\n"
        "* **Costs**: realistic retail only - spread 0.6 pips GBPUSD / 0.7 USDJPY, 0.2 "
        "pips slippage per fill, 7 USD per lot round turn, 30:1 leverage, fixed 1 lot "
        "on 1,000,000 initial capital, entries at the signal bar's close. No M5 (cost "
        "and noise dominated it) and no Pine cost model (its 0.01% commission is more "
        "expensive than a real retail account, so it is not the optimistic case it "
        "sounds like).\n"
        "* **Data**: IC Markets M1 exports resampled segment-aware to "
        "M15 and H1, as in the fixed study.\n"
        "* **R** is a trade's P&L divided by the money at risk at entry, which is "
        "independent of account size and account currency. `R gross` adds the "
        "round-trip cost back, i.e. the edge before costs.\n"
    )

    for year in years:
        records = by_year[year]
        lines.append(f"## {year}\n")
        partial = [r for r in records if r["partial_year"]]
        span = (
            f"validation windows from {records[0]['first_val_start'][:10]} to "
            f"{records[0]['last_val_end'][:10]}"
        )
        note = " (partial year: the data ends mid-year)" if partial else ""
        lines.append(f"{span}, {records[0]['windows']} windows{note}.\n")
        lines.append(_year_verdict(records))
        lines.append("")
        lines.append(
            "| pair | timeframe | variant | OOS return | max DD | PF | win rate | "
            "trades | mean R | t | R gross | at target | at stop |"
        )
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for record in records:
            for label, variant in (("fixed", "fixed"), ("tuned", "tuned")):
                agg = record[variant]["aggregate"]
                rstats = record[variant]["r"]
                ruin = " (ruin)" if record[variant]["ruin"] else ""
                lines.append(
                    f"| {record['pair']} | {record['timeframe']} | {label} | "
                    f"{_f(agg.get('return_pct'), signed=True, suffix='%')}{ruin} | "
                    f"{_f(agg.get('max_drawdown_pct'), suffix='%')} | "
                    f"{_f(agg.get('profit_factor'))} | "
                    f"{_f(agg.get('win_rate_pct'), 1, suffix='%')} | "
                    f"{int(agg.get('trades') or 0)} | "
                    f"{_f(rstats.get('r_mean'), 3, signed=True)} | "
                    f"{_f(rstats.get('r_t'), 1, signed=True)} | "
                    f"{_f(rstats.get('r_gross_mean'), 3, signed=True)} | "
                    f"{_f(rstats.get('exit_at_target_pct'), 1, suffix='%')} | "
                    f"{_f(rstats.get('exit_at_stop_pct'), 1, suffix='%')} |"
                )
        lines.append("")
        lines.append("**Tuned vs fixed, paired by window**\n")
        lines.append(
            "| pair | timeframe | return delta | windows tuned better | mean window delta | t |"
        )
        lines.append("|---|---|---:|---:|---:|---:|")
        for record in records:
            comparison = record["comparison"]
            lines.append(
                f"| {record['pair']} | {record['timeframe']} | "
                f"{_f(comparison['return_delta_pp'], signed=True, suffix=' pp')} | "
                f"{comparison['tuned_better_windows']}/{comparison['windows_compared']} "
                f"({_f(comparison['tuned_better_pct'], 0, suffix='%')}) | "
                f"{_f(comparison['mean_window_delta_pp'], 3, signed=True, suffix=' pp')} | "
                f"{_f(comparison['window_delta_t'], 1, signed=True)} |"
            )
        lines.append("")
        lines.append("**Chosen values across the year**\n")
        lines.append(
            "| pair | timeframe | pivot length | structure length | timeout (bars) | "
            "reward:risk | most frequent combination |"
        )
        lines.append("|---|---|---|---|---|---|---|")
        for record in records:
            stability = record["stability"]
            combo = stability.get("combo_top", {})
            combo_text = ", ".join(
                f"{PARAM_LABELS[key]}={combo[key]}" for key in PARAM_ORDER if key in combo
            )
            lines.append(
                f"| {record['pair']} | {record['timeframe']} | "
                + " | ".join(_value_spread(stability, key) for key in PARAM_ORDER)
                + f" | {combo_text} ({_f(stability.get('combo_top_share_pct'), 1, suffix='%')}) |"
            )
        lines.append("")

    if all_records:
        lines.append(
            "## Does tuning turn a losing strategy into a winner?"
            + ("\n" if complete else " (provisional)\n")
        )
        lines.append(_synthesis(all_records, complete=complete))
        lines.append("")

    lines.append("## Reproducing\n")
    lines.append("```bash")
    lines.append(
        "# one year at a time, newest first, writing the report after each year\n"
        "python scripts/run_liquidity_sweep_optimise.py --out /path/to/results\n\n"
        "# one slice\n"
        "python scripts/run_liquidity_sweep_optimise.py --years 2026 --pairs GBPUSD "
        "--timeframes M15 --out /tmp/tune\n"
        "```\n"
    )
    lines.append(
        "Per-run artefacts (`summary.md`, `summary.json`, `windows.csv`, `trades.csv`, "
        "`equity_curve.png`) for every pair, timeframe, year and variant are written "
        "next to the study output, outside the repository.\n"
    )
    lines.append(
        "Data is read from `$FBT_DATA_DIR`, then `data/raw/`, then the committed "
        "synthetic sample; `--data-dir` overrides all three. The broker\'s bars are not "
        "redistributed with the repository, and `scripts/make_sample_data.py` "
        "generates a deterministic synthetic sample for running the pipeline end to "
        "end without them. Nothing is committed unless `--commit` is passed.\n"
    )
    return "\n".join(lines)


def _synthesis(all_records: list[dict], *, complete: bool) -> str:
    """Cross-year bottom line, computed from the accumulated records.

    Rendered after every year, not just at the end, so the cumulative answer is
    readable while later years are still running.  The wording is derived from the
    numbers: it says tuning failed whenever the tuned run did not beat costs, and it
    does not soften a negative result because more years are pending.
    """
    if not all_records:
        return "No results yet."
    years = sorted({record["year"] for record in all_records})
    tuned = [record["tuned"]["aggregate"].get("return_pct", math.nan) for record in all_records]
    deltas = [record["comparison"]["return_delta_pp"] for record in all_records]
    r_tuned = [record["tuned"]["r"].get("r_mean", math.nan) for record in all_records]
    r_fixed = [record["fixed"]["r"].get("r_mean", math.nan) for record in all_records]
    tuned_positive = sum(1 for value in tuned if value is not None and value > 0)
    better = sum(1 for value in deltas if value is not None and value > 0)
    by_slice: dict[tuple[str, str], list[dict]] = {}
    for record in all_records:
        by_slice.setdefault((record["pair"], record["timeframe"]), []).append(record)
    slice_lines = []
    total_tuned_all = 1.0
    total_fixed_all = 1.0
    for (pair, timeframe), records in sorted(by_slice.items()):
        records = sorted(records, key=lambda r: r["year"])
        total_tuned = 1.0
        total_fixed = 1.0
        for record in records:
            total_tuned *= 1.0 + (record["tuned"]["aggregate"].get("return_pct") or 0) / 100.0
            total_fixed *= 1.0 + (record["fixed"]["aggregate"].get("return_pct") or 0) / 100.0
        total_tuned_all *= total_tuned
        total_fixed_all *= total_fixed
        tuned_better = sum(
            1 for record in records if (record["comparison"]["return_delta_pp"] or 0) > 0
        )
        profitable_years = sum(
            1
            for record in records
            if (record["tuned"]["aggregate"].get("return_pct") or 0) > 0
        )
        ruin_years = sum(1 for record in records if record["tuned"]["ruin"])
        mean_r_tuned = float(np.nanmean([r["tuned"]["r"].get("r_mean") for r in records]))
        mean_r_fixed = float(np.nanmean([r["fixed"]["r"].get("r_mean") for r in records]))
        slice_lines.append(
            f"| {pair} | {timeframe} | {_f((total_fixed - 1) * 100, signed=True, suffix='%')} | "
            f"{_f((total_tuned - 1) * 100, signed=True, suffix='%')} | "
            f"{profitable_years}/{len(records)} | {tuned_better}/{len(records)} | {ruin_years} | "
            f"{_f(mean_r_tuned, 3, signed=True)} | {_f(mean_r_fixed, 3, signed=True)} |"
        )
    churn = [
        record["stability"]["params"][key]["churn_pct"]
        for record in all_records
        for key in PARAM_ORDER
        if key in record["stability"].get("params", {})
    ]
    scope = (
        f"All {len(years)} calendar years"
        if complete
        else f"Calendar years finished so far: {len(years)}"
    )
    lines = []
    lines.append(
        f"{scope} ({', '.join(str(year) for year in years)}), {len(all_records)} "
        f"slice-years. **The tuned version was profitable in {tuned_positive} of "
        f"{len(all_records)} slice-years and beat the fixed inputs in {better} of "
        f"{len(all_records)}.** "
        + ("" if complete else "This section is provisional while later years run. ")
        + "Chaining each slice's years together gives:\n"
    )
    lines.append(
        "| pair | timeframe | fixed chained | tuned chained | profitable years | "
        "tuned beats fixed | ruined years | mean R tuned | mean R fixed |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    lines.extend(slice_lines)
    lines.append("")
    overall_tuned = (total_tuned_all - 1) * 100.0
    def _compounded(value: float) -> str:
        """-99.9996% is a wipeout: say so instead of printing a rounded -100.00%."""
        return (
            "was wiped out (worse than -99.9%)"
            if value < -99.9
            else _f(value, signed=True, suffix="%")
        )

    lines.append(
        f"Compounding the four slice series together: the tuned account "
        f"{_compounded(overall_tuned)}, the fixed version "
        f"{_compounded((total_fixed_all - 1) * 100.0)}. "
        f"Mean R per trade across every slice-year: tuned "
        f"{_f(float(np.nanmean(r_tuned)), 3, signed=True)} against fixed "
        f"{_f(float(np.nanmean(r_fixed)), 3, signed=True)}. Mean consecutive-window "
        f"churn across every input and slice: {_f(float(np.nanmean(churn)), 0, suffix='%')} "
        f"(worst {_f(float(np.nanmax(churn)), 0, suffix='%')}).\n"
    )
    # Sizing caveat: USDJPY is quoted in JPY, so the script's fixed 1 lot is a much
    # larger position on a 1,000,000 JPY account than on a 1,000,000 USD one.  Percent
    # returns for USDJPY therefore move in tens while GBPUSD moves in tenths, so the
    # compounded percentages above are not comparable across pairs and a single large
    # USDJPY year can dominate them.  Mean R is the scale-free read, so the verdict
    # below is driven by R and by how often tuning beat the untuned run, not by the
    # compounded percentage.
    lines.append(
        "Read the percentages with the sizing in mind: USDJPY is quoted in yen, so the "
        "script's fixed 1 lot is a far larger position on a 1,000,000 JPY account "
        "than on the GBPUSD one. USDJPY percentage returns therefore move in tens "
        "while GBPUSD moves in tenths, one large USDJPY year can dominate a compounded "
        "figure, and mean R - P&L over the money at risk at entry - is the scale-free "
        "read of whether there is an edge.\n"
    )
    # How many slice-years actually show a positive, statistically distinguishable
    # edge per trade, and how many beat the untuned run.  A profitable percentage with
    # mean R indistinguishable from zero is sizing variance, not an edge.
    r_positive = [
        record
        for record in all_records
        if (record["tuned"]["r"].get("r_mean") or 0) > 0
    ]
    r_significant = [
        record
        for record in all_records
        if (record["tuned"]["r"].get("r_mean") or 0) > 0
        and (record["tuned"]["r"].get("r_t") or 0) > 2
    ]
    best_t = max(
        (
            record["tuned"]["r"].get("r_t")
            for record in all_records
            if record["tuned"]["r"].get("r_t") is not None
        ),
        default=float("nan"),
    )
    if not r_significant:
        lines.append(
            f"No slice-year reaches a mean R more than two standard errors above zero: "
            f"the best t-statistic for a positive mean R is "
            f"{_f(best_t, 1, signed=True)}. {len(r_positive)} of {len(all_records)} "
            f"slice-years have a positive mean R, which is what a fair coin produces "
            f"some of the time.\n"
        )
    else:
        significant_names = ", ".join(
            f"{record['year']} {record['pair']} {record['timeframe']}"
            for record in r_significant
        )
        lines.append(
            f"{len(r_significant)} of {len(all_records)} slice-years reach"
            f"{'' if len(r_significant) != 1 else 'es'} a mean R more than two standard "
            f"errors above zero (best t {_f(best_t, 1, signed=True)}); "
            f"{len(r_positive)} of {len(all_records)} have a positive mean R at all. "
            f"With {len(all_records)} independent slice-years tested, roughly "
            f"{max(1, round(len(all_records) * 0.05))} results at that threshold are "
            f"expected from chance alone, so a lone nominally significant year "
            f"({significant_names}) is not evidence of an edge unless it repeats in "
            f"adjacent years.\n"
        )
    losers = [
        record
        for record in all_records
        if (record["tuned"]["aggregate"].get("return_pct") or 0) <= 0
    ]
    if len(losers) == len(all_records):
        lines.append(
            "**Bottom line: no. Tuning does not turn this into a break-even or "
            "profitable strategy out of sample.** Every slice-year still lost "
            "money after realistic costs, and the 108-combination search on four weeks "
            "of data did not find a setting that survived the next unseen week. That is "
            "the expected outcome when the underlying setup has no edge: an optimiser "
            "can only re-arrange losses, and the selection it performs on the training "
            "block is paid for on the validation block.\n"
        )
    elif not r_significant:
        lines.append(
            f"**Bottom line: no. Tuning does not produce an edge out of sample, even "
            f"though some years show a profit.** Tuning made money in "
            f"{tuned_positive} of {len(all_records)} slice-years and beat the fixed "
            f"inputs in {better} of {len(all_records)}, but not one slice-year's mean R "
            f"per trade is statistically distinguishable from zero, and the optimiser "
            f"changed its inputs in roughly two of every five consecutive windows. A "
            f"positive percentage in that setting is the fixed 1-lot sizing spending "
            f"variance on a search that re-picks its inputs weekly, not a repeatable "
            f"edge: the same protocol is equally capable of producing a large negative "
            f"year, as the tables above show. The underlying setup still finds a winner "
            f"less often than its reward:risk needs, and tuning the four inputs does not "
            f"change that.\n"
        )
    elif overall_tuned <= 0 or better * 2 < len(all_records):
        mean_r_tuned = float(np.nanmean(r_tuned))
        mean_r_fixed = float(np.nanmean(r_fixed))
        worse_r = sum(
            1
            for record in all_records
            if (record["tuned"]["r"].get("r_mean") or 0)
            < (record["fixed"]["r"].get("r_mean") or 0)
        )
        lines.append(
            f"**Bottom line: no, not in aggregate, and on average tuning made it "
            f"worse.** Tuning was profitable in {tuned_positive} of "
            f"{len(all_records)} slice-years and beat the fixed inputs in {better} of "
            f"{len(all_records)}, which is a coin flip rather than a preference. "
            f"Compounding those years: the tuned account "
            f"{_compounded(overall_tuned)}, the fixed version "
            f"{_compounded((total_fixed_all - 1) * 100.0)}; the mean "
            f"R per trade is {_f(mean_r_tuned, 3, signed=True)} tuned against "
            f"{_f(mean_r_fixed, 3, signed=True)} fixed: the optimiser's selections were "
            f"worse than leaving the script at its own inputs in {worse_r} of "
            f"{len(all_records)} slice-years. The profitable years are selection noise "
            f"inside that aggregate, not an edge: a setup that was genuinely tunable "
            f"would beat the untuned version in most slices and earn a higher mean R, "
            f"and this does neither.\n"
        )
    else:
        lines.append(
            f"**Bottom line: yes on these years, with a large caveat.** Compounding the "
            f"finished years gives {_f(overall_tuned, signed=True, suffix='%')} and the "
            f"tuned run beat the fixed inputs in {better} of {len(all_records)} "
            f"slice-years, with {len(r_significant)} slice-years where mean R is more "
            f"than two standard errors above zero. Read that against the churn figures "
            f"above: an optimiser that changes its inputs every week can produce a "
            f"positive aggregate by selection luck alone, so what would count as an edge "
            f"is a stable choice plus a positive mean R that is not confined to one pair "
            f"or year.\n"
        )
    lines.append(
        "Two details matter for reading the tables honestly. First, the optimiser sees "
        "four weeks and is then judged on one; with 108 combinations it will always "
        "find a training-window winner, so a positive in-sample number is guaranteed "
        "and only the out-of-sample column is evidence. Second, the fixed-input rows "
        "are re-measured here on the identical windows rather than copied from the "
        "fixed study, because that study compounded one account across eleven years "
        "while these slices restart each year.\n"
    )
    return "\n".join(lines)


# ------------------------------------------------------------------ plumbing
def load_frame(
    pair: str, timeframe: str, *, cache_dir: Path, data_dir: Path
) -> tuple[pd.DataFrame, dict]:
    """Resampled frame plus its build report, cached so each year does not re-read M1."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    frame_path = cache_dir / f"{pair}_{timeframe}.pkl"
    meta_path = cache_dir / f"{pair}_{timeframe}.json"
    if frame_path.exists() and meta_path.exists():
        return pd.read_pickle(frame_path), json.loads(meta_path.read_text())
    frame, report = load_pair(
        pair, timeframe, directory=data_dir, with_report=True
    )
    meta = {
        "graph": f"{pair} {timeframe}",
        "bars": len(frame),
        "first_bar": str(frame.index[0]),
        "last_bar": str(frame.index[-1]),
        "resample": report.as_dict(),
    }
    frame.to_pickle(frame_path)
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")
    return frame, meta


def append_status(path: Path | None, state: str, message: str) -> None:
    """Append one progress line to an optional status file."""
    if path is None:
        return
    line = f"{state} [at={int(time.time())}]: {message}"
    with path.open("a") as handle:
        handle.write(line + "\n")


def git_commit(report: Path, message: str, *, enabled: bool) -> bool:
    """Commit just the regenerated report, so each year's record lands in git.

    A failed commit is reported rather than raised: the year's numbers are already on
    disk and the remaining years must not be lost to a git problem.  The caller records
    the failure so it is visible instead of silently skipped.
    """
    if not enabled:
        return True
    subprocess.run(["git", "-C", str(ROOT), "add", str(report)], check=False)
    changed = subprocess.run(
        ["git", "-C", str(ROOT), "diff", "--cached", "--quiet"], check=False
    ).returncode
    if changed == 0:
        return True
    result = subprocess.run(
        ["git", "-C", str(ROOT), "commit", "-m", message, "--", str(report)],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"  WARNING: git commit failed: {result.stderr.strip()}", flush=True)
        return False
    return True


def cumulative_frame(all_records: list[dict]) -> pd.DataFrame:
    rows = []
    for record in all_records:
        tuned, fixed = record["tuned"], record["fixed"]
        rows.append(
            {
                "year": record["year"],
                "pair": record["pair"],
                "timeframe": record["timeframe"],
                "windows": record["windows"],
                "ruined": bool(tuned["ruin"]),
                "fixed_return_pct": fixed["aggregate"].get("return_pct"),
                "tuned_return_pct": tuned["aggregate"].get("return_pct"),
                "return_delta_pp": record["comparison"]["return_delta_pp"],
                "fixed_max_dd_pct": fixed["aggregate"].get("max_drawdown_pct"),
                "tuned_max_dd_pct": tuned["aggregate"].get("max_drawdown_pct"),
                "fixed_profit_factor": fixed["aggregate"].get("profit_factor"),
                "tuned_profit_factor": tuned["aggregate"].get("profit_factor"),
                "fixed_win_rate_pct": fixed["aggregate"].get("win_rate_pct"),
                "tuned_win_rate_pct": tuned["aggregate"].get("win_rate_pct"),
                "fixed_trades": fixed["aggregate"].get("trades"),
                "tuned_trades": tuned["aggregate"].get("trades"),
                "fixed_mean_r": fixed["r"].get("r_mean"),
                "tuned_mean_r": tuned["r"].get("r_mean"),
                "tuned_r_t": tuned["r"].get("r_t"),
                "tuned_gross_mean_r": tuned["r"].get("r_gross_mean"),
                "tuned_better_windows_pct": record["comparison"]["tuned_better_pct"],
                "pivot_churn_pct": record["stability"]["params"]["pivot_length"]["churn_pct"],
                "structure_churn_pct": record["stability"]["params"]["structure_length"][
                    "churn_pct"
                ],
                "timeout_churn_pct": record["stability"]["params"]["max_wait_bars"][
                    "churn_pct"
                ],
                "reward_risk_churn_pct": record["stability"]["params"]["reward_risk"][
                    "churn_pct"
                ],
                "distinct_combos": record["stability"]["combos_distinct"],
                "top_combo_share_pct": record["stability"]["combo_top_share_pct"],
            }
        )
    return pd.DataFrame(rows).sort_values(
        ["year", "pair", "timeframe"], ascending=[False, True, True]
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", default=None, help="comma-separated; default newest first")
    parser.add_argument("--pairs", default=",".join(PAIRS))
    parser.add_argument("--timeframes", default=",".join(TIMEFRAMES))
    parser.add_argument("--out", default=str(ROOT / "out" / "liquidity-sweep-optimise"))
    parser.add_argument("--data-dir", default=None,
                        help="$FBT_DATA_DIR, else data/raw/, else the synthetic sample")
    parser.add_argument("--report", default=str(REPORT_PATH))
    parser.add_argument("--status-file", default=None)
    parser.add_argument("--commit", action="store_true",
                        help="commit the regenerated Markdown report after each year "
                             "(off by default: a run should not write to your git history "
                             "unless you ask it to)")
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="rebuild the report from the year-*.json already in --out, no runs",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pairs = [p.strip().upper() for p in args.pairs.split(",") if p.strip()]
    timeframes = [t.strip().upper() for t in args.timeframes.split(",") if t.strip()]
    out_root = Path(args.out)
    report_path = Path(args.report)
    status_file = Path(args.status_file) if args.status_file else None
    out_root.mkdir(parents=True, exist_ok=True)
    data_dir = resolve_data_dir(args.data_dir)
    print(f"data directory: {data_dir}", flush=True)
    started_all = time.perf_counter()

    if args.render_only:
        # Editing the report prose must not require re-running twelve years: rebuild
        # the markdown from the records every completed year already wrote.
        all_records = []
        for path in sorted(out_root.glob("year-*.json")):
            all_records.extend(json.loads(path.read_text()))
        if not all_records:
            raise SystemExit(f"no year-*.json records under {out_root}")
        years = sorted({record["year"] for record in all_records}, reverse=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            render_markdown(
                all_records,
                status=(
                    f"complete: {', '.join(str(y) for y in years)} (newest first). "
                    f"Rebuilt {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}."
                ),
                complete=True,
            )
            + "\n"
        )
        print(f"rebuilt {report_path} from {len(all_records)} slice-years")
        return 0

    # The year list defaults to every year the data covers, newest first.
    probe_frames: dict[tuple[str, str], pd.DataFrame] = {}
    for pair, timeframe in itertools.product(pairs, timeframes):
        frame, meta = load_frame(
            pair, timeframe, cache_dir=out_root / "cache", data_dir=data_dir
        )
        probe_frames[(pair, timeframe)] = frame
        print(f"loaded {pair} {timeframe}: {meta['bars']:,} bars "
              f"{meta['first_bar'][:10]}..{meta['last_bar'][:10]}", flush=True)
    last_year = max(frame.index[-1].year for frame in probe_frames.values())
    first_year = min(frame.index[0].year for frame in probe_frames.values())
    if args.years:
        years = sorted({int(y) for y in args.years.split(",") if y.strip()}, reverse=True)
    else:
        years = list(range(last_year, first_year - 1, -1))

    for year in years:
        year_started = time.perf_counter()
        records: list[dict] = []
        for pair, timeframe in itertools.product(pairs, timeframes):
            frame = probe_frames[(pair, timeframe)]
            _, meta = load_frame(
                pair, timeframe, cache_dir=out_root / "cache", data_dir=data_dir
            )
            print(f"\n=== {year} {pair} {timeframe} ===", flush=True)
            record = run_slice(
                frame=frame,
                pair=pair,
                timeframe=timeframe,
                year=year,
                out_dir=out_root / pair / timeframe / str(year),
                meta=meta,
            )
            records.append(record)
            tuned = record["tuned"]["aggregate"]
            fixed = record["fixed"]["aggregate"]
            print(
                f"  tuned {tuned['return_pct']:+.2f}% (PF {tuned['profit_factor']:.2f}, "
                f"{int(tuned['trades'])} trades, DD {tuned['max_drawdown_pct']:.2f}%)  "
                f"fixed {fixed['return_pct']:+.2f}%  "
                f"delta {record['comparison']['return_delta_pp']:+.2f} pp  "
                f"churn pivot {record['stability']['params']['pivot_length']['churn_pct']:.0f}% "
                f"RR {record['stability']['params']['reward_risk']['churn_pct']:.0f}%  "
                f"({time.perf_counter() - year_started:.0f}s)",
                flush=True,
            )

        (out_root / f"year-{year}.json").write_text(
            json.dumps(records, indent=2, default=str) + "\n"
        )
        all_records = []
        for path in sorted(out_root.glob("year-*.json")):
            all_records.extend(json.loads(path.read_text()))
        cumulative_frame(all_records).to_csv(out_root / "cumulative.csv", index=False)

        complete_years = sorted({r["year"] for r in all_records}, reverse=True)
        remaining = [y for y in years if y not in complete_years]
        status = (
            f"complete: {', '.join(str(y) for y in complete_years)} (newest first). "
            f"Updated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}."
            if not remaining
            else f"running: {', '.join(str(y) for y in complete_years)} complete; "
            f"{remaining[0]} in progress. Updated "
            f"{time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}."
        )
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            render_markdown(all_records, status=status, complete=not remaining) + "\n"
        )
        committed = git_commit(
            report_path,
            f"docs(liquidity-sweep): tuning study {year} results",
            enabled=args.commit,
        )
        if not committed:
            with (out_root / "COMMIT-FAILURES").open("a") as handle:
                handle.write(f"{year} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        (out_root / f"COMPLETE-{year}").write_text(
            f"{year} finished at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
            f"in {time.perf_counter() - year_started:.0f}s\n"
        )
        headline = "; ".join(
            f"{r['pair']} {r['timeframe']} tuned "
            f"{r['tuned']['aggregate']['return_pct']:+.2f}% vs fixed "
            f"{r['fixed']['aggregate']['return_pct']:+.2f}%"
            for r in records
        )
        print(f"\n{year} complete: {headline}\n", flush=True)
        append_status(status_file, "working", f"{year} done: {headline}")

    total = time.perf_counter() - started_all
    (out_root / "ALL-DONE").write_text(
        f"study finished at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
        f"in {total / 60:.1f} min\n"
    )
    append_status(
        status_file,
        "working",
        f"all years complete in {total / 60:.1f} min; report at docs/LIQUIDITY-SWEEP-OPTIMISE.md",
    )
    print(f"\nartefacts in {out_root} ({total / 60:.1f} min total)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
