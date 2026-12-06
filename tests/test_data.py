"""Tests for the loader and the segment-aware resampler.

The important properties are negative ones: no bar may be invented for a closed
period, and no bar may mix the two sides of a weekend.  Those are what a naive
``resample`` gets wrong, so they get explicit tests with a hand-built week.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fbt import data as d


def _m1(bars: dict[str, list[float]], start: str, freq: str = "1min") -> pd.DataFrame:
    """Build an M1 frame from an OHLC list, one row per timestamp."""
    index = pd.date_range(start, periods=len(bars["Open"]), freq=freq)
    return pd.DataFrame(bars, index=pd.DatetimeIndex(index, name="timestamp"))


def _flat(n: int, price: float = 1.0) -> dict[str, list[float]]:
    return {name: [price] * n for name in ("Open", "High", "Low", "Close")}


def test_weekend_gap_creates_no_bars():
    friday = _m1(_flat(60, 1.10), "2024-01-05 23:00")       # Fri 23:00-23:59
    monday = _m1(_flat(60, 1.11), "2024-01-08 00:00")       # Mon 00:00-00:59
    frame = pd.concat([friday, monday])

    out = d.resample(frame, "M15")
    assert not out.empty
    # No bucket may contain both sides of the weekend: the 15-minute bars are
    # either Friday's close or Monday's open.
    in_gap = (out.index > pd.Timestamp("2024-01-05 23:59")) & (
        out.index < pd.Timestamp("2024-01-08 00:00")
    )
    assert not in_gap.any()
    assert (out["Close"] == 1.11).sum() >= 1
    assert (out["Close"] == 1.10).sum() >= 1
    # The 23:00 bar is full; Monday's 00:00 bar is full too. Nothing partial appears.
    assert pd.Timestamp("2024-01-05 23:00") in out.index
    assert pd.Timestamp("2024-01-08 00:00") in out.index


def test_partial_bucket_at_session_edge_is_dropped():
    # Only 20 minutes of a 60-minute bucket: must not be reported as an H1 bar.
    frame = _m1(_flat(20, 1.2), "2024-01-09 10:00")
    out = d.resample(frame, "H1")
    assert out.empty


def test_internal_hole_keeps_bucket_but_does_not_invent_others():
    before = _m1(_flat(30, 1.3), "2024-01-09 10:00")
    after = _m1(_flat(30, 1.4), "2024-01-09 10:40")  # 10-minute hole at 10:30
    out = d.resample(pd.concat([before, after]), "H1")
    assert list(out.index) == [pd.Timestamp("2024-01-09 10:00")]
    bar = out.iloc[0]
    assert (bar["Open"], bar["Close"]) == (1.3, 1.4)


def test_ohlc_aggregation_is_correct():
    values = {
        "Open": [1.0, 1.05, 1.04, 1.02, 1.03],
        "High": [1.06, 1.07, 1.05, 1.06, 1.04],
        "Low": [0.99, 1.03, 1.01, 1.00, 1.01],
        "Close": [1.05, 1.04, 1.02, 1.03, 1.02],
    }
    frame = _m1(values, "2024-01-09 10:00")
    out = d.resample(frame, "M5")
    assert len(out) == 1
    assert out.iloc[0].tolist() == [1.0, 1.07, 0.99, 1.02]


def test_session_filter_and_wrapping_window():
    frame = _m1(_flat(24 * 60), "2024-01-09 00:00")
    london = d.Session(start="08:00", end="16:00")
    out = d.resample(frame, "H1", session=london)
    assert sorted(set(out.index.hour)) == list(range(8, 16))

    overnight = d.Session(start="22:00", end="02:00")
    out = d.resample(frame, "H1", session=overnight)
    assert set(out.index.hour) == {0, 1, 22, 23}

    weekdays = d.Session(days=(0, 1, 2, 3, 4))
    weekend = _m1(_flat(48 * 60), "2024-01-06 00:00")  # Saturday + Sunday
    with pytest.raises(ValueError, match="removed every bar"):
        d.resample(weekend, "H1", session=weekdays)

    with pytest.raises(ValueError):
        d.Session(start="08:00")


def test_resample_is_idempotent_for_m1():
    frame = _m1(_flat(10), "2024-01-09 10:00")
    out = d.resample(frame, "M1")
    assert out.shape == (10, 4)
    pd.testing.assert_frame_equal(
        out[list(d.OHLC)], frame[list(d.OHLC)], check_freq=False
    )


def test_validation_rejects_impossible_bars():
    frame = _m1(_flat(3), "2024-01-09 10:00")
    frame.loc[frame.index[1], "High"] = 0.5
    with pytest.raises(ValueError, match="High/Low"):
        d._validate_ohlc(frame, source="test")


def test_loader_parses_dates_times_and_columns(tmp_path):
    path = tmp_path / "sample.csv"
    path.write_text(
        "Date,Time,Open,High,Low,Close,Volume\n"
        "20240105,23:58:00,1.10000,1.10010,1.09990,1.10005,100\n"
        "20240105,23:59:00,1.10005,1.10020,1.10000,1.10015,120\n"
        "20240108,00:00:00,1.10100,1.10120,1.10090,1.10110,90\n"
    )
    frame = d.load_m1(path)
    assert list(frame.columns) == list(d.OHLC)
    assert frame.index.name == "timestamp"
    assert frame.index[0] == pd.Timestamp("2024-01-05 23:58")
    assert frame["Close"].iloc[-1] == 1.10110
    # start/end are inclusive
    assert len(d.load_m1(path, start="2024-01-05 23:59")) == 2
    assert len(d.load_m1(path, end="2024-01-05 23:59")) == 2
    with pytest.raises(FileNotFoundError):
        d.load_m1(tmp_path / "missing.csv")


def test_data_path_picks_newest_export(tmp_path):
    (tmp_path / "2025.01.01GBPUSD_icmarkets-M1-No Session.csv").write_text("x")
    newest = tmp_path / "2026.11.24GBPUSD_icmarkets-M1-No Session.csv"
    newest.write_text("x")
    assert d.data_path("GBPUSD", tmp_path) == newest
    with pytest.raises(FileNotFoundError, match="USDJPY"):
        d.data_path("USDJPY", tmp_path)


REAL_DIR = d.DEFAULT_RAW_DIR


@pytest.mark.skipif(not (REAL_DIR / "2026.11.24GBPUSD_icmarkets-M1-No Session.csv").exists(),
                    reason="captain's IC Markets export not present")
def test_real_export_smoke():
    frame = d.load_m1(d.data_path("GBPUSD"), pair="GBPUSD", end="2015-03-31")
    assert list(frame.columns) == list(d.OHLC)
    # IC Markets has no Saturday bars; Sunday bars are the genuine week open.
    assert (frame.index.day_of_week == 5).sum() == 0
    hourly, report = d.resample(frame, "H1", return_report=True)
    assert report.out_bars == len(hourly)
    assert report.dropped_partial < report.session_bars * 0.01
    assert hourly.index.is_monotonic_increasing
    # Real bars only: no Saturday. Sunday 23:00 is the genuine week open.
    assert (hourly.index.day_of_week == 5).sum() == 0
    # OHLC still sane after aggregation
    assert (hourly["High"] >= hourly[["Open", "Close"]].max(axis=1)).all()
    assert (hourly["Low"] <= hourly[["Open", "Close"]].min(axis=1)).all()
