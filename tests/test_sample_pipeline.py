"""End-to-end check on the committed synthetic sample.

These tests are the "clone it and run it" contract: they use only files in the
repository, need no credentials and no licensed market data, and they run the whole
path - export CSV -> validated M1 frame -> segment-aware resampling -> walk-forward
with an optimiser -> aggregate statistics.

They assert that the machinery works. They deliberately do not assert anything about
performance, because the sample is synthetic and its numbers are meaningless.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import ClassVar

import pandas as pd

from fbt import data as d
from fbt.costs import Costs
from fbt.strategies import EmaAtrCross
from fbt.walkforward import WalkForwardConfig, run_walkforward


def test_sample_files_are_committed_and_load():
    path = d.data_path("GBPUSD", d.SAMPLE_DIR)
    assert path.exists()
    assert path.name.endswith(".csv.gz")

    frame = d.load_m1(path, pair="GBPUSD")
    assert len(frame) > 10_000
    assert list(frame.columns) == list(d.OHLC)
    assert frame.index.is_monotonic_increasing
    # The generator writes no Saturday or Sunday rows, like the real exports.
    assert not (frame.index.day_of_week >= 5).any()
    # Validation passed on load, so OHLC is internally consistent by construction.
    assert (frame["High"] >= frame[["Open", "Close"]].max(axis=1)).all()
    assert (frame["Low"] <= frame[["Open", "Close"]].min(axis=1)).all()


def test_sample_resamples_without_bridging_weekends():
    frame, report = d.load_pair(
        "GBPUSD", "M15", directory=d.SAMPLE_DIR, with_report=True
    )
    assert report.source_bars == len(d.load_m1(d.data_path("GBPUSD", d.SAMPLE_DIR)))
    assert len(frame) > 1_000
    # One trading segment per week, so no bucket can span Friday close -> Monday open.
    assert report.segments > 1
    assert (frame.index.day_of_week < 5).all()
    assert frame.index.is_monotonic_increasing
    assert report.dropped_partial == 0  # the generator starts and ends on full days


def test_resolve_data_dir_prefers_an_explicit_path(tmp_path):
    assert d.resolve_data_dir(tmp_path) == tmp_path


def test_generator_is_deterministic():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from make_sample_data import generate_pair

    start = pd.Timestamp("2015-01-05").date()
    first = generate_pair("GBPUSD", start=start, days=2, seed=1234)
    second = generate_pair("GBPUSD", start=start, days=2, seed=1234)
    assert first == second
    assert len(first) == 2 * 1440
    # Different seeds must give different prices, or the sample is not a sample.
    assert generate_pair("GBPUSD", start=start, days=1, seed=99) != first[:1440]


class _SmallGrid(EmaAtrCross):
    """The toy strategy with a two-combination grid, so this test stays fast."""

    PARAM_RANGES: ClassVar[dict[str, list]] = {
        "fast": [8, 20],
        "atr_mult": [2.0, 3.0],
    }


def test_walk_forward_runs_end_to_end_on_the_sample():
    frame = d.load_pair("GBPUSD", "M15", directory=d.SAMPLE_DIR)
    config = WalkForwardConfig(
        pair="GBPUSD",
        timeframe="M15",
        train="21D",
        validate="7D",
        step="7D",
        warmup="2D",
        costs=Costs.for_pair("GBPUSD", slippage_pips=0.2, commission_per_lot=7.0),
        progress=False,
    )
    result = run_walkforward(frame, _SmallGrid, config)

    assert len(result.windows) >= 2
    assert result.aggregate["trades"] > 0
    # The optimiser must have picked a value from the declared grid, never invented one.
    chosen = {w.params["fast"] for w in result.windows}
    assert chosen <= {8, 20}
    # Every window reports in-sample and out-of-sample statistics.
    for window in result.windows:
        assert window.is_metrics
        assert window.oos_metrics
    # Degradation is defined for a fitted grid with positive in-sample returns, or is
    # explicitly None with a reason; it must never be a silently wrong positive ratio.
    assert "return_efficiency" in result.degradation
