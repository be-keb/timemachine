import datetime as dt
import json
import subprocess
import sys

import pytest
from timemachine import Clock, patch_time
from timemachine.cli import replay_scenario


def test_clock_starts_fixed_and_freeze():
    clock = Clock("2027-01-01")
    assert clock.freeze().isoformat() == "2027-01-01T00:00:00+00:00"


def test_advance_and_leap_year_clamp():
    clock = Clock("2024-02-29T12:00:00Z")
    clock.advance(years=1)
    assert clock.now() == dt.datetime(2025, 2, 28, 12, tzinfo=dt.timezone.utc)
    clock.advance(days=1)
    assert clock.now().day == 1


def test_rewind_snapshot_and_history():
    clock = Clock("2025-01-01")
    snapshot = clock.snapshot()
    clock.advance(days=3)
    clock.rewind(snapshot)
    assert clock.now().day == 1
    clock.advance(days=2)
    clock.rewind()
    assert clock.now().day == 1


def test_timezone_conversion_and_dst():
    clock = Clock("2025-01-01T12:00:00Z")
    local = clock.now(Clock._zone("America/New_York"))
    assert local.hour == 7 and local.utcoffset() == dt.timedelta(hours=-5)


def test_patch_context_restores_global_functions():
    clock = Clock("2030-04-05T06:07:08Z")
    original_datetime = dt.datetime
    with patch_time(clock):
        assert dt.datetime.now(dt.timezone.utc).year == 2030
        assert dt.date.today() == dt.date(2030, 4, 5)
        assert __import__("time").time() == clock.timestamp
        clock.advance(days=1)
        assert dt.datetime.now(dt.timezone.utc).day == 6
    assert dt.datetime is original_datetime


def test_naive_iso_and_invalid_timezone():
    assert Clock("2027-01-01").now().tzinfo == dt.timezone.utc
    with pytest.raises(ValueError):
        Clock("2027-01-01", tz="Mars/Olympus")


def test_scenario_replay(tmp_path):
    scenario = tmp_path / "scenario.json"
    scenario.write_text(json.dumps({"start": "2024-02-28T00:00:00Z", "steps": [
        {"action": "snapshot", "name": "initial"},
        {"action": "advance", "days": 2},
        {"action": "restore", "name": "initial"},
        {"action": "travel", "to": "2025-01-01T00:00:00Z"},
    ]}))
    records = replay_scenario(scenario)
    assert records[-1]["time"].startswith("2025-01-01")
    assert len(records) == 5


def test_cli_advance():
    result = subprocess.run([sys.executable, "-m", "timemachine.cli", "advance", "--at", "2024-02-28T00:00:00Z", "--days", "2"], capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout.strip().startswith("2024-03-01")
