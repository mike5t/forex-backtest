"""Reporting: equity curve, per-window table, CSV and a plain-language summary.

Everything lands in one directory (``out/`` by default):

    equity_curve.png   stitched out-of-sample curve + per-window returns
    windows.csv        every window's chosen parameters and in/out-of-sample stats
    trades.csv         every out-of-sample trade
    params.csv         how often each parameter value was chosen
    summary.json       machine-readable aggregate, degradation and costs
    summary.md         the same numbers as a readable report, with a verdict

The verdict is deliberately mechanical: it checks out-of-sample profit, profit
factor, the share of profitable windows and how much of the in-sample return
survived.  It exists so a good-looking in-sample curve cannot be mistaken for a
working strategy.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # headless: notebooks and CLI both work without a display
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .walkforward import WalkForwardResult, diagnostics_total


def verdict(result: WalkForwardResult) -> dict[str, Any]:
    """Mechanical survive/fail call with the criteria that produced it.

    The strategy survives only if all four hold out of sample:
    positive total return, profit factor above 1.1, more than half the windows
    profitable, and at least 40% of the in-sample annualised return surviving.
    """
    agg = result.aggregate
    deg = result.degradation
    efficiency = deg.get("return_efficiency")
    checks = {
        "oos_return_positive": float(agg.get("return_pct", math.nan)) > 0,
        "oos_profit_factor_above_1.1": float(agg.get("profit_factor", math.nan)) > 1.1,
        "most_windows_profitable": float(
            deg.get("oos_positive_window_share_pct", math.nan)
        ) > 50,
        "return_efficiency_above_0.4": efficiency is not None and efficiency > 0.4,
    }
    survives = all(checks.values())
    if survives:
        statement = (
            "Survives out of sample under the stated criteria: the stitched "
            "out-of-sample curve is profitable and a meaningful part of the "
            "in-sample edge persisted."
        )
    else:
        failed = [name for name, ok in checks.items() if not ok]
        statement = (
            "Does NOT survive out of sample. Failed: " + ", ".join(failed) + "."
        )
    return {"survives": survives, "statement": statement, "checks": checks}


def write_report(
    result: WalkForwardResult,
    out_dir: str | Path = "out",
    *,
    title: str | None = None,
) -> dict[str, Path]:
    """Write every artefact and return their paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    title = title or f"{result.strategy_name} - {result.config.pair} {result.config.timeframe}"

    paths: dict[str, Path] = {}
    paths["windows_csv"] = out / "windows.csv"
    result.table.to_csv(paths["windows_csv"], index=False)

    paths["trades_csv"] = out / "trades.csv"
    if result.trades is not None and len(result.trades):
        result.trades.to_csv(paths["trades_csv"], index=False)
    else:
        pd.DataFrame().to_csv(paths["trades_csv"], index=False)

    paths["equity_csv"] = out / "equity_curve.csv"
    result.curve.to_frame("equity").to_csv(paths["equity_csv"])

    paths["params_csv"] = out / "params.csv"
    parameter_choices(result).to_csv(paths["params_csv"], index=False)

    paths["summary_json"] = out / "summary.json"
    summary = result.summary()
    summary["verdict"] = verdict(result)
    summary["title"] = title
    paths["summary_json"].write_text(json.dumps(summary, indent=2, default=str) + "\n")

    paths["plot"] = out / "equity_curve.png"
    plot_equity_curve(result, paths["plot"], title=title)

    paths["summary_md"] = out / "summary.md"
    paths["summary_md"].write_text(render_markdown(result, title=title))
    return paths


def parameter_choices(result: WalkForwardResult) -> pd.DataFrame:
    """Count how often each parameter value was selected across windows."""
    rows: list[dict[str, Any]] = []
    table = result.table
    if table.empty:
        return pd.DataFrame(columns=["parameter", "value", "count", "share_pct"])
    for key in result.windows[0].params if result.windows else []:
        values = table["params"].str.extract(rf"{key}=([^,]+)")[0]
        counts = values.value_counts()
        for value, count in counts.items():
            rows.append(
                {
                    "parameter": key,
                    "value": value,
                    "count": int(count),
                    "share_pct": round(100.0 * count / len(values), 2),
                }
            )
    return pd.DataFrame(rows)


