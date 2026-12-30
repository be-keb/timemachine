"""Timemachine: deterministic, isolated application clocks."""
from .clock import Clock, ClockSnapshot, patch_time

__all__ = ["Clock", "ClockSnapshot", "patch_time"]
__version__ = "0.1.0"
