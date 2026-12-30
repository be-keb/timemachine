<h1><p align="center" font><bold>TimeMachine</bold></p></h1>

<p align="center">
  <img src="image.png" alt="time_machine" width="600">
</p>
A Python clock and CLI for deterministic time-dependent tests. It never changes your computer's actual clock.

## Install

```bash
python -m pip install -e .
```

## Use explicit dependency injection (recommended)

```python
from timemachine import Clock

clock = Clock("2027-01-01T00:00:00Z")
assert clock.now().year == 2027
clock.advance(days=365)
clock.advance(days=59)

saved = clock.snapshot()
clock.travel("2030-01-01T00:00:00Z")
clock.rewind(saved)
```

Pass `clock.now` or the clock itself into application components rather than having production code reach directly for global time. `advance` accepts seconds, minutes, hours, days, weeks, and calendar years. Calendar-year advances clamp February 29 to February 28 when the destination year is not a leap year. Fractional years use 365.2425 days. Naive input is interpreted as UTC unless a timezone is specified.

## Patch standard-library wall time in a test

```python
from timemachine import Clock

clock = Clock("2027-01-01T00:00:00Z")
with clock:
    # datetime.datetime.now(), datetime.date.today(), time.time(), etc.
    run_code_under_test()
    clock.advance(days=1)
```

This opt-in patch affects `datetime.datetime.now/utcnow/today`, `datetime.date.today`, and common `time` wall-clock functions in the current process. It intentionally does **not** patch monotonic/performance clocks, which asynchronous loops and timeout code rely on. Global patching cannot rewrite values previously captured by `from datetime import datetime` or `from time import time`, cannot affect C extensions or other processes, and is not safe to nest concurrently across threads. Prefer explicit injection for async applications and libraries that accept a clock. The host system clock is never modified.

## CLI

```console
$ timemachine now --at 2027-01-01T00:00:00Z
2027-01-01T00:00:00+00:00
$ timemachine advance --at 2024-02-28T00:00:00Z --days 2
2024-03-01T00:00:00+00:00
$ timemachine travel 2030-01-01T00:00:00Z --from 2027-01-01T00:00:00Z
2030-01-01T00:00:00+00:00
```

### Replay saved scenarios

Save a JSON file such as `expiry.json`:

```json
{
  "start": "2027-01-01T00:00:00Z",
  "timezone": "America/New_York",
  "steps": [
    {"action": "snapshot", "name": "issued"},
    {"action": "advance", "days": 31, "label": "after token expiry"},
    {"action": "restore", "name": "issued", "label": "replayed original state"}
  ]
}
```

Run `timemachine replay expiry.json` to print each checkpoint. Supported steps are `advance`, `travel` (`to` ISO timestamp), `snapshot` (`name`), `restore` (`name`), and `rewind` (`index`, default `-1`).

## Development

Run tests with `python -m pytest`. Python 3.10+; runtime dependencies are standard library only.