def plot_equity_curve(result: WalkForwardResult, path: str | Path, *, title: str) -> None:
    """Two panels: the stitched OOS equity and the per-window returns."""
    curve = result.curve
    if curve.empty:
        return
    fig, (ax_equity, ax_windows) = plt.subplots(
        2, 1, figsize=(12, 8), sharex=False,
        gridspec_kw={"height_ratios": [2.2, 1]},
    )
    fig.suptitle(title, fontsize=13, fontweight="bold", x=0.02, ha="left")

    ax_equity.plot(curve.index, curve.to_numpy(), color="#1f4e79", linewidth=1.3)
    initial = float(result.costs.get("initial_cash", curve.iloc[0]))
    ax_equity.axhline(initial, color="#888888", linewidth=0.8, linestyle=":")
    ax_equity.fill_between(
        curve.index, initial, curve.to_numpy(),
        where=curve.to_numpy() >= initial, color="#2e7d32", alpha=0.12,
    )
    ax_equity.fill_between(
        curve.index, initial, curve.to_numpy(),
        where=curve.to_numpy() < initial, color="#c62828", alpha=0.12,
    )
    ax_equity.set_ylabel("Equity (quote currency)")
    ax_equity.set_title(
        f"Stitched out-of-sample curve  |  "
        f"return {result.aggregate.get('return_pct', float('nan')):+.2f}%  "
        f"max DD {result.aggregate.get('max_drawdown_pct', float('nan')):.2f}%  "
        f"PF {result.aggregate.get('profit_factor', float('nan')):.2f}  "
        f"trades {int(result.aggregate.get('trades', 0))}",
        fontsize=9, loc="left",
    )
    ax_equity.grid(alpha=0.25)

    table = result.table
    xs = pd.to_datetime(table["val_start"])
    returns = table["oos_return_pct"].astype(float)
    colors = np.where(returns >= 0, "#2e7d32", "#c62828")
    ax_windows.bar(xs, returns, width=4.0, color=colors, alpha=0.85)
    ax_windows.axhline(0, color="#333333", linewidth=0.8)
    mean_return = float(returns.mean())
    ax_windows.axhline(
        mean_return, color="#1f4e79", linewidth=1.0, linestyle="--",
        label=f"mean {mean_return:+.2f}%",
    )
    ax_windows.set_ylabel("Window return (%)")
    ax_windows.set_title(
        f"Per-window out-of-sample return  |  "
        f"{int((returns > 0).sum())}/{len(returns)} profitable",
        fontsize=9, loc="left",
    )
    ax_windows.legend(loc="upper left", fontsize=8, frameon=False)
    ax_windows.grid(alpha=0.25)

    for ax in (ax_equity, ax_windows):
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _fmt(value: Any, digits: int = 2, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return "n/a"
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}{suffix}"
    return f"{float(value):,.{digits}f}{suffix}"


