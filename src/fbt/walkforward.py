"""Walk-forward optimisation.

The protocol, in plain terms:

1. Cut the history into consecutive *validation* blocks (one week by default).
2. For each block, take the *training* block immediately before it (four weeks by
   default) and optimise the strategy's declared parameter ranges on it.
3. Freeze those parameters and run them, untouched, on the validation block.
4. Stitch the validation equity curves together into one continuous out-of-sample
   curve and report the gap between in-sample and out-of-sample performance.

Indicators need warmup.  Each block is therefore run on extra bars *before* it
starts, with entries disabled until the block's first bar, so the measured period is
exactly the block and no trade leaks across the boundary.

Nothing is ever re-optimised on the validation data.  That is the whole point.
"""

from __future__ import annotations

import sys
import time
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from backtesting import Backtest

from . import metrics as m
from .costs import Costs
from .data import PairSpec, pair_spec, to_backtesting
from .strategy import PineStrategy


@dataclass(frozen=True)
class WalkForwardConfig:
    """Window geometry and run options.

    ``train``/``validate``/``step``/``warmup`` accept anything ``pandas.Timedelta``
    understands (``"28D"``, ``"4W"`` is not a timedelta, so use ``"28D"``).

    ``ruin_fraction`` stops the run once equity falls below that fraction of the
    starting cash.  Continuing past ruin would measure a fixed-lot strategy on an
    account that can no longer fund its lot size, and its percentage returns would be
    arithmetic on pennies rather than a tradeable result.
    """

    pair: str = "GBPUSD"
    timeframe: str = "M15"
    train: str = "28D"
    validate: str = "7D"
    step: str | None = None
    warmup: str = "3D"
    min_train_bars: int = 200
    min_validate_bars: int = 50
    include_partial_last: bool = True
    ruin_fraction: float = 0.10
    optimize_metric: str | None = None
    max_tries: int | None = None
    costs: Costs | None = None
    progress: bool = True

    def resolved_costs(self) -> Costs:
        return self.costs or Costs.for_pair(self.pair)

    @property
    def train_delta(self) -> pd.Timedelta:
        return pd.Timedelta(self.train)

    @property
    def validate_delta(self) -> pd.Timedelta:
        return pd.Timedelta(self.validate)

    @property
    def step_delta(self) -> pd.Timedelta:
        return pd.Timedelta(self.step) if self.step else self.validate_delta

    @property
    def warmup_delta(self) -> pd.Timedelta:
        return pd.Timedelta(self.warmup)

    def describe(self) -> dict[str, Any]:
        return {
            "pair": self.pair,
            "timeframe": self.timeframe,
            "train": self.train,
            "validate": self.validate,
            "step": self.step or self.validate,
            "warmup": self.warmup,
            "optimize_metric": self.optimize_metric,
            "ruin_fraction": self.ruin_fraction,
        }


@dataclass(frozen=True)
class Window:
    """One train/validate pair of date ranges (half-open: ``start <= t < end``)."""

    index: int
    train_start: pd.Timestamp
    train_end: pd.Timestamp
    val_start: pd.Timestamp
    val_end: pd.Timestamp
    train_bars: int
    val_bars: int
    partial: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "window": self.index,
            "train_start": self.train_start,
            "train_end": self.train_end,
            "val_start": self.val_start,
            "val_end": self.val_end,
            "train_bars": self.train_bars,
            "val_bars": self.val_bars,
            "partial": self.partial,
        }


def build_windows(index: pd.DatetimeIndex, config: WalkForwardConfig) -> list[Window]:
    """Consecutive rolling windows over ``index``.

    The validation blocks are adjacent by default, so the stitched out-of-sample
    curve is continuous.  The final block may be shorter than ``validate`` when the
    history ends mid-week; it is included and flagged ``partial`` when it still has
    ``min_validate_bars`` bars.
    """
    if len(index) == 0:
        return []
    start = index[0].floor("D")
    end = index[-1]
    train, validate, step = (
        config.train_delta,
        config.validate_delta,
        config.step_delta,
    )

    windows: list[Window] = []
    cursor = start
    while cursor + train < end + pd.Timedelta(nanoseconds=1):
        train_start = cursor
        train_end = train_start + train
        val_start = train_end
        val_end = min(val_start + validate, end)
        if val_start >= end:
            break
        hi = index.searchsorted(val_end, side="right")
        train_i = index.searchsorted(train_start, side="left")
        train_hi_i = index.searchsorted(train_end, side="left")
        val_i = train_hi_i
        val_bars = hi - val_i
        train_bars = train_hi_i - train_i
        if val_bars < config.min_validate_bars:
            if not windows:
                cursor += step
                continue
            break
        if train_bars < config.min_train_bars:
            cursor += step
            continue
        partial = (val_end - val_start) < validate - pd.Timedelta("1min")
        if partial and not config.include_partial_last:
            break
        windows.append(
            Window(
                index=len(windows),
                train_start=train_start,
                train_end=train_end,
                val_start=val_start,
                val_end=val_end,
                train_bars=int(train_bars),
                val_bars=int(val_bars),
                partial=partial,
            )
        )
        cursor += step
        if cursor + train > end:
            break
    return windows


