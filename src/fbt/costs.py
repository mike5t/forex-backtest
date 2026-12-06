"""Costs and position sizing.

The point of this module is to make a scalping result believable.  A backtest with
zero costs will always look profitable on M1 data, so the harness requires the caller
to state the spread, commission and slippage they actually pay and refuses to hide
them in a default that flatters the strategy.

How the numbers reach ``backtesting.py``
----------------------------------------
``backtesting.Backtest`` takes a relative ``spread`` and a ``commission`` (fraction,
tuple or callable).  Its broker adds the spread to the *entry* price and closes trades
at the raw price, so one trade pays the spread parameter roughly once, not twice.
A market-order round trip really pays the quoted spread once plus slippage on each
fill, so the parameter is set to::

    spread_fraction = (spread_pips + 2 * slippage_pips) * pip / reference_price

Commission is a callable so that it can be charged in lots rather than as a fraction:
it is called on both the entry and the exit order by the broker, which is exactly the
round-turn behaviour we want.

Known approximations, all on the conservative side
--------------------------------------------------
* The spread is charged at entry only.  Exits at stop-loss/take-profit therefore pay
  no spread; limit entries pay it even though a passive limit need not.  The net
  round-trip cost is right for market entries and market exits.
* Slippage is applied to every fill, including take-profit limits, which rarely slip.
* Pyramiding pays the round-trip spread on every add-on order.  The harness defaults
  to ``exclusive_orders=True`` (one position at a time), so this only matters when a
  translated strategy explicitly allows pyramiding.
* The account currency is assumed to be the pair's quote currency.  P&L for USDJPY
  is therefore in JPY; percentage returns and all risk statistics are unaffected.

Two options exist purely so that a Pine translation can be faithful rather than
convenient:

``commission_pct``
    Pine's ``strategy.commission.percent`` charges a fraction of the order's *value at
    the fill price* on every fill.  ``commission_per_lot`` cannot express that (it is
    a fixed amount per lot), so ``commission_pct`` charges ``abs(size) * price * pct``
    per side through :class:`PercentCommission`.  When set it replaces the per-lot
    commission.
``trade_on_close``
    Pine's ``process_orders_on_close = true`` fills a market order at the close of the
    bar that produced the signal.  ``backtesting.py``'s ``trade_on_close=True`` does
    the same (fill at the signal bar's close, exit brackets first evaluated on the
    next bar), so this is a real reproduction rather than an approximation.  It stays
    off by default because Pine's own default is off.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from .data import PairSpec, pair_spec

Sizing = Literal["fixed_lots", "fixed_risk"]


class LotCommission:
    """Picklable commission callable for ``backtesting.Backtest``.

    A closure would be simpler, but ``Backtest.optimize`` sends the commission to
    worker processes, so it has to survive pickling.  Plain floats only.
    """

    def __init__(self, contract_size: int, per_side_per_lot: float) -> None:
        self.contract_size = float(contract_size)
        self.per_side_per_lot = float(per_side_per_lot)

    def __call__(self, size: float, price: float) -> float:
        return abs(size) / self.contract_size * self.per_side_per_lot

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"LotCommission(contract_size={self.contract_size:g}, "
            f"per_side_per_lot={self.per_side_per_lot:g})"
        )


class PercentCommission:
    """Picklable commission callable for Pine's ``strategy.commission.percent``.

    Charges ``per_side`` (a fraction, so 0.0001 is 0.01%) of the order's value at the
    price the broker fills it, on every fill.  The broker passes the raw fill price,
    which is what Pine uses too.
    """

    def __init__(self, per_side: float) -> None:
        self.per_side = float(per_side)

    def __call__(self, size: float, price: float) -> float:
        return abs(size) * price * self.per_side

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"PercentCommission(per_side={self.per_side:g})"


@dataclass(frozen=True)
class Costs:
    """Spread, commission, slippage and the sizing rule for one run.

    Parameters
    ----------
    spread_pips:
        The quoted bid-ask spread in pips, e.g. ``0.6`` for 0.6 pips on GBPUSD.
        This is the *full* spread, not the half spread.
    slippage_pips:
        Adverse slippage per fill, in pips.  Charged on entry and exit.
    commission_per_lot:
        Round-turn commission for one standard lot, in ``commission_currency``.
        IC Markets Raw accounts are about 7 USD per lot round turn; a standard
        account has the commission inside a wider spread, so pass 0 there.
    commission_currency:
        Currency of ``commission_per_lot``.  Converted to the pair's quote currency
        at the reference price when they differ.
    commission_pct:
        Per-side commission as a fraction of the filled order's value (Pine's
        ``strategy.commission.percent``).  Overrides ``commission_per_lot`` when set.
    trade_on_close:
        Fill market orders at the signal bar's close instead of the next bar's open
        (Pine's ``process_orders_on_close = true``).
    leverage:
        Maximum leverage offered by the broker, used to cap position size.  If the
        requested size would need more margin than this, it is reduced instead of
        rejected silently.
    sizing:
        ``fixed_lots`` trades a constant lot size; ``fixed_risk`` sizes each trade so
        that a stop-out loses ``risk_pct`` of current equity (requires a stop price).
        Either way, an order the broker's leverage cannot margin is skipped, not
        silently shrunk: a fixed lot size that quietly becomes 0.02 lots would make
        the recorded results a different strategy than the one being tested.
    lots:
        Lot size for ``fixed_lots``.
    risk_pct:
        Fraction of equity to risk per trade for ``fixed_risk`` (0.005 = 0.5%).
    initial_cash:
        Starting account equity, in the pair's quote currency.
    """

    spread_pips: float
    slippage_pips: float = 0.2
    commission_per_lot: float = 7.0
    commission_currency: str = "USD"
    leverage: float = 30.0
    sizing: Sizing = "fixed_lots"
    lots: float = 0.10
    risk_pct: float = 0.005
    initial_cash: float = 10_000.0
    commission_pct: float | None = None
    trade_on_close: bool = False

    def __post_init__(self) -> None:
        if self.spread_pips < 0 or self.slippage_pips < 0:
            raise ValueError("spread and slippage cannot be negative")
        if self.commission_per_lot < 0:
            raise ValueError("commission cannot be negative")
        if self.commission_pct is not None and self.commission_pct < 0:
            raise ValueError("commission_pct cannot be negative")
        if self.leverage <= 0:
            raise ValueError("leverage must be positive")
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if self.sizing not in ("fixed_lots", "fixed_risk"):
            raise ValueError("sizing must be 'fixed_lots' or 'fixed_risk'")
        if self.sizing == "fixed_lots" and self.lots <= 0:
            raise ValueError("lots must be positive for fixed_lots sizing")
        if self.sizing == "fixed_risk" and not 0 < self.risk_pct < 1:
            raise ValueError("risk_pct must be a fraction between 0 and 1")

    # ------------------------------------------------------------------ helpers
    @classmethod
    def for_pair(
        cls,
        pair: str,
        *,
        spread_pips: float | None = None,
        **kwargs,
    ) -> Costs:
        """Costs using the pair's typical spread unless one is given."""
        spec = pair_spec(pair)
        if spread_pips is None:
            spread_pips = spec.typical_spread_pips
        return cls(spread_pips=spread_pips, **kwargs)

    def with_(self, **changes) -> Costs:
        return replace(self, **changes)

    @property
    def round_trip_cost_pips(self) -> float:
        """Spread plus slippage paid on both fills, in pips."""
        return self.spread_pips + 2 * self.slippage_pips

    def spread_fraction(self, spec: PairSpec, reference_price: float) -> float:
        """The relative ``spread`` parameter for ``backtesting.Backtest``."""
        if reference_price <= 0:
            raise ValueError("reference_price must be positive")
        return self.round_trip_cost_pips * spec.pip / reference_price

    def commission_per_side(self, spec: PairSpec, reference_price: float) -> float:
        """Commission for one lot on one side, in the pair's quote currency."""
        per_lot = self.commission_per_lot / 2
        if self.commission_currency.upper() != spec.quote_currency.upper():
            # The only conversion the exports support: USD <-> quote currency.
            per_lot *= reference_price
        return per_lot

    def commission_fn(
        self, spec: PairSpec, reference_price: float
    ) -> Callable[[float, float], float]:
        """Picklable commission callable in quote currency."""
        if self.commission_pct is not None:
            return PercentCommission(self.commission_pct)
        return LotCommission(
            contract_size=spec.contract_size,
            per_side_per_lot=self.commission_per_side(spec, reference_price),
        )

    def backtest_kwargs(self, spec: PairSpec, reference_price: float) -> dict:
        """Keyword arguments for :class:`backtesting.Backtest`.

        ``trade_on_close=False`` matches Pine's default: a market order decided on a
        bar's close is filled at the next bar's open.  Set ``Costs.trade_on_close``
        to reproduce a Pine script that declares ``process_orders_on_close = true``.
        """
        return {
            "cash": self.initial_cash,
            "spread": self.spread_fraction(spec, reference_price),
            "commission": self.commission_fn(spec, reference_price),
            "margin": 1.0 / self.leverage,
            "trade_on_close": bool(self.trade_on_close),
            "exclusive_orders": True,
            "finalize_trades": True,
        }

    # Sizing is purely a function of equity and the stop, so it lives with costs:
    # "can this account afford this trade at this broker" is a cost question.
    def position_units(
        self,
        spec: PairSpec,
        *,
        price: float,
        equity: float,
        stop_distance: float | None = None,
    ) -> int:
        """Number of units (base currency) to trade, or 0 if the broker cannot margin it.

        For ``fixed_risk`` sizing ``stop_distance`` is the absolute price distance
        from entry to the protective stop; a missing or zero stop raises rather than
        guessing a size, because a risk model without a stop is not a risk model.

        The stop distance is measured from the signal bar's close to the stop price.
        The fill happens at the next bar's open, so a gap changes the realised risk
        slightly; sizing off the signal bar is what Pine does too.

        Returning 0 means "no trade": the leverage in ``leverage`` is the broker's
        cap, and a position above it would be rejected by the broker in real life.
        Down-sizing it silently would change the strategy under test, and after the
        account has shrunk that silent down-sizing is exactly what makes fixed-lot
        percentage returns explode.
        """
        if price <= 0 or equity <= 0:
            return 0
        if self.sizing == "fixed_lots":
            units = self.lots * spec.contract_size
        else:
            if stop_distance is None or stop_distance <= 0:
                raise ValueError(
                    "fixed_risk sizing needs a positive stop_distance; "
                    "pass the stop price to the entry helper"
                )
            risk_amount = equity * self.risk_pct
            units = risk_amount / stop_distance
        max_units = equity * self.leverage / price
        if units > max_units:
            return 0
        return int(units)

    def describe(self, spec: PairSpec) -> dict[str, object]:
        """Plain-language cost summary for reports and notebooks."""
        return {
            "pair": spec.name,
            "spread_pips": self.spread_pips,
            "slippage_pips": self.slippage_pips,
            "round_trip_cost_pips": round(self.round_trip_cost_pips, 4),
            "commission_per_lot_round_turn": self.commission_per_lot,
            "commission_pct_per_side": self.commission_pct,
            "commission_currency": self.commission_currency,
            "trade_on_close": self.trade_on_close,
            "leverage": self.leverage,
            "sizing": self.sizing,
            "lots": self.lots if self.sizing == "fixed_lots" else None,
            "risk_pct": self.risk_pct if self.sizing == "fixed_risk" else None,
            "account_currency": spec.quote_currency,
            "initial_cash": self.initial_cash,
        }


__all__ = ["Costs", "LotCommission", "PercentCommission", "Sizing"]
