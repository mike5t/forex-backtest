"""A Pine-shaped strategy interface on top of ``backtesting.py``.

Pine evaluates a script once per bar and lets the broker hold orders.  This harness
keeps that shape:

* ``init()`` runs once; compute every indicator there and wrap it in ``self.I(...)``
  so the values are arrays, not recomputed per bar.
* ``next_bar()`` runs once per bar; read indicators with ``self.ind[-1]`` (the just
  closed bar, like Pine's current bar) and place or cancel orders through the helpers.
* Market orders decided on a bar's close fill at the next bar's open, which is Pine's
  default ``process_orders_on_close = false`` behaviour.

Order-type mapping (see ``docs/PINE-TRANSLATION.md`` for the full table):

======================================  ===========================================
Pine                                    Here
======================================  ===========================================
``strategy.entry(long=True)``           ``self.entry_long()``
``strategy.entry(stop=…)``              ``self.entry_long(stop=…)``
``strategy.entry(limit=…)``             ``self.entry_long(limit=…)``
``strategy.exit(stop=…)``               ``sl=`` on the entry, or ``self.exit_long(stop=…)``
``strategy.exit(limit=…)``              ``tp=`` on the entry, or ``self.exit_long(limit=…)``
``strategy.exit(trail_points=…)``       ``trail_pips=`` on the entry
``strategy.close()``                    ``self.close_position()``
``strategy.close(qty_percent=… )``      ``self.close_position(qty_percent=… )``
``strategy.cancel_all()``               ``self.cancel_all()``
``strategy.pyramiding``                 ``pyramiding = n`` class attribute
``time(timeframe, session)``            ``self.in_session("08:00", "16:00")``
======================================  ===========================================

Position sizing uses :class:`fbt.costs.Costs`: either a fixed lot size or a fixed
percentage of equity risked against the protective stop.  Pine's ``qty`` argument is
expressed in lots here, because that is what the captain trades.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar, Sequence

import numpy as np
import pandas as pd
from backtesting import Strategy as _BtStrategy

from . import indicators as ta
from .costs import Costs
import sys

from .data import PairSpec, Session, pair_spec


class PineStrategy(_BtStrategy):
    """Base class for translated Pine strategies.

    Subclasses declare:

    ``pair``
        Symbol name, used for pip size and contract size.
    ``costs``
        A :class:`fbt.costs.Costs`.  The runner replaces this with the run's costs.
    ``pyramiding``
        Extra entries allowed while a position is open.  Pine's default is 0.
    ``PARAM_RANGES``
        ``{name: range/list}`` of values the walk-forward optimiser may try.
    ``OPTIMIZE_METRIC``
        ``backtesting.py`` statistic to maximise (default ``"Sharpe Ratio"``).
    """

    pair: ClassVar[str] = "GBPUSD"
    costs: ClassVar[Costs] = Costs(spread_pips=0.6)
    pyramiding: ClassVar[int] = 0
    PARAM_RANGES: ClassVar[dict[str, Sequence[Any]]] = {}
    OPTIMIZE_METRIC: ClassVar[str] = "Sharpe Ratio"

    #: Set by :meth:`configure`; not part of the optimiser's parameter space.
    timeframe: ClassVar[str] = "M15"

    #: No entries are allowed before this bar.  The walk-forward runner sets it to the
    #: start of the block being measured, so warmup bars prime the indicators without
    #: producing trades that would blur the in-sample/out-of-sample boundary.
    trading_start: ClassVar[pd.Timestamp | None] = None

    def __init__(self, broker, data, params):
        super().__init__(broker, data, params)
        self._trail_pips: float | None = None
        self._pending_trail: float | None = None

    # ------------------------------------------------------------------ setup
    @classmethod
    def configure(
        cls,
        *,
        pair: str | None = None,
        costs: Costs | None = None,
        timeframe: str | None = None,
        trading_start: pd.Timestamp | str | None = None,
    ) -> type["PineStrategy"]:
        """Return a subclass carrying this run's pair/costs without mutating ``cls``.

        Optimisation mutates class-level parameters in ``backtesting.py``, so each
        window and each pair gets its own subclass.  Sharing one class across runs
        would leak optimised parameters into the next window.
        """
        attrs: dict[str, Any] = {}
        if pair is not None:
            attrs["pair"] = pair.upper()
        if costs is not None:
            attrs["costs"] = costs
        if timeframe is not None:
            attrs["timeframe"] = timeframe
        if trading_start is not None:
            attrs["trading_start"] = pd.Timestamp(trading_start)
        attrs["__module__"] = cls.__module__
        if not attrs:
            return cls
        suffix = "_".join(
            str(value).replace(".", "").replace(" ", "").replace(":", "")
            for value in (
                attrs.get("pair"),
                attrs.get("timeframe"),
                id(attrs.get("costs")),
                str(attrs.get("trading_start")).replace("-", "").replace(" ", "_"),
            )
            if value is not None
        )
        name = f"{cls.__name__}__{suffix}"
        attrs["__qualname__"] = name
        variant = type(name, (cls,), attrs)
        # Register the variant under its own module so that pickling in
        # Backtest.optimize's worker pool can resolve it (and so that parallel runs
        # cannot share one class's optimised parameters).
        module = sys.modules[cls.__module__]
        setattr(module, name, variant)
        return variant

    @property
    def spec(self) -> PairSpec:
        return pair_spec(self.pair)

    @property
    def pip(self) -> float:
        return self.spec.pip

    def pips(self, count: float) -> float:
        """Convert a pip distance to a price distance."""
        return count * self.pip

    @property
    def now(self) -> pd.Timestamp:
        """Timestamp of the current (just closed) bar."""
        return self.data.index[-1]

    # ------------------------------------------------------- Pine-like helpers
    def sma(self, source, length: int) -> np.ndarray:
        return self.I(ta.sma, source, length)

    def ema(self, source, length: int) -> np.ndarray:
        return self.I(ta.ema, source, length)

    def rma(self, source, length: int) -> np.ndarray:
        return self.I(ta.rma, source, length)

    def wma(self, source, length: int) -> np.ndarray:
        return self.I(ta.wma, source, length)

    def rsi(self, source, length: int) -> np.ndarray:
        return self.I(ta.rsi, source, length)

    def atr(self, length: int) -> np.ndarray:
        return self.I(ta.atr, self.data.High, self.data.Low, self.data.Close, length)

    def stdev(self, source, length: int) -> np.ndarray:
        return self.I(ta.stdev, source, length)

    def highest(self, source, length: int) -> np.ndarray:
        return self.I(ta.highest, source, length)

    def lowest(self, source, length: int) -> np.ndarray:
        return self.I(ta.lowest, source, length)

    def crossover(self, a, b) -> np.ndarray:
        return self.I(ta.crossover, a, b)

    def crossunder(self, a, b) -> np.ndarray:
        return self.I(ta.crossunder, a, b)

    def in_session(self, start: str, end: str, *, days: tuple[int, ...] | None = None) -> bool:
        """Pine's ``time(timeframe, session)``: is the current bar inside the window?

        The window is expressed in the data's own clock (broker server time); see
        :class:`fbt.data.Session` for why timezone conversion is not guessed.
        """
        session = Session(start=start, end=end, days=days)
        return bool(session.mask(pd.DatetimeIndex([self.data.index[-1]]))[0])

    # ---------------------------------------------------------------- entries
    def entry_long(
        self,
        *,
        lots: float | None = None,
        units: int | None = None,
        stop: float | None = None,
        limit: float | None = None,
        sl: float | None = None,
        tp: float | None = None,
        trail_pips: float | None = None,
        tag: str = "",
    ):
        """Open a long, optionally with bracket and trailing exits.

        ``stop``/``limit`` are entry order prices (Pine ``strategy.entry``); ``sl``
        and ``tp`` are protective exit prices (Pine ``strategy.exit``).  Omit
        ``lots``/``units`` to use the run's sizing model.
        """
        size = self._size_units(lots=lots, units=units, stop_price=sl)
        if not size:
            return None
        if not self._entry_allowed(is_long=True):
            return None
        order = self.buy(
            size=size, stop=stop, limit=limit, sl=sl, tp=tp, tag=tag or None
        )
        if trail_pips is not None:
            self._pending_trail = float(trail_pips)
        return order

    def entry_short(
        self,
        *,
        lots: float | None = None,
        units: int | None = None,
        stop: float | None = None,
        limit: float | None = None,
        sl: float | None = None,
        tp: float | None = None,
        trail_pips: float | None = None,
        tag: str = "",
    ):
        """Open a short, optionally with bracket and trailing exits."""
        size = self._size_units(lots=lots, units=units, stop_price=sl)
        if not size:
            return None
        if not self._entry_allowed(is_long=False):
            return None
        order = self.sell(
            size=size, stop=stop, limit=limit, sl=sl, tp=tp, tag=tag or None
        )
        if trail_pips is not None:
            self._pending_trail = float(trail_pips)
        return order

    def _entry_allowed(self, *, is_long: bool) -> bool:
        """Pine's ``pyramiding``: extra entries beyond the first are opt-in.

        Opening in the opposite direction is a reversal, which Pine allows when
        ``pyramiding = 0``; the broker closes the existing trade first.
        """
        if self.trading_start is not None and self.now < self.trading_start:
            return False
        if self.position.size == 0:
            return True
        if self.position.is_long != is_long:
            return True
        return len(self.trades) < 1 + self.pyramiding

    def _size_units(
        self, *, lots: float | None, units: int | None, stop_price: float | None
    ) -> int:
        if units is not None:
            return int(units)
        if lots is not None:
            return int(lots * self.spec.contract_size)
        price = float(self.data.Close[-1])
        stop_distance = abs(price - stop_price) if stop_price is not None else None
        return self.costs.position_units(
            self.spec,
            price=price,
            equity=float(self.equity),
            stop_distance=stop_distance,
        )

    # ------------------------------------------------------------------ exits
    def exit_long(
        self,
        *,
        stop: float | None = None,
        limit: float | None = None,
        trail_pips: float | None = None,
        qty_percent: float = 100.0,
    ):
        """Pine's ``strategy.exit`` for longs: set/replace the protective orders."""
        if not self.position or not self.position.is_long:
            return None
        for trade in list(self.trades):
            if not trade.is_long:
                continue
            if stop is not None:
                trade.sl = stop
            if limit is not None:
                trade.tp = limit
            if qty_percent < 100:
                trade.close(portion=qty_percent / 100.0)
        if trail_pips is not None:
            self._trail_pips = float(trail_pips)

    def exit_short(
        self,
        *,
        stop: float | None = None,
        limit: float | None = None,
        trail_pips: float | None = None,
        qty_percent: float = 100.0,
    ):
        """Pine's ``strategy.exit`` for shorts."""
        if not self.position or self.position.is_long:
            return None
        for trade in list(self.trades):
            if trade.is_long:
                continue
            if stop is not None:
                trade.sl = stop
            if limit is not None:
                trade.tp = limit
            if qty_percent < 100:
                trade.close(portion=qty_percent / 100.0)
        if trail_pips is not None:
            self._trail_pips = float(trail_pips)

    def set_trailing_stop(self, pips: float | None) -> None:
        """Trail every open trade by ``pips`` (Pine ``trail_points``/``trail_offset``)."""
        self._trail_pips = pips

    def close_position(self, qty_percent: float = 100.0):
        """Pine's ``strategy.close``/``strategy.close_all``."""
        if not self.position:
            return None
        if qty_percent >= 100:
            self.position.close()
            self._trail_pips = None
            self._pending_trail = None
            return None
        for trade in list(self.trades):
            trade.close(portion=qty_percent / 100.0)
        return None

    def cancel_all(self) -> None:
        """Pine's ``strategy.cancel_all``: drop every unfilled order."""
        for order in list(self.orders):
            order.cancel()

    # ----------------------------------------------------------------- engine
    def next(self) -> None:
        """Framework hook: apply pending trailing exits, then run the user's bar code."""
        self._activate_pending_trail()
        self._update_trailing_stops()
        self.next_bar()

    def next_bar(self) -> None:  # pragma: no cover - abstract
        raise NotImplementedError(
            "Translated strategies implement next_bar(self); see "
            "docs/PINE-TRANSLATION.md"
        )

    def _activate_pending_trail(self) -> None:
        if self._pending_trail is not None and self.position:
            self._trail_pips = self._pending_trail
            self._pending_trail = None
        if not self.position:
            self._pending_trail = None

    def _update_trailing_stops(self) -> None:
        if self._trail_pips is None or not self.position:
            return
        distance = self._trail_pips * self.pip
        if distance <= 0:
            return
        close = float(self.data.Close[-1])
        for trade in list(self.trades):
            entry_bar = int(trade.entry_bar)
            if trade.is_long:
                best = float(np.nanmax(self.data.High[entry_bar:]))
                candidate = best - distance
                if candidate >= close:
                    continue
                if trade.sl is None or candidate > trade.sl:
                    trade.sl = candidate
            else:
                best = float(np.nanmin(self.data.Low[entry_bar:]))
                candidate = best + distance
                if candidate <= close:
                    continue
                if trade.sl is None or candidate < trade.sl:
                    trade.sl = candidate

    # --------------------------------------------------------------- reporting
    def indicator_frame(self) -> pd.DataFrame:
        """The computed indicators as a frame, for the notebook's sanity plots."""
        columns = {}
        for indicator in getattr(self, "_indicators", []):
            columns[indicator.name or f"ind_{len(columns)}"] = pd.Series(
                indicator, index=self.data.index
            )
        return pd.DataFrame(columns)


__all__ = ["PineStrategy"]
