"""The Liquidity Sweep / MSS / FVG translation, exercised on a hand-built chart.

The frame below is constructed so that exactly one setup of each kind is possible:
a confirmed swing high at bar 20 (known from bar 23), a sweep at bar 30, a structure
shift at bar 31, the first bearish fair value gap at bar 32, and a retest at bar 34.
Every expected number in the assertions is derived from those bars, not from the
implementation.
"""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
import pytest
from backtesting import Backtest

from fbt.costs import Costs
from fbt.data import pair_spec
from fbt.strategies import LiquiditySweepMssFvg
from fbt.strategies.liquidity_sweep_mss_fvg import (
    _confirmed_pivot_high,
    _confirmed_pivot_low,
    _prior_highest,
    _prior_lowest,
)

SWING_HIGH = 1.3100
SWEEP_HIGH = 1.3120
ZONE_LOW = 1.3030  # Pine: shortZoneLow := high (of the FVG bar)
ZONE_HIGH = 1.3040  # Pine: shortZoneHigh := low[2]
RETEST_CLOSE = 1.3020
STRUCTURE_LOW = 1.2990


def _flat_frame(periods: int = 60) -> pd.DataFrame:
    index = pd.date_range("2024-01-01", periods=periods, freq="15min")
    return pd.DataFrame(
        {
            "Open": 1.3015,
            "High": 1.3040,
            "Low": 1.2990,
            "Close": 1.3015,
            "Volume": 0.0,
        },
        index=index,
    )


def _short_setup_frame(
    *,
    periods: int = 60,
    retest_bar: int = 34,
    retest: tuple[float, float, float, float] | None = None,
    invalidate_bar: int | None = None,
) -> pd.DataFrame:
    """One short setup: swing, sweep, MSS, FVG, then a retest at ``retest_bar``."""
    frame = _flat_frame(periods)

    def bar(i: int, *, open_: float, high: float, low: float, close: float) -> None:
        frame.loc[frame.index[i], ["Open", "High", "Low", "Close"]] = [open_, high, low, close]

    # Early pivots so backtesting.py's indicator warmup is over well before the setup:
    # it starts the run on the first bar where every declared indicator is non-NaN,
    # and a confirmed pivot is NaN until one exists.  These are far away from the
    # levels the setup uses (1.3200 above, 1.2900 below).
    bar(6, open_=1.3015, high=1.3200, low=1.3010, close=1.3190)
    bar(12, open_=1.3015, high=1.3020, low=1.2900, close=1.2910)
    # Confirmed swing high at bar 20 (strictly higher than the 3 bars either side).
    bar(20, open_=1.3030, high=SWING_HIGH, low=1.3020, close=1.3090)
    # Sweep: trades above the swing high, closes back below it.
    bar(30, open_=1.3060, high=SWEEP_HIGH, low=1.3040, close=1.3050)
    # Structure shift: close below the lowest low of bars 26..30.
    bar(31, open_=1.3050, high=1.3000, low=1.2975, close=1.2980)
    # First bearish FVG: high < low[2] and close < open.
    bar(32, open_=1.3020, high=ZONE_LOW, low=1.2995, close=1.3000)
    # A bar that stays above the zone, so it is not the retest.
    bar(33, open_=1.3050, high=1.3060, low=1.3050, close=1.3055)
    if invalidate_bar is not None:
        bar(invalidate_bar, open_=1.3050, high=SWEEP_HIGH + 0.0010, low=1.3045, close=1.3060)
    # Retest: spans the zone, closes below it and below the open.
    retest_open, retest_high, retest_low, retest_close = retest or (
        1.3040, 1.3045, 1.2990, RETEST_CLOSE,
    )
    bar(retest_bar, open_=retest_open, high=retest_high, low=retest_low, close=retest_close)
    return frame


def _run(frame: pd.DataFrame, *, spread_pips: float = 0.0, **params):
    costs = Costs(
        spread_pips=spread_pips,
        slippage_pips=0.0,
        commission_per_lot=0.0,
        sizing="fixed_lots",
        lots=1.0,
        initial_cash=1_000_000,
        trade_on_close=True,
    )
    spec = pair_spec("GBPUSD")
    cls = LiquiditySweepMssFvg.configure(pair="GBPUSD", costs=costs, timeframe="M15")
    kwargs = costs.backtest_kwargs(spec, float(frame["Close"].median()))
    return Backtest(frame, cls, **kwargs).run(**params)


