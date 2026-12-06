"""Cost and sizing behaviour."""

from __future__ import annotations

import pickle

import pytest

from fbt.costs import Costs, LotCommission
from fbt.data import pair_spec

GBP = pair_spec("GBPUSD")
JPY = pair_spec("USDJPY")


def test_round_trip_cost_is_spread_plus_slippage_on_both_fills():
    costs = Costs(spread_pips=0.6, slippage_pips=0.2)
    assert costs.round_trip_cost_pips == pytest.approx(1.0)


def test_spread_fraction_matches_backtesting_once_per_trade_semantics():
    # backtesting.py charges the spread parameter on entry only, so the parameter
    # must carry the whole round-trip cost.
    costs = Costs(spread_pips=1.0, slippage_pips=0.0)
    fraction = costs.spread_fraction(GBP, 1.25)
    assert fraction == pytest.approx(0.0001 / 1.25)


def test_commission_is_charged_per_lot_and_per_side():
    costs = Costs(spread_pips=0.6, commission_per_lot=7.0)
    fn = costs.commission_fn(GBP, 1.25)
    assert fn(100_000, 1.25) == pytest.approx(3.5)
    assert fn(-50_000, 1.25) == pytest.approx(1.75)
    assert fn(0, 1.25) == 0


def test_commission_converted_to_quote_currency_for_usdjpy():
    costs = Costs(spread_pips=0.6, commission_per_lot=7.0, commission_currency="USD")
    fn = costs.commission_fn(JPY, 110.0)
    assert fn(100_000, 110.0) == pytest.approx(3.5 * 110.0)


def test_commission_callable_survives_pickling():
    costs = Costs(spread_pips=0.6)
    fn = costs.commission_fn(GBP, 1.25)
    restored = pickle.loads(pickle.dumps(fn))
    assert isinstance(restored, LotCommission)
    assert restored(100_000, 1.25) == pytest.approx(fn(100_000, 1.25))


def test_fixed_lot_sizing():
    costs = Costs(lots=0.25, spread_pips=0.6)
    assert costs.position_units(GBP, price=1.25, equity=10_000) == 25_000


def test_fixed_risk_sizing_uses_the_stop_distance():
    costs = Costs(spread_pips=0.6, sizing="fixed_risk", risk_pct=0.01)
    # 1% of 10,000 = 100 USD risk; 20 pip stop = 0.0020 -> 50,000 units
    units = costs.position_units(GBP, price=1.25, equity=10_000, stop_distance=0.0020)
    assert units == 50_000


def test_fixed_risk_requires_a_stop():
    costs = Costs(spread_pips=0.6, sizing="fixed_risk")
    with pytest.raises(ValueError, match="stop_distance"):
        costs.position_units(GBP, price=1.25, equity=10_000)


def test_unaffordable_lot_size_is_skipped_not_shrunk():
    # 100 lots need 12.5M of notional at 1.25, but 10k x 30 leverage only supports
    # 240k units. The trade is skipped rather than silently turned into 2.4 lots.
    costs = Costs(lots=100.0, spread_pips=0.6, leverage=30)
    assert costs.position_units(GBP, price=1.25, equity=10_000) == 0


def test_affordable_lot_size_is_kept_exactly():
    costs = Costs(lots=0.1, spread_pips=0.6, leverage=30)
    assert costs.position_units(GBP, price=1.25, equity=10_000) == 10_000


def test_backtest_kwargs_wire_the_broker():
    costs = Costs(spread_pips=0.6, leverage=30)
    kwargs = costs.backtest_kwargs(GBP, 1.25)
    assert kwargs["margin"] == pytest.approx(1 / 30)
    assert kwargs["trade_on_close"] is False
    assert kwargs["exclusive_orders"] is True
    assert kwargs["finalize_trades"] is True
    assert callable(kwargs["commission"])


def test_invalid_costs_are_rejected():
    with pytest.raises(ValueError):
        Costs(spread_pips=-1)
    with pytest.raises(ValueError):
        Costs(spread_pips=0.6, sizing="fixed_risk", risk_pct=1.5)


def test_percent_commission_matches_pine_commission_percent():
    # Pine: commission_type = strategy.commission.percent, commission_value = 0.01
    # means 0.01% of the filled order's value on every fill.
    costs = Costs(spread_pips=0.6, commission_pct=0.0001)
    fn = costs.commission_fn(GBP, 1.25)
    assert fn(100_000, 1.25) == pytest.approx(12.5)
    assert fn(-50_000, 1.30) == pytest.approx(6.5)


def test_percent_commission_overrides_the_per_lot_commission():
    costs = Costs(spread_pips=0.6, commission_per_lot=7.0, commission_pct=0.0001)
    fn = costs.commission_fn(GBP, 1.25)
    assert fn(100_000, 1.25) == pytest.approx(12.5)  # not 3.5


def test_percent_commission_callable_survives_pickling():
    costs = Costs(spread_pips=0.6, commission_pct=0.0001)
    fn = costs.commission_fn(GBP, 1.25)
    restored = pickle.loads(pickle.dumps(fn))
    assert restored(100_000, 1.25) == pytest.approx(fn(100_000, 1.25))


def test_trade_on_close_is_wired_to_the_broker():
    costs = Costs(spread_pips=0.6, trade_on_close=True)
    assert costs.backtest_kwargs(GBP, 1.25)["trade_on_close"] is True
    assert costs.describe(GBP)["trade_on_close"] is True


def test_negative_percent_commission_is_rejected():
    with pytest.raises(ValueError):
        Costs(spread_pips=0.6, commission_pct=-0.0001)
