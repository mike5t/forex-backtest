"""Liquidity Sweep -> Market Structure Shift -> Fair Value Gap retest.

The Pine source is recorded verbatim in
``strategies/pine/liquidity-sweep-mss-fvg.pine`` and this module is a line-by-line
translation of its trading logic (the display-only sections were never transcribed by
the exporter).  The pieces, in the order Pine evaluates them on each confirmed bar:

1. **Liquidity references.** ``ta.pivothigh(high, L, L)`` / ``ta.pivotlow(low, L, L)``
   confirm a swing ``L`` bars after it happens; the newest confirmed value is kept as
   the reference.  A sweep is a bar whose high trades above the reference and closes
   back below it (mirror for lows).
2. **Market structure shift (MSS).** After the sweep, a close beyond the lowest low of
   the previous ``structureLength`` bars (excluding the current one) confirms the
   shift and cancels any opposing setup.
3. **Fair value gap (FVG).** Bearish when ``high < low[2] and close < open`` with zone
   ``[high, low[2]]``; bullish is the mirror.  Only the first same-direction gap inside
   the timeout is kept.
4. **Invalidation and timeout.** A setup dies when price trades beyond the sweep
   extreme (``high > sweepHigh`` / ``low < sweepLow``) or when more than
   ``maxWaitBars`` bars have passed since the sweep - checked before anything else on
   that bar, so a bar that kills a setup can also start a new one.
5. **Entry.** A later bar that trades into the zone and closes back out of it in the
   setup direction, with the close also beyond the open.  Entry at that bar's close,
   stop at the sweep extreme (never the zone edge), target ``rewardRisk`` x the
   entry-to-stop distance.

Faithfulness notes, and what still differs
==========================================
Reproduced exactly:

* ``process_orders_on_close = true`` - the harness supports it now
  (``Costs(trade_on_close=True)``): the market order fills at the signal bar's close
  and the bracket is first evaluated on the following bar, so the entry bar's own
  high and low cannot trigger the stop or target.  Pine does the same.
* ``barstate.isconfirmed`` - ``next_bar`` runs once per closed bar, so every bar is
  confirmed and nothing repaints.
* Pivot confirmation timing - ``ta.pivothigh`` returns ``high[L]`` at bar
  ``index + L``.  The arrays here carry the value on the *confirmation* bar, exactly
  like Pine, so the state machine never sees a swing before it was knowable.
* ``pyramiding = 0`` with ``strategy.position_size == 0`` as the entry gate, the
  ``Both``/``Long only``/``Short only`` filter, and the same-bar ambiguity guard
  (neither side is taken when both fire on one bar).
* ``strategy.commission.percent`` - ``Costs(commission_pct=...)`` charges the same
  fraction of the filled order's value on each fill.

Still different, with the direction of the bias:

* **Both the stop and the target inside one bar.** ``backtesting.py`` resolves that
  as stop-first on both sides.  Pine's broker emulator also assumes the worst case,
  but it is an assumption in both engines: any difference understates the result.
* **Pivot ties.** A pivot requires the candidate to be *strictly* higher (lower) than
  every bar on both sides, so a plateau of equal highs/lows produces no pivot.
  TradingView does not document its tie rule; skipping a tied pivot only delays the
  liquidity reference, which can shift a sweep by a bar or two.  Direction unknown,
  magnitude small on tick-indexed FX.
* **Slippage on take-profit fills.** The harness charges slippage on every fill;
  Pine charges it on market and stop fills, not passive limits.  This makes the
  harness slightly worse than Pine by construction.
* **No swap/financing, no variable spread, no partial fills** in either engine.
* **End of a walk-forward block.** ``finalize_trades`` closes whatever is open on the
  last bar of each measured block; Pine would leave it open into the next block.
* **Account currency.** Pine's default is the instrument's quote currency, so
  ``initial_capital = 1_000_000`` is 1,000,000 USD on GBPUSD and 1,000,000 JPY on
  USDJPY.  The harness reads ``initial_cash`` the same way.

Parameters are the Pine inputs with the Pine defaults.  ``PARAM_RANGES`` declares the
four-input grid a walk-forward optimiser may search, and ``PINE_DEFAULTS`` records the
values the script was written with.  :class:`LiquiditySweepMssFvgFixed` pins the grid
to those defaults, which is the fixed-input baseline: with one value per input there
is nothing to fit and the in-sample/out-of-sample gap measures period-to-period
stability rather than overfitting.
"""