def render_markdown(result: WalkForwardResult, *, title: str) -> str:
    """The human-readable report, including the mechanical verdict."""
    agg = result.aggregate
    deg = result.degradation
    call = verdict(result)
    cfg = result.config
    windows = result.windows
    total = len(result.table)

    lines: list[str] = []
    lines.append(f"# {title}\n")
    lines.append(f"**Verdict:** {call['statement']}\n")
    checks = call["checks"]
    lines.append(
        "| criterion | passed |\n|---|---|\n"
        + "\n".join(
            f"| {name.replace('_', ' ')} | {'yes' if ok else 'no'} |"
            for name, ok in checks.items()
        )
        + "\n"
    )

    lines.append("## Run\n")
    lines.append(f"- Pair: **{cfg.pair}**  Timeframe: **{cfg.timeframe}**")
    lines.append(
        f"- Windows: **{total}** ({len(windows) - total} skipped/failed), "
        f"partial last window: {bool(result.table['partial'].iloc[-1]) if total else 'n/a'}"
    )
    lines.append(
        f"- Train **{cfg.train}**, validate **{cfg.validate}**, "
        f"step **{cfg.step or cfg.validate}**, warmup **{cfg.warmup}**"
    )
    lines.append(f"- Optimiser metric: **{cfg.optimize_metric or 'strategy default'}**")
    lines.append(f"- Runtime: **{result.elapsed_seconds:.1f}s**")
    if result.ruin:
        lines.append(
            f"- **Ruin:** stopped after the window ending "
            f"{pd.Timestamp(result.ruin['val_end']):%Y-%m-%d}, equity "
            f"{result.ruin['equity']:,.2f} fell below the "
            f"{result.ruin['threshold']:,.2f} floor ({cfg.ruin_fraction:.0%} of start). "
            "Later windows would test a strategy the account can no longer fund."
        )
    lines.append("")

    lines.append("## Costs\n")
    lines.append("| item | value |\n|---|---|")
    for key, value in result.costs.items():
        lines.append(f"| {key.replace('_', ' ')} | {value} |")
    lines.append("")

    if result.resample:
        lines.append("## Data\n")
        lines.append("| item | value |\n|---|---|")
        for key, value in result.resample.items():
            lines.append(f"| {key.replace('_', ' ')} | {value} |")
        lines.append("")

    lines.append("## Out-of-sample aggregate (stitched curve)\n")
    lines.append("| statistic | value |\n|---|---|")
    aggregate_rows = [
        ("total return", _fmt(agg.get("return_pct"), suffix="%")),
        ("annualised return", _fmt(agg.get("annualized_return_pct"), suffix="%")),
        ("max drawdown", _fmt(agg.get("max_drawdown_pct"), suffix="%")),
        ("Sharpe (bar-annualised)", _fmt(agg.get("sharpe"))),
        ("Sortino", _fmt(agg.get("sortino"))),
        ("Calmar", _fmt(agg.get("calmar"))),
        ("trades", _fmt(agg.get("trades"))),
        ("win rate", _fmt(agg.get("win_rate_pct"), suffix="%")),
        ("profit factor", _fmt(agg.get("profit_factor"))),
        ("expectancy per trade", _fmt(agg.get("expectancy"), 3)),
    ]
    lines.extend(f"| {name} | {value} |" for name, value in aggregate_rows)
    lines.append("")

    diagnostics = diagnostics_total(windows)
    if diagnostics:
        lines.append("## Setup funnel (out-of-sample, summed over every window)\n")
        lines.append(
            "Counters the strategy exposes through ``diagnostics()``. They describe how "
            "setups died, not just how the survivors traded.\n"
        )
        lines.append("| counter | count |\n|---|---|")
        for name, value in diagnostics.items():
            lines.append(f"| {name.replace('_', ' ')} | {_fmt(value)} |")
        lines.append("")

    lines.append("## In-sample vs out-of-sample (overfitting check)\n")
    lines.append("| statistic | in-sample | out-of-sample | difference |\n|---|---|---|---|")
    degradation_rows = [
        (
            "mean annualised return",
            _fmt(deg.get("is_annualized_return_pct_mean"), suffix="%"),
            _fmt(deg.get("oos_annualized_return_pct_mean"), suffix="%"),
            _fmt(deg.get("annualized_return_degradation_pp"), suffix=" pp"),
        ),
        (
            "mean Sharpe",
            _fmt(deg.get("is_sharpe_mean")),
            _fmt(deg.get("oos_sharpe_mean")),
            _fmt(deg.get("sharpe_degradation")),
        ),
        (
            "mean profit factor",
            _fmt(deg.get("is_profit_factor_mean")),
            _fmt(deg.get("oos_profit_factor_mean")),
            "",
        ),
        (
            "median annualised return",
            _fmt(deg.get("is_annualized_return_pct_median"), suffix="%"),
            _fmt(deg.get("oos_annualized_return_pct_median"), suffix="%"),
            _fmt(deg.get("annualized_return_degradation_pp_median"), suffix=" pp"),
        ),
        (
            "profitable windows",
            _fmt(deg.get("is_positive_window_share_pct"), suffix="%"),
            _fmt(deg.get("oos_positive_window_share_pct"), suffix="%"),
            "",
        ),
    ]
    lines.extend(
        f"| {name} | {is_v} | {oos_v} | {diff} |"
        for name, is_v, oos_v, diff in degradation_rows
    )
    lines.append("")
    lines.append(
        "Return efficiency is the out-of-sample share of the in-sample annualised "
        "return, using medians: "
        f"**{_fmt(deg.get('return_efficiency'), 2)}** "
        f"(means: {_fmt(deg.get('return_efficiency_mean'), 2)}). "
        "Medians are the headline because a few extreme weeks can dominate a mean.\n"
    )

    lines.append("## Per-window results\n")
    lines.append(
        "The full table is in `windows.csv`. Parameters shown are the ones chosen on "
        "that window's training block and applied untouched to the validation block.\n"
    )
    table = result.table.copy()
    if not table.empty:
        table["validation"] = (
            pd.to_datetime(table["val_start"]).dt.strftime("%Y-%m-%d")
            + " to "
            + pd.to_datetime(table["val_end"]).dt.strftime("%Y-%m-%d")
        )
        display = table[
            [
                "validation",
                "is_return_pct",
                "is_sharpe",
                "oos_return_pct",
                "oos_max_drawdown_pct",
                "oos_win_rate_pct",
                "oos_profit_factor",
                "oos_trades",
                "params",
            ]
        ].rename(
            columns={
                "is_return_pct": "IS return %",
                "is_sharpe": "IS Sharpe",
                "oos_return_pct": "OOS return %",
                "oos_max_drawdown_pct": "OOS max DD %",
                "oos_win_rate_pct": "OOS win %",
                "oos_profit_factor": "OOS PF",
                "oos_trades": "OOS trades",
                "params": "chosen parameters",
            }
        )
        for column in display.columns:
            if display[column].dtype.kind == "f":
                display[column] = display[column].round(3)
        lines.append(display.to_markdown(index=False))
        lines.append("")

    if result.skipped:
        lines.append("## Skipped windows\n")
        for entry in result.skipped:
            lines.append(f"- {entry['window']['val_start']}: {entry['error']}")
        lines.append("")

    lines.append("## Parameter stability\n")
    lines.append(
        "A strategy whose optimiser picks a different parameter every week is "
        "fragile even before out-of-sample testing.\n"
    )
    choices = parameter_choices(result)
    if not choices.empty:
        lines.append(choices.to_markdown(index=False))
        lines.append("")

    return "\n".join(lines)


__all__ = ["parameter_choices", "plot_equity_curve", "render_markdown", "verdict", "write_report"]
