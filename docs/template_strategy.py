"""Template for translating a Pine Script strategy - copy this file and edit it.

Pine source this template mirrors (replace it with your own script)::

    //@version=5
    strategy("Template", overlay=true, initial_capital=10000,
             default_qty_type=strategy.fixed, default_qty_value=0.1,
             pyramiding=0, calc_on_every_tick=false)

    length   = input.int(20, "Length", minval=1)
    mult     = input.float(2.0, "ATR multiple", step=0.1)
    useLong  = input.bool(true, "Trade longs")
    useShort = input.bool(false, "Trade shorts")
    sess     = input.session("0800-1600", "Session")

    mid  = ta.ema(close, length)
    atr  = ta.atr(14)
    inSess = not na(time(timeframe.period, sess))

    if inSess and ta.crossover(close, mid)
        strategy.entry("Long", strategy.long)
        strategy.exit("Long exit", "Long", stop=close - mult * atr)

    if inSess and ta.crossunder(close, mid)
        strategy.entry("Short", strategy.short)
        strategy.exit("Short exit", "Short", stop=close + mult * atr)

Translation rules used below:

* ``input.*`` -> class attributes; optimiser ranges -> ``PARAM_RANGES``.
* ``ta.*`` -> ``fbt.indicators`` in ``init`` via ``self.I`` (computed once).
* the per-bar ``if`` block -> ``next_bar``.
* ``strategy.entry`` -> ``entry_long`` / ``entry_short``.
* ``strategy.exit(stop=...)`` -> the ``sl=`` argument on the entry.
* ``time(timeframe, session)`` -> ``self.in_session(start, end)``.
* market orders fill at the next bar's open, Pine's default.

Copy to ``src/fbt/strategies/<name>.py``, rename the class, add it to
``src/fbt/strategies/__init__.py``, and record any disclosed approximation in the
module docstring. See ``docs/PINE-TRANSLATION.md`` for the full mapping.
"""

from __future__ import annotations

from typing import ClassVar

import numpy as np

from .. import indicators as ta
from ..strategy import PineStrategy


class TemplateStrategy(PineStrategy):
    """EMA pull-back entry with an ATR stop, long only by default."""

    # ---- Parameters (Pine inputs). Declared on the class for backtesting.py. ----
    length: int = 20
    atr_mult: float = 2.0
    use_long: bool = True
    use_short: bool = False
    session_start: str = "08:00"
    session_end: str = "16:00"

    #: Only parameters listed here are optimised on each training block.
    PARAM_RANGES: ClassVar[dict[str, list]] = {
        "length": [10, 20, 30, 40],
        "atr_mult": [1.5, 2.0, 2.5, 3.0],
    }

    #: backtesting.py statistic the optimiser maximises. "Sharpe Ratio" is scale-free,
    #: which matters because training and validation blocks differ in length.
    OPTIMIZE_METRIC = "Sharpe Ratio"

    def init(self) -> None:
        """Indicators, computed once, exactly like Pine's series evaluation."""
        close = self.data.Close
        self.mid = self.I(ta.ema, close, self.length, name="EMA(mid)")
        self.atr = self.I(
            ta.atr, self.data.High, self.data.Low, close, 14, name="ATR(14)"
        )

        # Optional: an alert log. Pine's alertcondition() is a TradingView
        # notification; this records the same condition per bar instead.
        self.signals: list[tuple[object, str]] = []

    def next_bar(self) -> None:
        """Per-bar logic: Pine's global scope, one call per closed bar."""
        mid = self.mid[-1]
        atr = self.atr[-1]
        if np.isnan(mid) or np.isnan(atr) or atr <= 0:
            return

        close = float(self.data.Close[-1])
        previous_close = float(self.data.Close[-2])
        # Pine: ta.crossover(close, mid) / ta.crossunder(close, mid)
        crossed_up = previous_close <= self.mid[-2] and close > mid
        crossed_down = previous_close >= self.mid[-2] and close < mid

        # Pine's time(timeframe.period, session) filter.
        if not self.in_session(self.session_start, self.session_end):
            return

        if crossed_up:
            self.signals.append((self.now, "long_signal"))
            if self.use_long:
                # Bracket: entry at next open, stop at a multiple of ATR.
                self.entry_long(sl=close - self.atr_mult * atr, tag="Long")
        elif crossed_down:
            self.signals.append((self.now, "short_signal"))
            if self.use_short:
                self.entry_short(sl=close + self.atr_mult * atr, tag="Short")
            elif self.position.is_long:
                # Pine's strategy.close("Long") when shorts are disabled.
                self.close_position()

        # Example of a Pine trailing exit (strategy.exit(trail_points/offset)):
        #   self.set_trailing_stop(self.atr_mult * 10)


__all__ = ["TemplateStrategy"]
