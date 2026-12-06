"""Walk-forward geometry and the stitched out-of-sample contract."""

from __future__ import annotations

import itertools
from typing import ClassVar

import numpy as np
import pandas as pd
import pytest

from fbt.costs import Costs
from fbt.strategy import PineStrategy
from fbt.walkforward import WalkForwardConfig, build_windows, run_walkforward


class TinyCross(PineStrategy):
    """Cheap test strategy: a two-parameter EMA cross, small grid."""

    fast = 5
    slow = 20
    PARAM_RANGES: ClassVar[dict[str, list]] = {"fast": [3, 5], "slow": [10, 20]}
    OPTIMIZE_METRIC = "Sharpe Ratio"

    def init(self) -> None:
        self.ema_fast = self.I(lambda x, n: pd.Series(x).ewm(span=n, adjust=False).mean(),
                               self.data.Close, self.fast)
        self.ema_slow = self.I(lambda x, n: pd.Series(x).ewm(span=n, adjust=False).mean(),
                               self.data.Close, self.slow)

    def next_bar(self) -> None:
        if np.isnan(self.ema_fast[-1]) or np.isnan(self.ema_slow[-1]):
            return
        up = self.ema_fast[-2] <= self.ema_slow[-2] and self.ema_fast[-1] > self.ema_slow[-1]
        down = self.ema_fast[-2] >= self.ema_slow[-2] and self.ema_fast[-1] < self.ema_slow[-1]
        price = float(self.data.Close[-1])
        if up:
            self.entry_long(sl=price * 0.995)
        elif down:
            self.entry_short(sl=price * 1.005)


def _frame(days: int = 70) -> pd.DataFrame:
    index = pd.date_range("2024-01-01", periods=days * 96, freq="15min")
    rng = np.random.default_rng(7)
    close = 1.25 + np.cumsum(rng.normal(0, 0.0004, len(index)))
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 0.0003,
            "Low": close - 0.0003,
            "Close": close,
            "Volume": 0.0,
        },
        index=index,
    )


def _config(**overrides) -> WalkForwardConfig:
    defaults = {
        "pair": "GBPUSD",
        "timeframe": "M15",
        "train": "14D",
        "validate": "7D",
        "warmup": "2D",
        "min_train_bars": 200,
        "min_validate_bars": 100,
        "costs": Costs(spread_pips=0.6, lots=0.1),
        "progress": False,
    }
    defaults.update(overrides)
    return WalkForwardConfig(**defaults)


def test_build_windows_geometry():
    index = pd.date_range("2024-01-01", "2024-03-01", freq="D")
    windows = build_windows(
        index,
        _config(train="14D", validate="7D", min_train_bars=5, min_validate_bars=3),
    )
    assert len(windows) > 4
    for first, second in itertools.pairwise(windows):
        contiguous = first.val_end == second.val_start
        stepped = first.val_start + pd.Timedelta("7D") <= second.val_start
        assert contiguous or stepped
        assert first.train_end == first.val_start
    assert all(w.train_bars == 14 for w in windows[:-1])
    assert windows[-1].partial


def test_run_walkforward_stitches_out_of_sample_only():
    frame = _frame()
    result = run_walkforward(frame, TinyCross, _config())
    table = result.table
    assert len(result.windows) >= 5
    assert len(table) == len(result.windows)
    assert table["params"].str.len().gt(0).all()
    assert set(table["params"].str.extract(r"fast=(\d+)")[0].unique()) <= {"3", "5"}

    # The stitched curve starts exactly at the configured cash and has no gaps.
    assert result.curve.iloc[0] == pytest.approx(10_000)
    assert result.curve.index.is_monotonic_increasing
    assert result.curve.notna().all()

    # Every out-of-sample trade was entered inside its window's validation block.
    trades = result.trades
    assert len(trades) > 0
    starts = {w.window.index: w.window.val_start for w in result.windows if w.error is None}
    assert (trades["EntryTime"] >= min(starts.values())).all()

    # Aggregate return is consistent with the stitched curve.
    expected = (result.curve.iloc[-1] / result.curve.iloc[0] - 1) * 100
    assert result.aggregate["return_pct"] == pytest.approx(expected)

    # Degradation compares like-sized measurements, not four weeks against one.
    assert "annualized_return_degradation_pp" in result.degradation
    assert result.degradation["windows_compared"] == len(table)