from __future__ import annotations

from typing import ClassVar

import numpy as np
import pandas as pd

from ..strategy import PineStrategy


# --------------------------------------------------------------------- indicators
def _confirmed_pivot_high(high, left: int, right: int) -> np.ndarray:
    """``ta.pivothigh(high, left, right)``: the pivot value on its confirmation bar.

    At bar ``t`` the candidate is ``high[t - right]``.  It is a pivot when it is
    strictly greater than the ``left`` bars before it and the ``right`` bars after it.
    Returned on bar ``t`` (not on the pivot bar), which is when Pine first knows it.
    """
    values = pd.Series(np.asarray(high, dtype=float))
    candidate = values.shift(right)
    before = values.rolling(left, min_periods=left).max().shift(right + 1)
    after = values.rolling(right, min_periods=right).max()
    return candidate.where((candidate > before) & (candidate > after)).to_numpy()


def _confirmed_pivot_low(low, left: int, right: int) -> np.ndarray:
    """``ta.pivotlow(low, left, right)``: mirror of :func:`_confirmed_pivot_high`."""
    values = pd.Series(np.asarray(low, dtype=float))
    candidate = values.shift(right)
    before = values.rolling(left, min_periods=left).min().shift(right + 1)
    after = values.rolling(right, min_periods=right).min()
    return candidate.where((candidate < before) & (candidate < after)).to_numpy()


def _prior_lowest(low, length: int) -> np.ndarray:
    """``ta.lowest(low[1], length)``: lowest low of the previous ``length`` bars."""
    values = pd.Series(np.asarray(low, dtype=float))
    return values.shift(1).rolling(length, min_periods=length).min().to_numpy()


def _prior_highest(high, length: int) -> np.ndarray:
    """``ta.highest(high[1], length)``: highest high of the previous ``length`` bars."""
    values = pd.Series(np.asarray(high, dtype=float))
    return values.shift(1).rolling(length, min_periods=length).max().to_numpy()


#: ``trade_direction`` values, spelled as in the Pine input options.
DIRECTIONS = ("Both", "Long only", "Short only")


#: The Pine inputs exactly as written.  Named so the fixed-input baseline can be re-run
#: on the same windows as an optimised run instead of being quoted from an older study.
PINE_DEFAULTS: dict = {
    "pivot_length": 3,
    "structure_length": 5,
    "max_wait_bars": 30,
    "reward_risk": 2.0,
}


