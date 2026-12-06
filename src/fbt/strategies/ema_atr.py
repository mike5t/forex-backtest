"""EMA cross with an ATR stop - the worked example, not a recommendation.

Pine equivalent (this is the script the translation was checked against)::

    //@version=5
    strategy("EMA ATR cross", overlay=true, initial_capital=10000,
             currency=currency.USD, pyramiding=0, calc_on_every_tick=false)
    fast = input.int(20, "Fast EMA", minval=1)
    slow = input.int(50, "Slow EMA", minval=1)
    atrLen = input.int(14, "ATR length", minval=1)
    atrMult = input.float(2.0, "ATR stop multiple", step=0.1)
    allowShorts = input.bool(true, "Allow shorts")

    fastEma = ta.ema(close, fast)
    slowEma = ta.ema(close, slow)
    atr = ta.atr(atrLen)

    longCross = ta.crossover(fastEma, slowEma)
    shortCross = ta.crossunder(fastEma, slowEma)

    if longCross
        strategy.entry("Long", strategy.long)
        strategy.exit("Long exit", "Long", stop=close - atrMult * atr)
    if shortCross
        strategy.entry("Short", strategy.short)
        strategy.exit("Short exit", "Short", stop=close + atrMult * atr)

Why this strategy: it is simple, directional, and has no built-in bias that would
make a positive result look like skill.  It is here to exercise the pipeline, and the
proof run is expected to report whatever it reports, including a negative result.
"""

from __future__ import annotations

from typing import ClassVar

import numpy as np

from .. import indicators as ta
from ..strategy import PineStrategy


class EmaAtrCross(PineStrategy):
    """Long/short EMA crossover, stopped out at a multiple of ATR."""

    # Parameters (declared as class attributes so backtesting.py can optimise them).
    fast: int = 20
    slow: int = 50
    atr_mult: float = 2.0
    allow_shorts: bool = True

    #: Fixed, not optimised: the stop length is part of the strategy definition.
    atr_length: int = 14

    #: Declared ranges the walk-forward optimiser may search.  Keep them small; the
    #: point of walk-forward is honest out-of-sample testing, not a parameter safari.
    PARAM_RANGES: ClassVar[dict[str, list]] = {
        "fast": [8, 12, 16, 20, 26],
        "slow": [40, 50, 65, 80, 100],
        "atr_mult": [1.5, 2.0, 2.5, 3.0],
    }

    OPTIMIZE_METRIC = "Sharpe Ratio"

    def init(self) -> None:
        close = self.data.Close
        self.ema_fast = self.I(ta.ema, close, self.fast, name="EMA(fast)")
        self.ema_slow = self.I(ta.ema, close, self.slow, name="EMA(slow)")
        self.atr = self.I(
            ta.atr, self.data.High, self.data.Low, close, self.atr_length, name="ATR"
        )

    def next_bar(self) -> None:
        fast_now, fast_prev = self.ema_fast[-1], self.ema_fast[-2]
        slow_now, slow_prev = self.ema_slow[-1], self.ema_slow[-2]
        atr = self.atr[-1]
        if np.isnan([fast_now, slow_now, atr]).any() or atr <= 0:
            return

        crossed_up = fast_prev <= slow_prev and fast_now > slow_now
        crossed_down = fast_prev >= slow_prev and fast_now < slow_now
        price = float(self.data.Close[-1])
        stop_distance = self.atr_mult * atr

        if crossed_up:
            # Pine's strategy.entry in the opposite direction is a reversal; the
            # broker closes the short and opens the long on the same next-bar fill.
            self.entry_long(sl=price - stop_distance, tag="long")
        elif crossed_down:
            if self.allow_shorts:
                self.entry_short(sl=price + stop_distance, tag="short")
            elif self.position.is_long:
                self.close_position()


__all__ = ["EmaAtrCross"]