@dataclass
class WindowResult:
    """Everything one window produced, kept for the report and the aggregate."""

    window: Window
    params: dict[str, Any] = field(default_factory=dict)
    is_metrics: dict[str, float] = field(default_factory=dict)
    oos_metrics: dict[str, float] = field(default_factory=dict)
    equity: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    trades: pd.DataFrame = field(default_factory=pd.DataFrame)
    start_cash: float = 0.0
    end_cash: float = 0.0
    error: str | None = None
    #: Numeric counters the strategy exposed through ``diagnostics()`` for this
    #: window's out-of-sample run (setup funnel, skip reasons, and so on).
    diagnostics: dict[str, float] = field(default_factory=dict)

    def row(self) -> dict[str, Any]:
        row = self.window.as_dict()
        row.update(
            {
                "is_return_pct": self.is_metrics.get("return_pct", np.nan),
                "is_annualized_return_pct": self.is_metrics.get(
                    "annualized_return_pct", np.nan
                ),
                "is_sharpe": self.is_metrics.get("sharpe", np.nan),
                "is_max_drawdown_pct": self.is_metrics.get("max_drawdown_pct", np.nan),
                "is_profit_factor": self.is_metrics.get("profit_factor", np.nan),
                "is_trades": self.is_metrics.get("trades", 0),
                "oos_return_pct": self.oos_metrics.get("return_pct", np.nan),
                "oos_annualized_return_pct": self.oos_metrics.get(
                    "annualized_return_pct", np.nan
                ),
                "oos_sharpe": self.oos_metrics.get("sharpe", np.nan),
                "oos_max_drawdown_pct": self.oos_metrics.get(
                    "max_drawdown_pct", np.nan
                ),
                "oos_win_rate_pct": self.oos_metrics.get("win_rate_pct", np.nan),
                "oos_profit_factor": self.oos_metrics.get("profit_factor", np.nan),
                "oos_trades": self.oos_metrics.get("trades", 0),
                "params": ", ".join(f"{k}={v}" for k, v in self.params.items()),
                "start_cash": self.start_cash,
                "end_cash": self.end_cash,
                "error": self.error,
            }
        )
        return row


def diagnostics_total(windows: list[WindowResult]) -> dict[str, float]:
    """Sum each strategy diagnostic across the usable windows.

    Strategies may expose ``diagnostics()`` returning a flat dict of numbers (for
    example how many setups expired before an entry).  Summing over the stitched
    out-of-sample windows gives the run-level funnel the report prints.
    """
    totals: dict[str, float] = {}
    for window in windows:
        for key, value in (window.diagnostics or {}).items():
            totals[key] = totals.get(key, 0.0) + float(value)
    return dict(sorted(totals.items()))


def _strategy_diagnostics(result) -> dict[str, float]:
    """Collect a strategy's numeric diagnostics from a ``Backtest.run`` result."""
    strategy = getattr(result, "_strategy", None)
    collector = getattr(strategy, "diagnostics", None)
    if collector is None:
        return {}
    try:
        raw = collector() if callable(collector) else collector
        return {
            str(key): float(value)
            for key, value in dict(raw).items()
            if isinstance(value, (int, float, np.number))
            and not isinstance(value, bool)
        }
    except Exception:  # noqa: BLE001 - diagnostics must never break a backtest
        return {}


