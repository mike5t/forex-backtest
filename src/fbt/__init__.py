"""fbt - walk-forward forex backtesting harness.

The package is deliberately small and layered:

``data``        load IC Markets M1 exports, segment-aware resampling, sessions
``costs``       spread / commission / slippage / position sizing
``strategy``    Pine-shaped strategy base class on top of backtesting.py
``walkforward`` rolling train/validate windows, stitched out-of-sample curve
``metrics``     per-window and aggregate statistics, degradation
``report``      equity curve, window table, CSV and JSON under ``out/``
``runner``      one-call pipeline tying the above together
``strategies``  the translated strategies, one module each

The proof run is ``scripts/run_proof.py``; the captain's entry point is
``notebooks/walkforward.ipynb``.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
