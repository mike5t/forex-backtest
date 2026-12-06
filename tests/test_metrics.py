"""Metric definitions: drawdown, annualisation guards, degradation medians."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from fbt import metrics as m


def test_drawdown_series_and_equity_metrics():
    index = pd.date_range("2024-01-01", periods=100, freq="D")
    equity = pd.Series(np.linspace(10_000, 12_000, 100), index=index)
    equity.iloc[40:50] = np.linspace(12_000, 9_000, 10)  # a drawdown
    mdd = m.drawdown_series(equity).min()
    assert mdd < -0.2

    metrics = m.equity_metrics(equity, timeframe="D1", initial_cash=10_000)
    assert metrics["return_pct"] == pytest.approx(20.0)
    assert metrics["max_drawdown_pct"] == pytest.approx(mdd * 100)
    assert metrics["annualized_return_pct"] == pytest.approx(
        ((1.2) ** (365.25 / 99) - 1) * 100
    )


def test_annualisation_is_not_reported_for_a_few_days():
    # A 3-day window of +10% annualises to a nonsense number; it must be NaN.
    index = pd.date_range("2024-01-01", periods=4, freq="D")
    equity = pd.Series([10_000, 10_300, 10_600, 11_000], index=index)
    metrics = m.equity_metrics(equity, timeframe="D1", initial_cash=10_000)
    assert math.isnan(metrics["annualized_return_pct"])
    assert metrics["return_pct"] == pytest.approx(10.0)


def test_annualized_series_uses_each_window_span():
    table = pd.DataFrame(
        {
            "is_return_pct": [4.0, 4.0],
            "oos_return_pct": [2.0, -2.0],
            "train_start": pd.to_datetime(["2024-01-01", "2024-02-01"]),
            "train_end": pd.to_datetime(["2024-01-29", "2024-02-29"]),
            "val_start": pd.to_datetime(["2024-01-29", "2024-02-29"]),
            "val_end": pd.to_datetime(["2024-02-05", "2024-03-07"]),
        }
    )
    is_ann = m._annualized_series(table, "is_return_pct", "train_start", "train_end")
    oos_ann = m._annualized_series(table, "oos_return_pct", "val_start", "val_end")
    # (1.04)^(365.25/28) - 1, and (1.02)^(365.25/7) - 1
    assert is_ann.iloc[0] == pytest.approx(((1.04) ** (365.25 / 28) - 1) * 100)
    assert oos_ann.iloc[0] == pytest.approx(((1.02) ** (365.25 / 7) - 1) * 100)
    assert oos_ann.iloc[1] < 0


def test_degradation_prefers_medians_and_reports_both():
    table = pd.DataFrame(
        {
            "is_return_pct": [1.0, 1.0, 1.0, 1.0, 50.0],
            "oos_return_pct": [-1.0, -1.0, -1.0, -1.0, 40.0],
            "train_start": pd.to_datetime(["2024-01-01"] * 5),
            "train_end": pd.to_datetime(["2024-01-29"] * 5),
            "val_start": pd.to_datetime(["2024-01-29"] * 5),
            "val_end": pd.to_datetime(["2024-02-05"] * 5),
            "is_sharpe": [1.0] * 5,
            "oos_sharpe": [-1.0] * 5,
            "is_profit_factor": [2.0] * 5,
            "oos_profit_factor": [0.5] * 5,
        }
    )
    deg = m.degradation(table)
    assert deg["windows_compared"] == 5
    assert deg["return_efficiency"] == pytest.approx(
        deg["oos_annualized_return_pct_median"] / deg["is_annualized_return_pct_median"]
    )
    # The single 50% in-sample week drags the mean far above the median.
    assert deg["is_annualized_return_pct_mean"] > deg["is_annualized_return_pct_median"]
    assert deg["oos_positive_window_share_pct"] == pytest.approx(20.0)


def test_stitched_curve_compounds_window_growth():
    index1 = pd.date_range("2024-01-01", periods=3, freq="D")
    index2 = pd.date_range("2024-01-04", periods=3, freq="D")
    piece1 = pd.Series([10_000, 10_500, 11_000], index=index1)
    piece2 = pd.Series([11_000, 10_450, 9_900], index=index2)
    curve = m.stitched_curve([piece1, piece2], initial_cash=10_000)
    assert curve.iloc[0] == pytest.approx(10_000)
    assert curve.iloc[-1] == pytest.approx(9_900)
    assert curve.index.is_monotonic_increasing


def test_profit_factor_and_win_rate():
    trades = pd.DataFrame(
        {"PnL": [10.0, -5.0, 20.0, -10.0], "ReturnPct": [0.01, -0.005, 0.02, -0.01]}
    )
    metrics = m.trade_metrics(trades)
    assert metrics["trades"] == 4
    assert metrics["win_rate_pct"] == pytest.approx(50.0)
    assert metrics["profit_factor"] == pytest.approx(30 / 15)
