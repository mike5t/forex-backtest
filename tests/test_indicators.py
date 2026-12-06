"""Indicator formulas, checked against hand-computed Pine values."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fbt import indicators as ta


def test_ema_matches_recursion_with_first_value_seed():
    source = pd.Series([1, 2, 3, 4, 5], dtype=float)
    # alpha = 2/(3+1) = 0.5
    expected = [1.0, 1.5, 2.25, 3.125, 4.0625]
    assert ta.ema(source, 3).tolist() == pytest.approx(expected)


def test_rma_seeds_with_sma_and_is_nan_before_length():
    source = pd.Series([1, 2, 3, 4, 5, 6], dtype=float)
    # seed at index 2 = mean(1,2,3) = 2; alpha = 1/3
    expected = [np.nan, np.nan, 2.0, 2.0 + (4 - 2.0) / 3, None, None]
    expected[4] = expected[3] + (5 - expected[3]) / 3
    expected[5] = expected[4] + (6 - expected[4]) / 3
    assert ta.rma(source, 3).tolist() == pytest.approx(expected, nan_ok=True)


def test_rma_differs_from_ewm_at_the_start():
    # pandas ewm seeds with the first value; Pine rma seeds with the SMA. The values
    # must differ early, otherwise the implementation is not the Pine one.
    source = pd.Series(np.arange(1, 30, dtype=float))
    pine = ta.rma(source, 10)
    pandas_ewm = source.ewm(alpha=1 / 10, adjust=False).mean()
    assert pine.iloc[9] != pytest.approx(pandas_ewm.iloc[9])


def test_sma_and_stdev():
    source = pd.Series([1, 2, 3, 4], dtype=float)
    assert ta.sma(source, 2).tolist() == pytest.approx([np.nan, 1.5, 2.5, 3.5], nan_ok=True)
    # population stdev of (1,2,3) = sqrt(2/3)
    assert ta.stdev(source, 3).iloc[2] == pytest.approx(np.sqrt(2 / 3))


def test_true_range_and_atr_handle_first_bar():
    high = pd.Series([2, 3, 4, 5], dtype=float)
    low = pd.Series([1, 2, 3, 4], dtype=float)
    close = pd.Series([1.5, 2.5, 3.5, 4.5], dtype=float)
    tr = ta.true_range(high, low, close)
    assert tr.tolist() == pytest.approx([1.0, 1.5, 1.5, 1.5])
    atr = ta.atr(high, low, close, 2)
    assert atr.iloc[1] == pytest.approx((1.0 + 1.5) / 2)
    assert atr.iloc[2] == pytest.approx(1.25 + (1.5 - 1.25) / 2)


def test_rsi_limits():
    rising = pd.Series(np.arange(1, 20, dtype=float))
    assert ta.rsi(rising, 5).iloc[-1] == pytest.approx(100.0)
    flat = pd.Series([5.0] * 20)
    assert np.isnan(ta.rsi(flat, 5).iloc[-1])  # 0/0 is na in Pine


def test_crossover_and_crossunder():
    a = pd.Series([1, 2, 3, 2, 1], dtype=float)
    b = pd.Series([2, 2, 2, 2, 2], dtype=float)
    assert ta.crossover(a, b).tolist() == [False, False, True, False, False]
    assert ta.crossunder(a, b).tolist() == [False, False, False, False, True]
    # scalar operand
    assert ta.crossover(a, 1.5).tolist() == [False, True, False, False, False]


def test_barssince():
    cond = pd.Series([False, True, False, False, True])
    assert ta.barssince(cond).tolist() == pytest.approx([np.nan, 0, 1, 2, 0], nan_ok=True)


def test_accepts_numpy_arrays_like_backtesting_data():
    # backtesting.py hands strategies numpy arrays, not pandas Series.
    source = np.arange(1, 11, dtype=float)
    assert ta.ema(source, 3).iloc[-1] == pytest.approx(ta.ema(pd.Series(source), 3).iloc[-1])


def test_invalid_length():
    with pytest.raises(ValueError):
        ta.sma(pd.Series([1.0, 2.0]), 0)
