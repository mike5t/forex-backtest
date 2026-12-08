"""Statistics that answer the questions a tradeable edge has to answer.

Per window we report the things a scalper judges a system by: return, win rate,
profit factor, maximum drawdown and number of trades.  On the stitched out-of-sample
curve we report the same aggregates.  The overfitting measure is the *degradation*
between what the optimiser achieved in-sample and what the untouched parameters
achieved on the next unseen block.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

#: Bar counts used to annualise Sharpe/Sortino.  FX trades roughly 24h x 5d x 52w.
MINUTES_PER_YEAR = 24 * 60 * 5 * 52

BAR_MINUTES = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "M30": 30,
    "H1": 60,
    "H4": 240,
    "D1": 1440,
}

EMPTY_METRICS = {
    "return_pct": math.nan,
    "annualized_return_pct": math.nan,
    "max_drawdown_pct": math.nan,
    "sharpe": math.nan,
    "sortino": math.nan,
    "calmar": math.nan,
    "trades": 0,
    "win_rate_pct": math.nan,
    "profit_factor": math.nan,
    "avg_trade_pct": math.nan,
    "expectancy": math.nan,
    "exposure_pct": math.nan,
}


def bars_per_year(timeframe: str) -> float:
    try:
        minutes = BAR_MINUTES[timeframe]
    except KeyError as exc:
        raise KeyError(f"Unknown timeframe {timeframe!r}") from exc
    return MINUTES_PER_YEAR / minutes


def drawdown_series(equity: pd.Series) -> pd.Series:
    """Fractional drawdown from the running peak (negative numbers)."""
    peak = equity.cummax()
    return equity / peak - 1.0


def equity_metrics(
    equity: pd.Series,
    *,
    timeframe: str,
    initial_cash: float | None = None,
) -> dict[str, float]:
    """Return/risk statistics from an equity curve.

    ``annualized_return_pct`` extrapolates the window's growth rate to a year, which
    makes a four-week training block comparable with a one-week validation block.
    For very short windows it is a noisy extrapolation; it is reported alongside the
    raw return, never instead of it.
    """
    equity = equity.dropna()
    if equity.empty:
        return dict(EMPTY_METRICS)
    start = float(initial_cash if initial_cash is not None else equity.iloc[0])
    end = float(equity.iloc[-1])
    if start <= 0:
        return dict(EMPTY_METRICS)
    total_return = end / start - 1.0

    if isinstance(equity.index, pd.DatetimeIndex) and len(equity) > 1:
        span_days = (equity.index[-1] - equity.index[0]).total_seconds() / 86400.0
    else:
        span_days = len(equity) / bars_per_year(timeframe) * 365.25
    years = span_days / 365.25
    # Annualising a few days of returns extrapolates noise into meaningless
    # percentages (a 4-day win becomes a millions-percent year). Only report it when
    # the window covers at least five days; raw return is always reported.
    if years > 5 / 365.25 and end > 0:
        annualized = (1.0 + total_return) ** (1.0 / years) - 1.0
    else:
        annualized = math.nan

    returns = equity.pct_change().dropna()
    if len(returns) > 1:
        std = float(returns.std(ddof=1))
        mean = float(returns.mean())
        scale = math.sqrt(bars_per_year(timeframe))
        sharpe = mean / std * scale if std > 0 else math.nan
        downside = float(returns[returns < 0].std(ddof=1)) if (returns < 0).any() else 0.0
        sortino = mean / downside * scale if downside > 0 else math.nan
    else:
        sharpe = sortino = math.nan

    max_dd = float(drawdown_series(equity).min())
    calmar = annualized / abs(max_dd) if max_dd < 0 else math.nan

    return {
        "return_pct": total_return * 100.0,
        "annualized_return_pct": annualized * 100.0 if not math.isnan(annualized) else math.nan,
        "max_drawdown_pct": max_dd * 100.0,
        "sharpe": sharpe,
        "sortino": sortino,
        "calmar": calmar,
        "trades": 0,
        "win_rate_pct": math.nan,
        "profit_factor": math.nan,
        "avg_trade_pct": math.nan,
        "expectancy": math.nan,
        "exposure_pct": math.nan,
    }


def trade_metrics(trades: pd.DataFrame) -> dict[str, float]:
    """Win rate, profit factor and per-trade expectancy from closed trades."""
    if trades is None or len(trades) == 0:
        return {
            "trades": 0,
            "win_rate_pct": math.nan,
            "profit_factor": math.nan,
            "avg_trade_pct": math.nan,
            "expectancy": math.nan,
        }
    pnl = trades["PnL"].astype(float)
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    gross_win = float(wins.sum())
    gross_loss = float(-losses.sum())
    if gross_loss > 0:
        profit_factor = gross_win / gross_loss
    elif gross_win > 0:
        profit_factor = math.inf
    else:
        profit_factor = math.nan
    return {
        "trades": len(trades),
        "win_rate_pct": float((pnl > 0).mean() * 100.0),
        "profit_factor": profit_factor,
        "avg_trade_pct": float(trades["ReturnPct"].astype(float).mean() * 100.0)
        if "ReturnPct" in trades
        else math.nan,
        "expectancy": float(pnl.mean()),
    }


def window_metrics(
    *,
    equity: pd.Series,
    trades: pd.DataFrame,
    timeframe: str,
    initial_cash: float,
) -> dict[str, float]:
    """Equity and trade statistics for one window, merged into one dict."""
    metrics = equity_metrics(equity, timeframe=timeframe, initial_cash=initial_cash)
    metrics.update({k: v for k, v in trade_metrics(trades).items() if k != "trades"})
    metrics["trades"] = len(trades) if trades is not None else 0
    return metrics


def stitched_curve(pieces: list[pd.Series], initial_cash: float) -> pd.Series:
    """Chain per-window equity pieces into one continuous out-of-sample curve.

    Each piece is expressed as a growth factor from its own first value, so windows
    are compounded: ending the first week at 10,100 makes the second week start at
    10,100.  Pieces must already be trimmed to their validation period.
    """
    curve_parts: list[pd.Series] = []
    running = float(initial_cash)
    for piece in pieces:
        piece = piece.dropna()
        if piece.empty:
            continue
        growth = piece / float(piece.iloc[0])
        scaled = growth * running
        curve_parts.append(scaled)
        running = float(scaled.iloc[-1])
    if not curve_parts:
        return pd.Series(dtype=float, name="equity")
    curve = pd.concat(curve_parts)
    curve = curve[~curve.index.duplicated(keep="last")].sort_index()
    curve.name = "equity"
    return curve


def aggregate_metrics(
    curve: pd.Series,
    trades: pd.DataFrame,
    *,
    timeframe: str,
    initial_cash: float,
) -> dict[str, float]:
    """Aggregate statistics on the stitched out-of-sample curve and all OOS trades."""
    metrics = equity_metrics(curve, timeframe=timeframe, initial_cash=initial_cash)
    trade = trade_metrics(trades)
    metrics.update({k: v for k, v in trade.items() if k != "trades"})
    metrics["trades"] = trade["trades"]
    return metrics


def degradation(windows: pd.DataFrame) -> dict[str, float | None]:
    """How much of the in-sample edge survives out of sample.

    A toy strategy whose optimiser picks parameters that only worked in the training
    block shows a large positive gap here.  ``return_efficiency`` is the share of the
    annualised in-sample return that reappears out of sample; values near 1 mean the
    edge held, values near 0 or negative mean it did not.
    """
    if windows.empty:
        return {}

    columns = {"is_return_pct", "oos_return_pct", "train_start", "train_end",
               "val_start", "val_end", "is_sharpe", "oos_sharpe",
               "is_profit_factor", "oos_profit_factor"}
    if not columns.issubset(windows.columns):
        return {}
    usable = windows.dropna(
        subset=["is_return_pct", "oos_return_pct", "val_start", "val_end"]
    ).copy()
    if usable.empty:
        return {}

    is_ann = _annualized_series(usable, "is_return_pct", "train_start", "train_end")
    oos_ann = _annualized_series(usable, "oos_return_pct", "val_start", "val_end")
    valid = is_ann.notna() & oos_ann.notna()
    usable, is_ann, oos_ann = usable[valid], is_ann[valid], oos_ann[valid]
    if usable.empty:
        return {}

    is_sharpe = usable["is_sharpe"].astype(float)
    oos_sharpe = usable["oos_sharpe"].astype(float)
    is_pf = usable["is_profit_factor"].astype(float)
    oos_pf = usable["oos_profit_factor"].astype(float)

    is_mean = float(is_ann.mean())
    oos_mean = float(oos_ann.mean())
    is_median = float(is_ann.median())
    oos_median = float(oos_ann.median())
    # The median is the headline: a mean over windows is easily dominated by a few
    # extreme weeks, and those are common once costs or a losing streak have moved
    # the account size around.
    efficiency = oos_median / is_median if is_median > 0 else None
    efficiency_mean = oos_mean / is_mean if is_mean > 0 else None

    return {
        "windows_compared": len(usable),
        "is_annualized_return_pct_mean": is_mean,
        "oos_annualized_return_pct_mean": oos_mean,
        "annualized_return_degradation_pp": is_mean - oos_mean,
        "is_annualized_return_pct_median": is_median,
        "oos_annualized_return_pct_median": oos_median,
        "annualized_return_degradation_pp_median": is_median - oos_median,
        "return_efficiency": efficiency,
        "return_efficiency_mean": efficiency_mean,
        "is_sharpe_mean": float(is_sharpe.mean()),
        "oos_sharpe_mean": float(oos_sharpe.mean()),
        "sharpe_degradation": float(is_sharpe.mean() - oos_sharpe.mean()),
        "is_profit_factor_mean": float(is_pf.replace(np.inf, np.nan).mean()),
        "oos_profit_factor_mean": float(oos_pf.replace(np.inf, np.nan).mean()),
        "oos_positive_window_share_pct": float((usable["oos_return_pct"] > 0).mean() * 100.0),
        "is_positive_window_share_pct": float((usable["is_return_pct"] > 0).mean() * 100.0),
    }


def _annualized_series(
    frame: pd.DataFrame, return_col: str, start_col: str, end_col: str
) -> pd.Series:
    """Annualise each window from its raw return and its own date span.

    Windows shorter than five days are left as ``NaN``: extrapolating a few days of
    returns produces numbers in the millions of percent that say nothing about the
    strategy.  Recomputing from the raw return here keeps the figure independent of
    how the per-window table happened to be produced.
    """
    years = (
        pd.to_datetime(frame[end_col]) - pd.to_datetime(frame[start_col])
    ).dt.total_seconds() / (365.25 * 86400)
    growth = 1.0 + frame[return_col].astype(float) / 100.0
    out = pd.Series(np.nan, index=frame.index, dtype=float)
    valid = (years > 5 / 365.25) & (growth > 0)
    out[valid] = (growth[valid] ** (1.0 / years[valid]) - 1.0) * 100.0
    return out


def format_window_table(windows: pd.DataFrame) -> str:
    """A compact markdown table of the walk-forward windows."""
    if windows.empty:
        return "_no windows_"
    columns = [
        "val_start",
        "val_end",
        "is_return_pct",
        "oos_return_pct",
        "oos_max_drawdown_pct",
        "oos_win_rate_pct",
        "oos_profit_factor",
        "trades",
        "params",
    ]
    present = [c for c in columns if c in windows.columns]
    table = windows[present].copy()
    for column in table.columns:
        if column in ("val_start", "val_end"):
            table[column] = pd.to_datetime(table[column]).dt.strftime("%Y-%m-%d")
        elif table[column].dtype.kind == "f":
            table[column] = table[column].round(3)
    header = "| " + " | ".join(present) + " |"
    divider = "|" + "|".join("---" for _ in present) + "|"
    rows = [
        "| " + " | ".join(str(value) for value in row) + " |"
        for row in table.itertuples(index=False, name=None)
    ]
    return "\n".join([header, divider, *rows])


__all__ = [
    "EMPTY_METRICS",
    "aggregate_metrics",
    "bars_per_year",
    "degradation",
    "drawdown_series",
    "equity_metrics",
    "format_window_table",
    "stitched_curve",
    "trade_metrics",
    "window_metrics",
]
