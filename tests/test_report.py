"""Reporting artefacts and the mechanical verdict."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from fbt.costs import Costs
from fbt.data import pair_spec
from fbt.report import parameter_choices, render_markdown, verdict, write_report
from fbt.walkforward import (
    WalkForwardConfig,
    WalkForwardResult,
    Window,
    WindowResult,
)


def _result(oos_return: float = 2.0, efficiency_is: float = 2.0) -> WalkForwardResult:
    window = Window(
        index=0,
        train_start=pd.Timestamp("2024-01-01"),
        train_end=pd.Timestamp("2024-01-29"),
        val_start=pd.Timestamp("2024-01-29"),
        val_end=pd.Timestamp("2024-02-05"),
        train_bars=1000,
        val_bars=250,
    )
    equity = pd.Series(
        [10_000, 10_000 * (1 + oos_return / 200), 10_000 * (1 + oos_return / 100)],
        index=pd.DatetimeIndex(
            ["2024-01-29 00:00", "2024-02-01 00:00", "2024-02-05 00:00"]
        ),
    )
    trades = pd.DataFrame(
        {
            "EntryTime": [pd.Timestamp("2024-01-30")],
            "ExitTime": [pd.Timestamp("2024-02-01")],
            "PnL": [500.0],
            "ReturnPct": [0.05],
            "Size": [10_000],
            "EntryPrice": [1.25],
            "ExitPrice": [1.26],
        }
    )
    row = {
        "window": 0,
        "train_start": window.train_start,
        "train_end": window.train_end,
        "val_start": window.val_start,
        "val_end": window.val_end,
        "train_bars": 1000,
        "val_bars": 250,
        "partial": False,
        "is_return_pct": efficiency_is,
        "is_annualized_return_pct": efficiency_is * 10,
        "is_sharpe": 3.0,
        "is_max_drawdown_pct": -1.0,
        "is_profit_factor": 2.5,
        "is_trades": 10,
        "oos_return_pct": oos_return,
        "oos_annualized_return_pct": oos_return * 10,
        "oos_sharpe": 1.0,
        "oos_max_drawdown_pct": -2.0,
        "oos_win_rate_pct": 60.0,
        "oos_profit_factor": 1.8,
        "oos_trades": 5,
        "params": "fast=12, slow=50",
        "start_cash": 10_000,
        "end_cash": 10_000 * (1 + oos_return / 100),
        "error": None,
    }
    result = WalkForwardResult(
        config=WalkForwardConfig(pair="GBPUSD", timeframe="M15"),
        strategy_name="TestStrategy",
        windows=[
            WindowResult(
                window=window,
                params={"fast": 12, "slow": 50},
                is_metrics={"return_pct": efficiency_is, "trades": 10},
                oos_metrics={"return_pct": oos_return, "trades": 5},
                equity=equity,
                trades=trades,
                start_cash=10_000,
                end_cash=float(equity.iloc[-1]),
            )
        ],
        table=pd.DataFrame([row]),
        curve=equity,
        trades=trades,
        aggregate={
            "return_pct": oos_return,
            "annualized_return_pct": oos_return * 10,
            "max_drawdown_pct": -2.0,
            "sharpe": 1.0,
            "sortino": 1.5,
            "calmar": 5.0,
            "trades": 5,
            "win_rate_pct": 60.0,
            "profit_factor": 1.8,
            "avg_trade_pct": 5.0,
            "expectancy": 500.0,
        },
        degradation={
            "windows_compared": 1,
            "is_annualized_return_pct_mean": efficiency_is * 10,
            "oos_annualized_return_pct_mean": oos_return * 10,
            "annualized_return_degradation_pp": (efficiency_is - oos_return) * 10,
            "return_efficiency": oos_return / efficiency_is,
            "is_sharpe_mean": 3.0,
            "oos_sharpe_mean": 1.0,
            "sharpe_degradation": 2.0,
            "is_profit_factor_mean": 2.5,
            "oos_profit_factor_mean": 1.8,
            "oos_positive_window_share_pct": 100.0,
            "is_positive_window_share_pct": 100.0,
        },
        costs=Costs(spread_pips=0.6).describe(pair_spec("GBPUSD")),
        spec=pair_spec("GBPUSD"),
        resample={"out_bars": 250, "segments": 2},
    )
    return result


def test_write_report_creates_every_artefact(tmp_path):
    result = _result()
    paths = write_report(result, tmp_path, title="Test report")
    for key in ("windows_csv", "trades_csv", "equity_csv", "params_csv",
                "summary_json", "summary_md", "plot"):
        assert paths[key].exists(), key
    assert paths["plot"].stat().st_size > 10_000

    summary = json.loads(paths["summary_json"].read_text())
    assert summary["strategy"] == "TestStrategy"
    assert summary["verdict"]["survives"] is True
    assert "Test report" in paths["summary_md"].read_text()


def test_verdict_fails_a_losing_strategy():
    result = _result(oos_return=-3.0, efficiency_is=10.0)
    call = verdict(result)
    assert call["survives"] is False
    assert "does NOT survive" in call["statement"].lower() or "Does NOT survive" in call["statement"]


def test_verdict_fails_pure_overfit():
    # In-sample is wonderful, out-of-sample is flat: efficiency collapses.
    result = _result(oos_return=0.05, efficiency_is=20.0)
    assert verdict(result)["survives"] is False


def test_parameter_choices_counts_selections():
    result = _result()
    choices = parameter_choices(result)
    assert set(choices["parameter"]) == {"fast", "slow"}
    assert choices["count"].sum() == 2


def test_markdown_contains_the_key_numbers():
    text = render_markdown(_result(), title="Test report")
    assert "Verdict" in text
    assert "Out-of-sample aggregate" in text
    assert "overfitting check" in text.lower()
    assert "windows.csv" in text
