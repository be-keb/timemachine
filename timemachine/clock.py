"""Deterministic clocks for tests. No function in this module changes the OS clock."""
from __future__ import annotations

import contextlib
import contextvars
import datetime as _datetime
import threading
import time as _time
from dataclasses import dataclass
from typing import Iterator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_REAL_DATETIME = _datetime.datetime
_REAL_DATE = _datetime.date


@dataclass(frozen=True)
class ClockSnapshot:
    """A restorable point in a clock's simulated timeline."""
    instant: _datetime.datetime


class Clock:
    """A controllable wall clock.

    The default clock is independent of real time and stays fixed at ``start``.
    Use ``clock.now()`` for explicit dependency injection, or ``with clock:`` to
    temporarily patch standard-library wall-clock APIs in this process. Patching
    is process-global: it cannot affect already-imported function aliases,
    C-extension clocks, other processes, or event-loop monotonic time. Do not
    enter patched clock contexts concurrently from multiple threads.
    """

    def __init__(self, start: str | _datetime.date | _datetime.datetime, *, tz: str | _datetime.tzinfo | None = None):
        zone = self._zone(tz) if isinstance(tz, str) else tz
        instant = self._parse(start)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=zone or _datetime.timezone.utc)
        elif zone is not None:
            instant = instant.astimezone(zone)
        self._instant = instant
        self._history: list[_datetime.datetime] = []
        self._lock = threading.RLock()

    @staticmethod
    def _zone(tz: str) -> ZoneInfo:
        try:
            return ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown IANA timezone: {tz!r}") from exc

    @staticmethod
    def _parse(value: str | _datetime.date | _datetime.datetime) -> _datetime.datetime:
        if isinstance(value, _REAL_DATETIME):
            return value
        if isinstance(value, _REAL_DATE):
            return _datetime.datetime.combine(value, _datetime.time.min)
        if isinstance(value, str):
            text = value.strip()
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            try:
                return _datetime.datetime.fromisoformat(text)
            except ValueError as exc:
                raise ValueError(f"Invalid ISO-8601 timestamp: {value!r}") from exc
        raise TypeError("start must be an ISO-8601 string, date, or datetime")

    def now(self, tz: _datetime.tzinfo | None = None) -> _datetime.datetime:
        """Return simulated local time, optionally converted to ``tz``."""
        with self._lock:
            current = self._instant
        if tz is not None:
            return current.astimezone(tz)
        return current

    def today(self) -> _datetime.date:
        return self.now().date()

    @property
    def timestamp(self) -> float:
        return self.now().timestamp()

    @property
    def timezone(self) -> _datetime.tzinfo | None:
        return self.now().tzinfo

    def snapshot(self) -> ClockSnapshot:
        return ClockSnapshot(self.now())

    def rewind(self, snapshot: ClockSnapshot | int = -1) -> _datetime.datetime:
        """Restore a snapshot, or move back through the saved change history."""
        with self._lock:
            if isinstance(snapshot, int):
                try:
                    self._instant = self._history[snapshot]
                except IndexError as exc:
                    raise IndexError("No saved clock state at that history index") from exc
            elif isinstance(snapshot, ClockSnapshot):
                self._instant = snapshot.instant
            else:
                raise TypeError("rewind expects a ClockSnapshot or history index")
            return self._instant

    def set(self, value: str | _datetime.date | _datetime.datetime) -> _datetime.datetime:
        """Set simulated wall time, saving the prior time for rewind."""
        instant = self._parse(value)
        with self._lock:
            self._history.append(self._instant)
            if instant.tzinfo is None:
                instant = instant.replace(tzinfo=self._instant.tzinfo or _datetime.timezone.utc)
            elif self._instant.tzinfo is not None:
                instant = instant.astimezone(self._instant.tzinfo)
            self._instant = instant
            return instant

    def freeze(self, value: str | _datetime.date | _datetime.datetime | None = None) -> _datetime.datetime:
        """Freeze at the current time, or set and freeze at ``value``.

        Since a Clock is fixed until advanced, calling this with no argument is
        an explicit no-op returning the frozen instant.
        """
        return self.now() if value is None else self.set(value)

    def advance(self, *, seconds: float = 0, minutes: float = 0, hours: float = 0,
                days: float = 0, weeks: float = 0, years: float = 0) -> _datetime.datetime:
        """Advance time. Years are calendar years; Feb 29 clamps to Feb 28."""
        if years:
            whole = int(years)
            fraction = years - whole
            current = self.now()
            target_year = current.year + whole
            if not 1 <= target_year <= 9999:
                raise OverflowError("year is out of range")
            day = min(current.day, _calendar_month_days(target_year, current.month))
            current = current.replace(year=target_year, day=day)
            # Define fractional years as 365.2425 days for reproducibility.
            delta = _datetime.timedelta(days=fraction * 365.2425)
        else:
            current = self.now()
            delta = _datetime.timedelta(seconds=seconds, minutes=minutes, hours=hours, days=days, weeks=weeks)
        if years:
            delta += _datetime.timedelta(seconds=seconds, minutes=minutes, hours=hours, days=days, weeks=weeks)
        return self.set(current + delta)

    def travel(self, value: str | _datetime.date | _datetime.datetime) -> _datetime.datetime:
        """Set time to an absolute destination."""
        return self.set(value)

    def __enter__(self) -> "Clock":
        self._patch_context = patch_time(self)
        self._patch_context.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return self._patch_context.__exit__(exc_type, exc, tb)


