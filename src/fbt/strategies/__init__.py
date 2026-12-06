"""Translated strategies, one module per Pine script.

A translation starts from ``docs/template_strategy.py``.  Each module exposes one
``PineStrategy`` subclass with its optimiser ranges in ``PARAM_RANGES``.
"""

from .ema_atr import EmaAtrCross

__all__ = ["EmaAtrCross"]
