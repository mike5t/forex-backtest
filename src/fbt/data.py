"""Load IC Markets M1 exports and resample them without inventing bars.

The exports are one CSV per pair with columns ``Date,Time,Open,High,Low,Close,Volume``,
where ``Date`` is ``YYYYMMDD`` and ``Time`` is ``HH:MM:SS`` in the broker's clock
(IC Markets server time, normally GMT+2/GMT+3).  Rows are M1 bars labelled by their
opening minute.  Weekends are absent from the files: a Friday close is followed by a
Monday open roughly 48 hours later.

Naive ``DataFrame.resample`` would merge the Friday close and the Monday open into one
bar whenever a bucket happens to straddle the gap, and it would create empty bars for
the weekend.  :func:`resample` therefore cuts the series into contiguous trading
segments first and only aggregates inside a segment.  Buckets that are only partly
covered by real bars (the first/last bucket of a segment, or a bucket containing a data
hole) are dropped rather than silently patched.

Bars are labelled by their **open** time, the same convention TradingView/Pine uses.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

#: Repository root, derived from this file so no absolute path is ever baked in.
REPO_ROOT = Path(__file__).resolve().parents[2]

#: Where full broker exports are expected.  Real M1 history is not redistributed with
#: this repository, so point this at your own export directory, either with the
#: ``FBT_DATA_DIR`` environment variable or with each script's ``--data-dir`` flag.
DEFAULT_RAW_DIR = Path(os.environ.get("FBT_DATA_DIR") or REPO_ROOT / "data" / "raw")

#: A small deterministically generated sample, committed so the pipeline can be run
#: end to end with no credentials and no licensed data.  See
#: ``scripts/make_sample_data.py``; its numbers are synthetic and say nothing about
#: any real market.
SAMPLE_DIR = REPO_ROOT / "data" / "sample"


def resolve_data_dir(directory: str | Path | None = None) -> Path:
    """Return the directory a run should read its M1 exports from.

    Precedence: an explicit ``directory`` argument, then ``$FBT_DATA_DIR``, then a
    local ``data/raw/`` checkout, then the committed ``data/sample/``.  Falling back
    to the sample is what lets a fresh clone run the whole study without any private
    data; a run that lands there prints which directory it used, because results from
    the sample are a pipeline check and not a market measurement.
    """
    if directory is not None:
        return Path(directory)
    env = os.environ.get("FBT_DATA_DIR")
    if env:
        return Path(env)
    if (REPO_ROOT / "data" / "raw").is_dir():
        return REPO_ROOT / "data" / "raw"
    if SAMPLE_DIR.is_dir():
        return SAMPLE_DIR
    return DEFAULT_RAW_DIR

#: Canonical timeframe name -> pandas offset alias used for flooring buckets.
TIMEFRAMES: dict[str, str] = {
    "M1": "1min",
    "M5": "5min",
    "M15": "15min",
    "M30": "30min",
    "H1": "1h",
    "H4": "4h",
    "D1": "1D",
}

OHLC = ("Open", "High", "Low", "Close")


@dataclass(frozen=True)
class PairSpec:
    """Contract details needed to turn pips and lots into money.

    ``pip`` is the price increment of one pip, ``contract_size`` the number of base
    currency units in one lot, and ``quote_currency`` the currency the P&L of this
    symbol is denominated in.  ``typical_spread_pips`` is only a default for the
    cost model; real results should pass the spread actually paid.
    """

    name: str
    pip: float
    digits: int
    quote_currency: str
    contract_size: int = 100_000
    typical_spread_pips: float = 0.6

    @property
    def pip_value_per_lot(self) -> float:
        """Value of one pip for one lot, in the quote currency."""
        return self.pip * self.contract_size


PAIRS: dict[str, PairSpec] = {
    "GBPUSD": PairSpec("GBPUSD", pip=0.0001, digits=5, quote_currency="USD",
                       typical_spread_pips=0.6),
    "USDJPY": PairSpec("USDJPY", pip=0.01, digits=3, quote_currency="JPY",
                       typical_spread_pips=0.7),
    "EURUSD": PairSpec("EURUSD", pip=0.0001, digits=5, quote_currency="USD",
                       typical_spread_pips=0.3),
    "AUDUSD": PairSpec("AUDUSD", pip=0.0001, digits=5, quote_currency="USD",
                       typical_spread_pips=0.5),
    "USDCAD": PairSpec("USDCAD", pip=0.0001, digits=5, quote_currency="CAD",
                       typical_spread_pips=0.7),
}


def pair_spec(pair: str) -> PairSpec:
    try:
        return PAIRS[pair.upper()]
    except KeyError as exc:  # pragma: no cover - defensive
        raise KeyError(
            f"Unknown pair {pair!r}; known pairs: {', '.join(sorted(PAIRS))}"
        ) from exc


def data_path(
    pair: str,
    directory: str | Path | None = None,
    pattern: str | None = None,
) -> Path:
    """Return the export for ``pair`` in ``directory``.

    The exports embed the download date in the filename, so the newest matching file
    is used.  Both plain and gzipped CSV are accepted.  ``directory`` defaults to
    :func:`resolve_data_dir`, so an unconfigured checkout falls back to the committed
    synthetic sample instead of failing.  Raises ``FileNotFoundError`` naming the
    directory checked, which is the usual failure when the raw directory moved.
    """
    directory = resolve_data_dir(directory)
    patterns = (
        [pattern]
        if pattern
        else [
            "*{pair}_icmarkets-M1-No Session.csv",
            "*{pair}_icmarkets-M1-No Session.csv.gz",
        ]
    )
    matches: list[Path] = []
    for one in patterns:
        matches.extend(directory.glob(one.format(pair=pair.upper())))
    if not matches:
        raise FileNotFoundError(
            f"No IC Markets M1 export for {pair} in {directory}. "
            f"Expected something like '2026.11.24{pair.upper()}_icmarkets-M1-No Session.csv'. "
            f"Set FBT_DATA_DIR or pass --data-dir to point at your own exports, or run "
            f"scripts/make_sample_data.py to generate a synthetic sample."
        )
    return sorted(matches)[-1]


def load_m1(
    path: str | Path,
    *,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    pair: str | None = None,
    with_volume: bool = False,
    validate: bool = True,
) -> pd.DataFrame:
    """Read one M1 export into an OHLCV frame indexed by timestamp.

    Only the columns that are needed are read; ``Volume`` is skipped unless
    ``with_volume`` is set (backtesting.py does not use it for FX).  The date and time
    columns are parsed as one datetime index, the frame is sorted and exact-duplicate
    timestamps are removed keeping the last row.

    ``start``/``end`` are inclusive and useful for quick experiments; the proof runs
    use the whole file.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)

    usecols = ["Date", "Time", *OHLC]
    if with_volume:
        usecols.append("Volume")
    dtypes: dict[str, str] = {
        "Date": "int32",
        "Time": "string",
        "Open": "float64",
        "High": "float64",
        "Low": "float64",
        "Close": "float64",
        "Volume": "float64",
    }
    raw = pd.read_csv(
        path, usecols=usecols, dtype={k: v for k, v in dtypes.items() if k in usecols}
    )

    index = pd.to_datetime(
        raw["Date"].astype(str) + " " + raw["Time"],
        format="%Y%m%d %H:%M:%S",
        errors="coerce",
    )
    if index.isna().any():
        bad = int(index.isna().sum())
        raise ValueError(f"{path.name}: {bad} rows have an unparseable Date/Time")

    frame = raw.drop(columns=["Date", "Time"])
    frame.index = pd.DatetimeIndex(index, name="timestamp")
    del raw, index

    frame = frame.sort_index()
    duplicated = frame.index.duplicated(keep="last")
    if duplicated.any():
        frame = frame[~duplicated]

    if validate:
        _validate_ohlc(frame, source=path.name)

    if start is not None:
        frame = frame.loc[frame.index >= pd.Timestamp(start)]
    if end is not None:
        frame = frame.loc[frame.index <= pd.Timestamp(end)]

    frame.attrs.update(
        {
            "source": str(path),
            "pair": pair.upper() if pair else _pair_from_name(path.name),
            "timeframe": "M1",
        }
    )
    return frame