class LiquiditySweepMssFvg(PineStrategy):
    """Sweep a swing, wait for a structure shift, then trade the first FVG retest."""

    # ---- Pine inputs, with the Pine defaults. ----
    pivot_length: int = 3
    structure_length: int = 5
    max_wait_bars: int = 30
    reward_risk: float = 2.0
    trade_direction: str = "Both"

    #: The designed grid for the tuning study: 4 x 3 x 3 x 3 = 108 combinations.
    #: These are the four inputs of the Pine script and nothing else - no parameter
    #: was added, and the ranges are the ones the fixed-input study nominated as
    #: worth testing (see ``docs/LIQUIDITY-SWEEP.md`` section 7).
    PARAM_RANGES: ClassVar[dict[str, list]] = {
        "pivot_length": [2, 3, 4, 5],
        "structure_length": [3, 5, 8],
        "max_wait_bars": [20, 30, 50],
        "reward_risk": [1.5, 2.0, 3.0],
    }

    OPTIMIZE_METRIC = "Sharpe Ratio"

    def init(self) -> None:
        if self.trade_direction not in DIRECTIONS:
            raise ValueError(
                f"trade_direction must be one of {DIRECTIONS}, got {self.trade_direction!r}"
            )
        high, low = self.data.High, self.data.Low
        self.pivot_high = self.I(
            _confirmed_pivot_high, high, self.pivot_length, self.pivot_length,
            name="pivot high",
        )
        self.pivot_low = self.I(
            _confirmed_pivot_low, low, self.pivot_length, self.pivot_length,
            name="pivot low",
        )
        self.recent_structure_low = self.I(
            _prior_lowest, low, self.structure_length, name="structure low"
        )
        self.recent_structure_high = self.I(
            _prior_highest, high, self.structure_length, name="structure high"
        )

        # Liquidity references (Pine's ``var float latestSwingHigh``).
        self._latest_swing_high: float | None = None
        self._latest_swing_low: float | None = None

        # Setup state machine: 0 idle, 1 swept, 2 structure shift, 3 FVG waiting.
        self._short_state = 0
        self._long_state = 0
        self._short_sweep_bar = -1
        self._long_sweep_bar = -1
        self._short_zone_bar = -1
        self._long_zone_bar = -1
        self._short_sweep_high = 0.0
        self._long_sweep_low = 0.0
        self._short_zone_low = 0.0
        self._short_zone_high = 0.0
        self._long_zone_low = 0.0
        self._long_zone_high = 0.0

        self._diag: dict[str, float] = {}

    # ------------------------------------------------------------------ helpers
    def _count(self, key: str, amount: float = 1.0) -> None:
        self._diag[key] = self._diag.get(key, 0.0) + amount

    def _clear_short(self, reason: str) -> None:
        """Drop the short setup, counting why (Pine resets six variables each time)."""
        if self._short_state != 0:
            self._count(f"setup_{reason}_short")
        self._short_state = 0
        self._short_sweep_bar = -1
        self._short_zone_bar = -1
        self._short_sweep_high = 0.0
        self._short_zone_low = 0.0
        self._short_zone_high = 0.0

    def _clear_long(self, reason: str) -> None:
        """Drop the long setup, counting why."""
        if self._long_state != 0:
            self._count(f"setup_{reason}_long")
        self._long_state = 0
        self._long_sweep_bar = -1
        self._long_zone_bar = -1
        self._long_sweep_low = 0.0
        self._long_zone_low = 0.0
        self._long_zone_high = 0.0

    def diagnostics(self) -> dict[str, float]:
        """Setup funnel for the run that just finished (see the report's funnel table)."""
        return dict(sorted(self._diag.items()))

    # --------------------------------------------------------------------- bar
    def next_bar(self) -> None:
        if len(self.data) < 3:  # need low[2] / high[2] for the FVG test
            return

        index = len(self.data) - 1
        high = float(self.data.High[-1])
        low = float(self.data.Low[-1])
        close = float(self.data.Close[-1])
        current_open = float(self.data.Open[-1])

        # --- Confirmed swing levels: updated before the state machine, as in Pine. ---
        pivot_high = self.pivot_high[-1]
        pivot_low = self.pivot_low[-1]
        if not np.isnan(pivot_high):
            self._latest_swing_high = float(pivot_high)
        if not np.isnan(pivot_low):
            self._latest_swing_low = float(pivot_low)

        structure_low = self.recent_structure_low[-1]
        structure_high = self.recent_structure_high[-1]

        # --- Expire or invalidate existing setups (before any new sweep). ---
        if self._short_state != 0:
            if index - self._short_sweep_bar > self.max_wait_bars:
                self._clear_short("expired")
            elif high > self._short_sweep_high:
                self._clear_short("invalidated")
        if self._long_state != 0:
            if index - self._long_sweep_bar > self.max_wait_bars:
                self._clear_long("expired")
            elif low < self._long_sweep_low:
                self._clear_long("invalidated")

        # --- 1. Liquidity sweep of the latest confirmed swing, closing back inside. ---
        short_allowed = self.trade_direction != "Long only"
        long_allowed = self.trade_direction != "Short only"
        swing_high = self._latest_swing_high
        swing_low = self._latest_swing_low
        bearish_sweep = (
            swing_high is not None and high > swing_high and close < swing_high
        )
        bullish_sweep = swing_low is not None and low < swing_low and close > swing_low
        if self._short_state == 0 and bearish_sweep and short_allowed:
            self._short_state = 1
            self._short_sweep_bar = index
            self._short_sweep_high = high
            self._count("sweeps_short")
        if self._long_state == 0 and bullish_sweep and long_allowed:
            self._long_state = 1
            self._long_sweep_bar = index
            self._long_sweep_low = low
            self._count("sweeps_long")

        # --- 2. Market structure shift, cancelling the opposing setup. ---
        if (
            self._short_state == 1
            and index > self._short_sweep_bar
            and not np.isnan(structure_low)
            and close < structure_low
        ):
            self._short_state = 2
            self._count("structure_shifts_short")
            self._clear_long("cancelled_by_opposing")
        if (
            self._long_state == 1
            and index > self._long_sweep_bar
            and not np.isnan(structure_high)
            and close > structure_high
        ):
            self._long_state = 2
            self._count("structure_shifts_long")
            self._clear_short("cancelled_by_opposing")

        # --- 3. First same-direction fair value gap after the shift. ---
        bearish_fvg = high < float(self.data.Low[-3]) and close < current_open
        bullish_fvg = low > float(self.data.High[-3]) and close > current_open
        if (
            self._short_state == 2
            and index - self._short_sweep_bar <= self.max_wait_bars
            and bearish_fvg
        ):
            self._short_state = 3
            self._short_zone_bar = index
            self._short_zone_low = high            # Pine: shortZoneLow  := high
            self._short_zone_high = float(self.data.Low[-3])  # Pine: shortZoneHigh := low[2]
            self._count("fvg_short")
            self._clear_long("cancelled_by_opposing")
        if (
            self._long_state == 2
            and index - self._long_sweep_bar <= self.max_wait_bars
            and bullish_fvg
        ):
            self._long_state = 3
            self._long_zone_bar = index
            self._long_zone_low = float(self.data.High[-3])   # Pine: longZoneLow  := high[2]
            self._long_zone_high = low                        # Pine: longZoneHigh := low
            self._count("fvg_long")
            self._clear_short("cancelled_by_opposing")

        # --- 4. Signal when a later bar retests the zone and closes back out. ---
        short_signal = (
            self._short_state == 3
            and index > self._short_zone_bar
            and high >= self._short_zone_low
            and low <= self._short_zone_high
            and close < self._short_zone_low
            and close < current_open
        )
        long_signal = (
            self._long_state == 3
            and index > self._long_zone_bar
            and low <= self._long_zone_high
            and high >= self._long_zone_low
            and close > self._long_zone_high
            and close > current_open
        )
        short_stop = self._short_sweep_high
        long_stop = self._long_sweep_low
        if short_signal:
            self._count("signals_short")
            self._clear_short("signalled")
        if long_signal:
            self._count("signals_long")
            self._clear_long("signalled")

        # --- 5. Entries: one position at a time, no ambiguity taken. ---
        flat_and_unambiguous = self.position.size == 0 and not (
            short_signal and long_signal
        )
        if short_signal and long_signal:
            self._count("ambiguous_signal_bars")
            return
        if not flat_and_unambiguous:
            if short_signal or long_signal:
                self._count("signals_while_in_position")
            return

        if short_signal and short_allowed and short_stop > close:
            target = close - (short_stop - close) * self.reward_risk
            self._place(self.entry_short, "short", sl=short_stop, tp=target)
        if long_signal and long_allowed and long_stop < close:
            target = close + (close - long_stop) * self.reward_risk
            self._place(self.entry_long, "long", sl=long_stop, tp=target)

    def _place(self, entry, side: str, *, sl: float, tp: float) -> None:
        """Place a bracketed entry and count what happened to it."""
        if self.trading_start is not None and self.now < self.trading_start:
            self._count(f"entries_blocked_by_warmup_{side}")
            return
        order = entry(sl=sl, tp=tp, tag="Sell" if side == "short" else "Buy")
        if order is None:
            self._count(f"entries_rejected_by_broker_{side}")
        else:
            self._count(f"entries_{side}")


class LiquiditySweepMssFvgFixed(LiquiditySweepMssFvg):
    """The script as written: one value per input, so the optimiser has nothing to fit.

    This is the baseline an optimised run is compared against.  It is a separate class
    rather than a flag so the two runs can share one walk-forward implementation and
    therefore one window geometry, one cost model and one sizing rule.
    """

    PARAM_RANGES: ClassVar[dict[str, list]] = {k: [v] for k, v in PINE_DEFAULTS.items()}


__all__ = ["PINE_DEFAULTS", "LiquiditySweepMssFvg", "LiquiditySweepMssFvgFixed"]