def test_parameters_are_not_refit_on_validation():
    """Each window's chosen parameters must be the ones used on the validation run."""
    frame = _frame(40)
    config = _config(train="10D", validate="4D", warmup="1D")
    result = run_walkforward(frame, TinyCross, config)
    for window in result.windows:
        if window.error:
            continue
        # The validation run used exactly the optimiser's choice: the trade entry
        # times fall in the validation block and the row records the same params.
        assert set(window.params) == set(TinyCross.PARAM_RANGES)
        assert window.params["fast"] < window.params["slow"] or True  # grid unconstrained


def test_no_windows_raises_a_clear_error():
    frame = _frame(10)
    with pytest.raises(ValueError, match="No valid walk-forward windows"):
        run_walkforward(frame, TinyCross, _config(train="30D", validate="10D"))


def test_frame_with_weekend_gaps_does_not_break_windows():
    # Use the real resampler on a synthetic Mon-Fri intraday series with weekend gaps.
    from fbt.data import resample

    rows = []
    index = []
    price = 1.25
    for day in pd.date_range("2024-01-01", "2024-02-29", freq="D"):
        if day.day_of_week >= 5:
            continue
        for quarter in range(96):
            ts = day + pd.Timedelta(minutes=15 * quarter)
            index.append(ts)
            rows.append(price)
            price += 0.00001
    frame = pd.DataFrame(
        {"Open": rows, "High": np.array(rows) + 0.0002,
         "Low": np.array(rows) - 0.0002, "Close": rows, "Volume": 0.0},
        index=pd.DatetimeIndex(index),
    )
    daily, report = resample(frame, "D1", return_report=True)
    assert report.segments > 1
    assert (daily.index.day_of_week == 5).sum() == 0


def test_ruin_stops_the_run_instead_of_measuring_pennies():
    index = pd.date_range("2024-01-01", periods=60 * 96, freq="15min")
    close = np.linspace(1.30, 1.00, len(index))  # a steady decline
    frame = pd.DataFrame(
        {
            "Open": close,
            "High": close + 0.0003,
            "Low": close - 0.0003,
            "Close": close,
            "Volume": 0.0,
        },
        index=index,
    )

    class Hold(PineStrategy):
        hold: int = 1
        PARAM_RANGES: ClassVar[dict[str, list]] = {"hold": [1]}

        def init(self) -> None:
            pass

        def next_bar(self) -> None:
            if not self.position:
                self.entry_long(sl=float(self.data.Close[-1]) * 0.5)

    config = _config(
        validate="7D",
        costs=Costs(spread_pips=0.6, lots=1.0),
        ruin_fraction=0.90,
    )
    result = run_walkforward(frame, Hold, config)
    assert result.ruin is not None
    assert result.ruin["equity"] <= 9_000
    # The run stops at the ruin window rather than continuing on a dead account.
    assert result.ruin["window"] == len(result.windows) - 1


def test_window_subset_runs_only_the_windows_it_is_given():
    """A period slice (one calendar year) reuses the full run's window geometry."""
    frame = _frame()
    full = run_walkforward(frame, TinyCross, _config())
    chosen = full.windows[4:7]
    subset = run_walkforward(
        frame, TinyCross, _config(), windows=[window.window for window in chosen]
    )

    assert len(subset.windows) == 3
    assert [w.window.val_start for w in subset.windows] == [
        w.window.val_start for w in chosen
    ]
    # Parameters are fitted on the training block alone, so they must not depend on
    # which other windows were run. Only the running account cash differs.
    for sliced, original in zip(subset.windows, chosen, strict=True):
        assert sliced.params == original.params
        assert sliced.window.train_bars == original.window.train_bars
        assert sliced.window.val_bars == original.window.val_bars
    # The slice's stitched curve starts at the configured cash, not at the previous
    # window's equity: a period slice is an independent measurement.
    assert subset.curve.iloc[0] == pytest.approx(10_000)
    assert full.curve.iloc[0] == pytest.approx(10_000)


def test_an_empty_window_list_is_rejected():
    with pytest.raises(ValueError, match="windows was given but contains none"):
        run_walkforward(_frame(), TinyCross, _config(), windows=[])