def _pair_from_name(name: str) -> str | None:
    for code in PAIRS:
        if code in name.upper():
            return code
    return None


def _validate_ohlc(frame: pd.DataFrame, *, source: str = "data") -> None:
    """Reject rows whose OHLC values cannot be right.

    A single inverted high/low poisons every indicator after it, so this fails loudly
    instead of quietly dropping rows.
    """
    if frame.empty:
        raise ValueError(f"{source}: no rows")
    if frame[list(OHLC)].isna().any().any():
        raise ValueError(f"{source}: OHLC contains NaN")
    high_ok = frame["High"] >= frame[["Open", "Close"]].max(axis=1)
    low_ok = frame["Low"] <= frame[["Open", "Close"]].min(axis=1)
    bad = int((~high_ok | ~low_ok).sum())
    if bad:
        raise ValueError(f"{source}: {bad} bars have High/Low inconsistent with Open/Close")
    if (frame["High"] < frame["Low"]).any():
        raise ValueError(f"{source}: High < Low on some bars")


@dataclass(frozen=True)
class Session:
    """Which clock hours and weekdays count as tradeable.

    ``start``/``end`` are ``HH:MM`` in the *data's own clock* (broker server time) and
    support windows that wrap midnight, e.g. ``("22:00", "02:00")``.  ``days`` uses
    Monday=0.  Filtering is deliberately done in broker time because the exports are
    not timezone-tagged: pretending we know the DST state of every historical bar
    would be an approximation dressed up as precision.  For London hours, pass the
    window expressed in broker time and say so in the report.

    Note that IC Markets opens at 22:00/23:00 Sunday in server time (the exact hour
    follows the US DST switch), so filtering out Sunday would silently drop the first
    hour of the trading week.  Weekend handling is done by the resampler's gap logic,
    not by deleting a weekday here.

    ``None`` for ``start``/``end`` means the whole day; ``days=None`` means every day.
    """

    start: str | None = None
    end: str | None = None
    days: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        for name in ("start", "end"):
            value = getattr(self, name)
            if value is not None:
                _parse_hhmm(value)  # validates eagerly, raises a clear message
        if (self.start is None) != (self.end is None):
            raise ValueError("Session needs both start and end, or neither")

    def mask(self, index: pd.DatetimeIndex) -> np.ndarray:
        """Boolean mask selecting the bars that fall inside the session."""
        mask = np.ones(len(index), dtype=bool)
        if self.days is not None:
            mask &= np.isin(index.day_of_week.values, self.days)
        if self.start is not None:
            minutes = index.hour.values * 60 + index.minute.values
            start = _parse_hhmm(self.start)
            end = _parse_hhmm(self.end)  # type: ignore[arg-type]
            if start <= end:
                mask &= (minutes >= start) & (minutes < end)
            else:  # window wraps midnight
                mask &= (minutes >= start) | (minutes < end)
        return mask