def _calendar_month_days(year: int, month: int) -> int:
    import calendar
    return calendar.monthrange(year, month)[1]


_active_clock: contextvars.ContextVar[Clock | None] = contextvars.ContextVar("timemachine_clock", default=None)
_patch_lock = threading.RLock()


@contextlib.contextmanager
def patch_time(clock: Clock) -> Iterator[Clock]:
    """Patch ``datetime.datetime/date`` and common ``time`` wall-clock calls.

    Monotonic/performance counters are intentionally untouched so asyncio and
    timeout mechanisms continue to run correctly.
    """
    with _patch_lock:
        real_datetime, real_date = _datetime.datetime, _datetime.date
        time_names = ("time", "time_ns", "gmtime", "localtime", "ctime", "strftime")
        originals = {name: getattr(_time, name) for name in time_names}

        class FrozenDateTime(real_datetime):
            @classmethod
            def now(cls, tz=None):
                value = clock.now(tz)
                return cls.fromtimestamp(value.timestamp(), value.tzinfo) if tz else cls.fromtimestamp(value.timestamp())
            @classmethod
            def utcnow(cls):
                return cls.fromtimestamp(clock.now(_datetime.timezone.utc).timestamp(), _datetime.timezone.utc).replace(tzinfo=None)
            @classmethod
            def today(cls):
                return cls.now()

        class FrozenDate(real_date):
            @classmethod
            def today(cls):
                return clock.today()

        def resolve(value=None):
            return clock.timestamp if value is None else value

        _datetime.datetime, _datetime.date = FrozenDateTime, FrozenDate
        _time.time = lambda: clock.timestamp
        _time.time_ns = lambda: int(clock.timestamp * 1_000_000_000)
        _time.gmtime = lambda secs=None: originals["gmtime"](resolve(secs))
        _time.localtime = lambda secs=None: originals["localtime"](resolve(secs))
        _time.ctime = lambda secs=None: originals["ctime"](resolve(secs))
        _time.strftime = lambda fmt, t=None: originals["strftime"](fmt, originals["localtime"](clock.timestamp) if t is None else t)
        token = _active_clock.set(clock)
        try:
            yield clock
        finally:
            _datetime.datetime, _datetime.date = real_datetime, real_date
            for name, fn in originals.items():
                setattr(_time, name, fn)
            _active_clock.reset(token)