@dataclass
class WalkForwardResult:
    """The complete walk-forward run, ready for reporting."""

    config: WalkForwardConfig
    strategy_name: str
    windows: list[WindowResult]
    table: pd.DataFrame
    curve: pd.Series
    trades: pd.DataFrame
    aggregate: dict[str, float]
    degradation: dict[str, float | None]
    costs: dict[str, Any]
    spec: PairSpec
    resample: dict[str, Any] = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    skipped: list[dict[str, Any]] = field(default_factory=list)
    ruin: dict[str, Any] | None = None

    @property
    def oos_trades(self) -> pd.DataFrame:
        return self.trades

    def summary(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy_name,
            "config": self.config.describe(),
            "costs": self.costs,
            "resample": self.resample,
            "windows": len(self.windows),
            "windows_with_errors": int(sum(1 for w in self.windows if w.error)),
            "ruin": self.ruin,
            "aggregate": self.aggregate,
            "degradation": self.degradation,
            "diagnostics": diagnostics_total(self.windows),
            "elapsed_seconds": round(self.elapsed_seconds, 2),
        }


def _configured(
    strategy_cls: type[PineStrategy],
    config: WalkForwardConfig,
    *,
    trading_start: pd.Timestamp,
) -> type[PineStrategy]:
    return strategy_cls.configure(
        pair=config.pair,
        timeframe=config.timeframe,
        costs=config.resolved_costs(),
        trading_start=trading_start,
    )


def _backtest_kwargs(
    costs: Costs, spec: PairSpec, reference_price: float, cash: float
) -> dict[str, Any]:
    kwargs = costs.backtest_kwargs(spec, reference_price)
    kwargs["cash"] = float(cash)
    return kwargs


def _reference_price(frame: pd.DataFrame) -> float:
    price = float(frame["Close"].median())
    if not np.isfinite(price) or price <= 0:
        raise ValueError("Cannot determine a reference price for cost conversion")
    return price