def _parse_hhmm(value: str) -> int:
    try:
        hours, minutes = value.split(":")
        hours_i, minutes_i = int(hours), int(minutes)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"Expected HH:MM, got {value!r}") from exc
    if not (0 <= hours_i < 24 and 0 <= minutes_i < 60):
        raise ValueError(f"Expected HH:MM within 00:00-23:59, got {value!r}")
    return hours_i * 60 + minutes_i


@dataclass
class ResampleReport:
    """What the resampler kept and dropped, so the report can be honest about it."""

    source_bars: int
    session_bars: int
    out_bars: int
    segments: int
    dropped_partial: int
    timezone: str = "broker server time (as recorded, DST not modelled)"

    def as_dict(self) -> dict[str, object]:
        return {
            "source_bars": self.source_bars,
            "session_bars": self.session_bars,
            "out_bars": self.out_bars,
            "segments": self.segments,
            "dropped_partial_bars": self.dropped_partial,
            "timezone": self.timezone,
        }


def resample(
    frame: pd.DataFrame,
    timeframe: str,
    *,
    session: Session | None = None,
    gap_limit: str | pd.Timedelta | None = None,
    min_coverage: float = 0.9,
    drop_empty: bool = True,
    return_report: bool = False,
) -> pd.DataFrame | tuple[pd.DataFrame, ResampleReport]:
    """Aggregate M1 bars into ``timeframe`` inside contiguous trading segments.

    Parameters
    ----------
    frame:
        M1 OHLCV frame from :func:`load_m1` (or any OHLC frame to be re-aggregated).
    timeframe:
        One of :data:`TIMEFRAMES` (``M1``, ``M5``, ``M15``, ``M30``, ``H1``, ``H4``,
        ``D1``).
    session:
        Optional :class:`Session` filter applied to the source bars first.
    gap_limit:
        A gap larger than this between consecutive source bars starts a new trading
        segment.  Defaults to one day, which cuts the week at the weekend and at
        multi-day holidays while leaving ordinary intraday data holes inside a day.
        Set it smaller (e.g. ``"1h"``) to treat shorter closures as session breaks.
    min_coverage:
        A bucket is kept only if its first-to-last source bar spans at least this
        fraction of the bucket's duration.  Coverage is measured against the full
        bucket, so resampling an intraday ``session`` window to D1 drops those days:
        eight hours of London bars are not a full day and should not be sold as one.
        This removes the stub bars at session edges (a Sunday 22:00-24:00 "day", the
        Friday H4 bucket that starts at 22:00, a day with only a handful of stray
        bars) instead of presenting them as full bars.  Internal data holes do not
        invalidate a bucket on their own; the span still covers real trading.

    Returns
    -------
    An OHLCV frame labelled by bucket open time, or ``(frame, ResampleReport)`` when
    ``return_report`` is true.  ``frame.attrs["timeframe"]`` records the result.
    """
    if timeframe not in TIMEFRAMES:
        raise KeyError(f"Unknown timeframe {timeframe!r}; choose from {sorted(TIMEFRAMES)}")
    if not 0 < min_coverage <= 1:
        raise ValueError("min_coverage must be in (0, 1]")
    if frame.empty:
        raise ValueError("Cannot resample an empty frame")

    rule = TIMEFRAMES[timeframe]
    rule_delta = pd.Timedelta(rule)
    native = source_gap(frame.index)
    if gap_limit is None:
        gap_limit = max(source_gap(frame.index) * 2, pd.Timedelta("1D"))
    else:
        gap_limit = pd.Timedelta(gap_limit)

    source_bars = len(frame)
    work = frame[list(OHLC)].sort_index()
    if session is not None:
        work = work[session.mask(work.index)]
    session_bars = len(work)
    if work.empty:
        raise ValueError("Session filter removed every bar")

    index = work.index
    # A new segment starts wherever the clock jumps by more than gap_limit.
    segment = np.cumsum(
        np.r_[True, np.diff(index.values).astype("timedelta64[s]").astype(np.int64)
              > gap_limit.total_seconds()]
    )

    work = work.assign(
        _segment=segment,
        _bucket=index.floor(rule).values,
        _ts=index.values,
    )
    grouped = work.groupby(["_segment", "_bucket"], sort=True, observed=True)
    out = grouped.agg(
        Open=("Open", "first"),
        High=("High", "max"),
        Low=("Low", "min"),
        Close=("Close", "last"),
        _first=("_ts", "first"),
        _last=("_ts", "last"),
        _count=("_ts", "size"),
    )

    # Coverage: the real time span covered by the source bars in each bucket.
    span = (out["_last"].values - out["_first"].values) + np.timedelta64(
        int(native.value), "ns"
    )
    coverage = span.astype("timedelta64[ns]").astype(np.int64) / (
        rule_delta.value
    )
    covered = coverage >= min_coverage - 1e-9

    out = out.loc[covered, ["Open", "High", "Low", "Close"]]
    dropped_partial = int((~covered).sum())
    out.index = pd.DatetimeIndex(
        out.index.get_level_values("_bucket"), name="timestamp"
    )

    if drop_empty:
        out = out[~(out[["Open", "High", "Low", "Close"]].isna().any(axis=1))]

    if out.index.duplicated().any():  # pragma: no cover - segments cannot overlap
        out = out[~out.index.duplicated(keep="first")]

    out.index.name = "timestamp"
    out.attrs.update(dict(frame.attrs))
    out.attrs["timeframe"] = timeframe
    out.attrs["resample"] = ResampleReport(
        source_bars=source_bars,
        session_bars=session_bars,
        out_bars=len(out),
        segments=int(segment[-1]),
        dropped_partial=dropped_partial,
    ).as_dict()

    if return_report:
        return out, ResampleReport(
            source_bars=source_bars,
            session_bars=session_bars,
            out_bars=len(out),
            segments=int(segment[-1]),
            dropped_partial=dropped_partial,
        )
    return out


