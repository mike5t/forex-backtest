"""The Pine-shaped entry/exit helpers, exercised on a deterministic frame."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from backtesting import Backtest

from fbt import indicators as ta
from fbt.costs import Costs
from fbt.data import pair_spec
from fbt.strategy import PineStrategy


def _frame(periods: int = 400, start: str = "2024-01-01") -> pd.DataFrame:
    index = pd.date_range(start, periods=periods, freq="15min")
    trend = np.linspace(1.25, 1.35, periods)
    noise = np.sin(np.arange(periods) / 7.0) * 0.002
    close = trend + noise
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 0.0008,
            "Low": close - 0.0008,
            "Close": close,
            "Volume": 0.0,
        },
        index=index,
    )


def _run(strategy_cls, frame, **kwargs):
    costs = Costs(lots=0.1, spread_pips=0.6)
    config = costs.backtest_kwargs(pair_spec("GBPUSD"), float(frame["Close"].median()))
    config.update(kwargs)
    return Backtest(frame, strategy_cls, **config).run()


def test_entry_with_stop_creates_a_bracketed_trade():
    class OneTrade(PineStrategy):
        def init(self) -> None:
            pass

        def next_bar(self) -> None:
            if len(self.data) == 5 and not self.position:
                price = float(self.data.Close[-1])
                self.entry_long(sl=price - 0.002, tp=price + 0.02)

    frame = _frame()
    cls = OneTrade.configure(
        pair="GBPUSD", costs=Costs(spread_pips=0.6, lots=0.1), timeframe="M15"
    )
    result = _run(cls, frame)
    trades = result["_trades"]
    assert len(trades) == 1
    trade = trades.iloc[0]
    assert trade["Size"] == pytest.approx(10_000)
    # The take profit is placed from the signal bar's close; the fill happens on the
    # next bar's open, so the exit price is the take-profit price itself.
    expected_tp = float(frame["Close"].iloc[4]) + 0.02
    assert trade["ExitPrice"] == pytest.approx(expected_tp, abs=1e-9)


def test_fixed_risk_sizing_requires_a_stop_at_entry():
    class NoStop(PineStrategy):
        def init(self) -> None:
            pass

        def next_bar(self) -> None:
            if len(self.data) == 5:
                self.entry_long()

    cls = NoStop.configure(
        pair="GBPUSD",
        costs=Costs(spread_pips=0.6, sizing="fixed_risk"),
        timeframe="M15",
    )
    with pytest.raises(ValueError, match="stop_distance"):
        _run(cls, _frame())


def test_trailing_stop_moves_and_closes_the_trade():
    class Trail(PineStrategy):
        def init(self) -> None:
            pass

        def next_bar(self) -> None:
            if len(self.data) == 5 and not self.position:
                price = float(self.data.Close[-1])
                self.entry_long(sl=price - 0.01, trail_pips=5)

    cls = Trail.configure(pair="GBPUSD", costs=Costs(spread_pips=0.6, lots=0.1), timeframe="M15")
    result = _run(cls, _frame())
    trades = result["_trades"]
    assert len(trades) == 1
    # The trend rises, so the trailing stop must have exited well above the original
    # stop and above the entry at some point.
    trade = trades.iloc[0]
    assert trade["ExitPrice"] > trade["EntryPrice"] - 0.01


def test_trading_start_blocks_early_entries():
    class Always(PineStrategy):
        def init(self) -> None:
            pass

        def next_bar(self) -> None:
            if not self.position:
                price = float(self.data.Close[-1])
                self.entry_long(sl=price - 0.005)

    frame = _frame()
    start = frame.index[100]
    cls = Always.configure(
        pair="GBPUSD", costs=Costs(spread_pips=0.6, lots=0.1), timeframe="M15", trading_start=start
    )
    result = _run(cls, frame)
    trades = result["_trades"]
    assert len(trades) > 0
    assert (trades["EntryTime"] >= start).all()


def test_pyramiding_zero_allows_reversal_but_not_add_on():
    class Flip(PineStrategy):
        def init(self) -> None:
            pass

        def next_bar(self) -> None:
            price = float(self.data.Close[-1])
            if len(self.data) == 10:
                self.entry_long(sl=price - 0.01)
            elif len(self.data) == 20:
                self.entry_long(sl=price - 0.01)  # same direction: blocked
            elif len(self.data) == 30:
                self.entry_short(sl=price + 0.01)  # reversal: allowed

    cls = Flip.configure(pair="GBPUSD", costs=Costs(spread_pips=0.6, lots=0.1), timeframe="M15")
    result = _run(cls, _frame())
    trades = result["_trades"]
    assert len(trades) == 2
    assert trades.iloc[0]["Size"] > 0 and trades.iloc[1]["Size"] < 0


def test_session_helper_uses_broker_clock():
    class Session(PineStrategy):
        def init(self) -> None:
            self.outside = 0

        def next_bar(self) -> None:
            if not self.in_session("08:00", "16:00"):
                self.outside += 1

    cls = Session.configure(pair="GBPUSD", costs=Costs(spread_pips=0.6, lots=0.1), timeframe="M15")
    frame = _frame(periods=96)  # 24 hours of M15 bars
    result = _run(cls, frame)
    # The framework starts on the second bar; count the expected outside bars.
    outside = [
        ts for ts in frame.index[1:] if not (8 <= ts.hour < 16)
    ]
    assert result._strategy.outside == len(outside) == 63


def test_indicator_helpers_use_pine_formulas():
    class Indicators(PineStrategy):
        def init(self) -> None:
            self.fast = self.ema(self.data.Close, 10)
            self.slow = self.sma(self.data.Close, 30)
            self.vol = self.atr(14)

        def next_bar(self) -> None:
            if np.isnan(self.fast[-1]) or np.isnan(self.slow[-1]):
                return

    cls = Indicators.configure(
        pair="GBPUSD", costs=Costs(spread_pips=0.6, lots=0.1), timeframe="M15"
    )
    frame = _frame()
    result = _run(cls, frame)
    strategy = result._strategy
    assert len(strategy._indicators) == 3
    close = pd.Series(frame["Close"].to_numpy())
    assert strategy.fast[-1] == pytest.approx(ta.ema(close, 10).iloc[-1])
    assert strategy.slow[-1] == pytest.approx(ta.sma(close, 30).iloc[-1])
    assert strategy.vol[-1] == pytest.approx(
        ta.atr(
            pd.Series(frame["High"].to_numpy()),
            pd.Series(frame["Low"].to_numpy()),
            close,
            14,
        ).iloc[-1]
    )