def run_walkforward(
    frame: pd.DataFrame,
    strategy_cls: type[PineStrategy],
    config: WalkForwardConfig,
    *,
    constraint: Callable[[dict], bool] | None = None,
    windows: Sequence[Window] | None = None,
) -> WalkForwardResult:
    """Run the whole walk-forward protocol and return the stitched result.

    ``frame`` is the resampled OHLC frame (``fbt.data.load_pair``); its attrs are
    copied into the result so the report can record how the bars were built.
    ``constraint`` filters parameter combinations, e.g. ``fast < slow``.

    ``windows`` restricts the protocol to a subset of the windows the frame yields,
    for slicing a study by period (one calendar year at a time) without changing the
    window geometry.  Pass windows produced by :func:`build_windows` on the *same*
    frame: each window is run on its own train/validate slice, so the subset's numbers
    are the numbers those windows would have produced inside the full run, except that
    the account starts again at the configured initial cash instead of carrying the
    earlier windows' equity forward.
    """
    started = time.perf_counter()
    spec = pair_spec(config.pair)
    costs = config.resolved_costs()
    data = to_backtesting(frame)
    index = data.index
    if windows is None:
        windows = build_windows(index, config)
        if not windows:
            raise ValueError(
                "No valid walk-forward windows: history is shorter than train+validate "
                f"({config.train}+{config.validate}) or below the bar minimums"
            )
    else:
        windows = list(windows)
        if not windows:
            raise ValueError("windows was given but contains none")

    metric = config.optimize_metric or strategy_cls.OPTIMIZE_METRIC
    ranges = dict(strategy_cls.PARAM_RANGES)
    if not ranges:
        raise ValueError(f"{strategy_cls.__name__} declares no PARAM_RANGES")

    results: list[WindowResult] = []
    skipped: list[dict[str, Any]] = []
    cash = float(costs.initial_cash)
    ruin: dict[str, Any] | None = None
    ruin_level = float(costs.initial_cash) * config.ruin_fraction

    for window in windows:
        if config.progress and (window.index % 25 == 0 or window.index == len(windows) - 1):
            print(
                f"  window {window.index + 1}/{len(windows)} "
                f"train {window.train_start.date()}..{window.train_end.date()} "
                f"validate {window.val_start.date()}..{window.val_end.date()}",
                file=sys.stderr,
                flush=True,
            )
        train_run = _slice(
            data,
            max(index[0], window.train_start - config.warmup_delta),
            window.train_end,
            inclusive_end=False,
        )
        val_run = _slice(
            data,
            max(index[0], window.train_end - config.warmup_delta),
            window.val_end,
            inclusive_end=True,
        )
        reference = _reference_price(train_run)

        try:
            train_cls = _configured(strategy_cls, config, trading_start=window.train_start)
            train_bt = Backtest(
                train_run, train_cls, **_backtest_kwargs(costs, spec, reference, costs.initial_cash)
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                best = train_bt.optimize(
                    **ranges,
                    maximize=metric,
                    method="grid",
                    max_tries=config.max_tries,
                    constraint=constraint,
                )
            params = {
                key: getattr(best._strategy, key) for key in ranges
            }
            is_equity = best._equity_curve["Equity"].astype(float)
            is_trades = best._trades
            is_metrics = m.window_metrics(
                equity=is_equity,
                trades=is_trades,
                timeframe=config.timeframe,
                initial_cash=costs.initial_cash,
            )

            val_cls = _configured(strategy_cls, config, trading_start=window.val_start)
            val_reference = _reference_price(val_run)
            val_bt = Backtest(
                val_run, val_cls, **_backtest_kwargs(costs, spec, val_reference, cash)
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                val = val_bt.run(**params)
            oos_equity = val["_equity_curve"]["Equity"].astype(float)
            oos_equity = oos_equity[oos_equity.index >= window.val_start]
            if oos_equity.empty or float(oos_equity.iloc[0]) != cash:
                # No trades before the validation block, so the first value must be
                # the starting cash; rebase defensively if a library version differs.
                oos_equity = oos_equity / float(oos_equity.iloc[0]) * cash
            oos_trades = _filter_trades(val["_trades"], window.val_start)
            oos_metrics = m.window_metrics(
                equity=oos_equity,
                trades=oos_trades,
                timeframe=config.timeframe,
                initial_cash=cash,
            )
            results.append(
                WindowResult(
                    window=window,
                    params=params,
                    is_metrics=is_metrics,
                    oos_metrics=oos_metrics,
                    equity=oos_equity,
                    trades=oos_trades,
                    start_cash=cash,
                    end_cash=float(oos_equity.iloc[-1]),
                    diagnostics=_strategy_diagnostics(val),
                )
            )
            cash = float(oos_equity.iloc[-1])
            if cash <= ruin_level:
                ruin = {
                    "window": window.index,
                    "val_start": window.val_start,
                    "val_end": window.val_end,
                    "equity": cash,
                    "threshold": ruin_level,
                }
                break
        except Exception as exc:  # noqa: BLE001 - one bad window must not kill the run
            skipped.append({"window": window.as_dict(), "error": f"{type(exc).__name__}: {exc}"})
            results.append(WindowResult(window=window, error=f"{type(exc).__name__}: {exc}"))

    usable = [r for r in results if r.error is None]
    if not usable:
        first = skipped[0]["error"] if skipped else "unknown error"
        raise RuntimeError(f"Every walk-forward window failed; first error: {first}")

    table = pd.DataFrame([r.row() for r in usable])
    curve = m.stitched_curve([r.equity for r in usable], costs.initial_cash)
    trades = pd.concat([r.trades for r in usable if r.trades is not None and len(r.trades)],
                       ignore_index=True) if usable else pd.DataFrame()
    aggregate = m.aggregate_metrics(
        curve, trades, timeframe=config.timeframe, initial_cash=costs.initial_cash
    )
    degrade = m.degradation(table)
    elapsed = time.perf_counter() - started

    return WalkForwardResult(
        config=config,
        strategy_name=strategy_cls.__name__,
        windows=results,
        table=table,
        curve=curve,
        trades=trades,
        aggregate=aggregate,
        degradation=degrade,
        costs=costs.describe(spec),
        spec=spec,
        resample=dict(frame.attrs.get("resample", {})),
        elapsed_seconds=elapsed,
        skipped=skipped,
        ruin=ruin,
    )


def _slice(
    frame: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    inclusive_end: bool,
) -> pd.DataFrame:
    index = frame.index
    lo = index.searchsorted(start, side="left")
    hi = index.searchsorted(end, side="right" if inclusive_end else "left")
    out = frame.iloc[lo:hi].copy()
    out.attrs.update(frame.attrs)
    return out


def _filter_trades(trades: pd.DataFrame, start: pd.Timestamp) -> pd.DataFrame:
    if trades is None or len(trades) == 0:
        return pd.DataFrame()
    filtered = trades[trades["EntryTime"] >= start].copy()
    return filtered.reset_index(drop=True)


__all__ = [
    "WalkForwardConfig",
    "WalkForwardResult",
    "Window",
    "WindowResult",
    "build_windows",
    "diagnostics_total",
    "run_walkforward",
]