def source_gap(index: pd.DatetimeIndex) -> pd.Timedelta:
    """The native step of a source series: the smallest positive difference.

    Using the smallest gap (rather than the mode) means a single missing bar still
    counts as a break, which is what we want when cutting segments.
    """
    diffs = np.diff(index.values).astype("timedelta64[ns]").astype(np.int64)
    positive = diffs[diffs > 0]
    if positive.size == 0:
        return pd.Timedelta("1min")
    return pd.Timedelta(int(positive.min()), unit="ns")


def load_pair(
    pair: str,
    timeframe: str = "M15",
    *,
    directory: str | Path | None = None,
    session: Session | None = None,
    start: str | None = None,
    end: str | None = None,
    min_coverage: float = 0.9,
    with_report: bool = False,
):
    """Convenience: load a pair's export from ``directory`` and resample it.

    The M1 frame is not returned, only the resampled frame, so peak memory stays low
    for repeated experiments.  For the raw bars, call :func:`load_m1` directly.
    """
    spec = pair_spec(pair)
    path = data_path(pair, directory)
    m1 = load_m1(path, pair=spec.name, start=start, end=end)
    result = resample(m1, timeframe, session=session, min_coverage=min_coverage,
                      return_report=with_report)
    if with_report:
        frame, report = result  # type: ignore[misc]
        frame.attrs["pair"] = spec.name
        return frame, report
    frame = result  # type: ignore[assignment]
    frame.attrs["pair"] = spec.name
    return frame