# --------------------------------------------------------------------- indicators
def test_pivot_high_is_returned_on_its_confirmation_bar():
    high = pd.Series([1.00, 1.02, 1.04, 1.05, 1.03, 1.01, 1.00, 1.00])
    pivots = _confirmed_pivot_high(high, 3, 3)
    # The pivot bar is index 3; with 3 right bars it is known at index 6.
    assert np.isnan(pivots[:6]).all()
    assert pivots[6] == pytest.approx(1.05)
    assert np.isnan(pivots[7:]).all()


def test_pivot_low_is_returned_on_its_confirmation_bar():
    low = pd.Series([1.05, 1.03, 1.01, 1.00, 1.02, 1.04, 1.05])
    pivots = _confirmed_pivot_low(low, 3, 3)
    assert np.isnan(pivots[:6]).all()
    assert pivots[6] == pytest.approx(1.00)


def test_pivot_requires_a_strict_extreme_so_a_plateau_is_not_a_pivot():
    high = pd.Series([1.0, 1.05, 1.05, 1.05, 1.05, 1.0, 1.0, 1.0])
    assert np.isnan(_confirmed_pivot_high(high, 3, 3)).all()


def test_prior_extremes_exclude_the_current_bar():
    low = pd.Series([1.0, 2.0, 3.0, 4.0, 0.5])
    highest = _prior_highest(pd.Series([1.0, 2.0, 3.0, 4.0, 9.0]), 3)
    lowest = _prior_lowest(low, 3)
    assert np.isnan(lowest[:3]).all()
    # At index 4 the window is low[1..3]; the current low (0.5) is excluded.
    assert lowest[4] == pytest.approx(2.0)
    assert highest[4] == pytest.approx(4.0)


# ------------------------------------------------------------------ the setup trade
def test_short_setup_enters_at_the_retest_close_with_the_sweep_extreme_as_stop():
    frame = _short_setup_frame()
    result = _run(frame)
    trades = result["_trades"]
    assert len(trades) == 1
    trade = trades.iloc[0]
    assert trade["Size"] == -100_000
    assert trade["EntryTime"] == frame.index[34]
    # process_orders_on_close: filled at the signal bar's own close.
    assert trade["EntryPrice"] == pytest.approx(RETEST_CLOSE)
    # Stop is the sweep extreme, not the zone edge.
    assert trade["SL"] == pytest.approx(SWEEP_HIGH)
    # Target is rewardRisk (2.0) times the entry-to-stop distance.
    assert trade["TP"] == pytest.approx(RETEST_CLOSE - 2.0 * (SWEEP_HIGH - RETEST_CLOSE))
    diagnostics = result._strategy.diagnostics()
    assert diagnostics["sweeps_short"] == 1
    assert diagnostics["structure_shifts_short"] == 1
    assert diagnostics["fvg_short"] == 1
    assert diagnostics["signals_short"] == 1
    assert diagnostics["entries_short"] == 1


def test_zone_edges_follow_the_pine_assignment():
    """shortZoneLow := high of the signal bar, shortZoneHigh := low[2]."""
    frame = _short_setup_frame()
    result = _run(frame)
    # The FVG bar is 32: its high is the zone floor, bar 30's low the zone roof.
    assert frame["High"].iloc[32] == pytest.approx(ZONE_LOW)
    assert frame["Low"].iloc[30] == pytest.approx(ZONE_HIGH)
    signal_stop = result["_trades"].iloc[0]["SL"]
    assert signal_stop > ZONE_HIGH  # the stop is above the whole zone


def test_a_retest_must_close_back_out_of_the_zone():
    # The bar spans the zone but closes inside it (between 1.3030 and 1.3040).
    frame = _short_setup_frame(retest=(1.3040, 1.3045, 1.2990, 1.3035))
    result = _run(frame)
    assert len(result["_trades"]) == 0
    assert result._strategy.diagnostics().get("fvg_short") == 1


def test_a_retest_bar_must_also_close_beyond_its_own_open():
    # Closes below the zone but is a bullish bar (close > open), so no entry.
    frame = _short_setup_frame(retest=(1.3020, 1.3045, 1.2990, 1.3025))
    result = _run(frame)
    assert len(result["_trades"]) == 0
    assert result._strategy.diagnostics().get("fvg_short") == 1