def to_backtesting(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy shaped for ``backtesting.Backtest`` (OHLC + Volume, datetime index)."""
    out = frame[list(OHLC)].copy()
    out["Volume"] = np.nan
    if not isinstance(out.index, pd.DatetimeIndex):
        raise TypeError("Frame index must be a DatetimeIndex")
    if out.index.tz is not None:
        out.index = out.index.tz_convert(None)
    out.attrs.update(frame.attrs)
    return out


def split_by_index(
    frame: pd.DataFrame, start: pd.Timestamp | str, end: pd.Timestamp | str
) -> pd.DataFrame:
    """Bars with ``start <= index <= end``; keeps attrs."""
    sliced = frame.loc[(frame.index >= pd.Timestamp(start)) & (frame.index <= pd.Timestamp(end))]
    sliced.attrs.update(frame.attrs)
    return sliced


def timeframe_delta(timeframe: str) -> pd.Timedelta:
    return pd.Timedelta(TIMEFRAMES[timeframe])


__all__ = [
    "DEFAULT_RAW_DIR",
    "OHLC",
    "PAIRS",
    "REPO_ROOT",
    "SAMPLE_DIR",
    "TIMEFRAMES",
    "PairSpec",
    "ResampleReport",
    "Session",
    "data_path",
    "load_m1",
    "load_pair",
    "pair_spec",
    "resample",
    "resolve_data_dir",
    "source_gap",
    "split_by_index",
    "timeframe_delta",
    "to_backtesting",
]