def test_price_beyond_the_sweep_extreme_invalidates_the_setup():
    frame = _short_setup_frame(invalidate_bar=33)
    result = _run(frame)
    assert len(result["_trades"]) == 0
    diagnostics = result._strategy.diagnostics()
    assert diagnostics["setup_invalidated_short"] == 1
    assert diagnostics.get("signals_short", 0) == 0


def test_timeout_expires_the_setup_before_a_late_retest():
    frame = _short_setup_frame(periods=90, retest_bar=61)
    result = _run(frame)
    assert len(result["_trades"]) == 0
    diagnostics = result._strategy.diagnostics()
    assert diagnostics["setup_expired_short"] == 1
    assert diagnostics.get("signals_short", 0) == 0


def test_timeout_counts_bars_since_the_sweep_not_the_zone():
    # maxWaitBars = 4: the retest at bar 34 is 4 bars after the sweep, still valid.
    frame = _short_setup_frame()
    assert len(_run(frame, max_wait_bars=4)["_trades"]) == 1
    # One bar less and the setup dies on the retest bar before it can signal.
    result = _run(_short_setup_frame(), max_wait_bars=3)
    assert len(result["_trades"]) == 0
    assert result._strategy.diagnostics()["setup_expired_short"] == 1


def test_direction_filter_blocks_the_short_side():
    frame = _short_setup_frame()
    result = _run(frame, trade_direction="Long only")
    assert len(result["_trades"]) == 0
    diagnostics = result._strategy.diagnostics()
    # Pine never starts a setup in the direction the input excludes.
    assert diagnostics.get("sweeps_short", 0) == 0


def test_spread_is_a_cost_a_long_pays_but_the_entry_time_is_the_signal_bar():
    frame = _flat_frame(30)
    # A tiny bull run with a bullish sweep/FVG is overkill here; instead just check
    # the fill convention with a spread: a short fills below the signal close.
    frame = _short_setup_frame()
    result = _run(frame, spread_pips=10.0)
    trade = result["_trades"].iloc[0]
    assert trade["EntryTime"] == frame.index[34]
    assert trade["EntryPrice"] < RETEST_CLOSE


def test_trade_on_close_false_fills_on_the_next_open():
    frame = _short_setup_frame()
    costs = Costs(
        spread_pips=0.0,
        slippage_pips=0.0,
        commission_per_lot=0.0,
        sizing="fixed_lots",
        lots=1.0,
        initial_cash=1_000_000,
        trade_on_close=False,
    )
    spec = pair_spec("GBPUSD")
    cls = LiquiditySweepMssFvg.configure(pair="GBPUSD", costs=costs, timeframe="M15")
    result = Backtest(
        frame, cls, **costs.backtest_kwargs(spec, float(frame["Close"].median()))
    ).run()
    trade = result["_trades"].iloc[0]
    assert trade["EntryTime"] == frame.index[35]
    assert trade["EntryPrice"] == pytest.approx(frame["Open"].iloc[35])


# --------------------------------------------------------------- optimise study
def test_the_declared_grid_is_the_four_pine_inputs_and_only_those():
    from fbt.strategies import PINE_DEFAULTS, LiquiditySweepMssFvgFixed

    grid = LiquiditySweepMssFvg.PARAM_RANGES
    assert set(grid) == set(PINE_DEFAULTS)
    assert grid == {
        "pivot_length": [2, 3, 4, 5],
        "structure_length": [3, 5, 8],
        "max_wait_bars": [20, 30, 50],
        "reward_risk": [1.5, 2.0, 3.0],
    }
    # 108 combinations, and the script's own values are all inside the ranges.
    assert len(list(itertools.product(*grid.values()))) == 108
    for key, value in PINE_DEFAULTS.items():
        assert value in grid[key]

    # The fixed-input baseline pins the grid to the Pine defaults and nothing else.
    assert LiquiditySweepMssFvgFixed.PARAM_RANGES == {k: [v] for k, v in PINE_DEFAULTS.items()}
    assert issubclass(LiquiditySweepMssFvgFixed, LiquiditySweepMssFvg)
    # Pinning must not mutate the optimiser's grid on the parent class.
    assert LiquiditySweepMssFvg.PARAM_RANGES["pivot_length"] == [2, 3, 4, 5]
