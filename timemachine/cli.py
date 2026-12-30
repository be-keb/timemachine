"""Command-line interface for the timemachine clock."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from . import Clock


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="timemachine", description="Simulate application time without changing the system clock.")
    sub = parser.add_subparsers(dest="command", required=True)
    now = sub.add_parser("now", help="show a timestamp in the simulated clock")
    now.add_argument("--at", default="2000-01-01T00:00:00+00:00", help="starting ISO-8601 instant")
    now.add_argument("--tz", help="IANA timezone, e.g. America/New_York")
    advance = sub.add_parser("advance", help="advance from a starting instant")
    advance.add_argument("--at", default="2000-01-01T00:00:00+00:00")
    advance.add_argument("--seconds", type=float, default=0)
    advance.add_argument("--days", type=float, default=0)
    advance.add_argument("--years", type=float, default=0)
    advance.add_argument("--tz")
    travel = sub.add_parser("travel", help="travel from one ISO instant to another")
    travel.add_argument("destination")
    travel.add_argument("--from", dest="start", default="2000-01-01T00:00:00+00:00")
    travel.add_argument("--tz")
    replay = sub.add_parser("replay", help="replay a JSON scenario and print each checkpoint")
    replay.add_argument("scenario", type=Path)
    return parser


def replay_scenario(path: Path) -> list[dict]:
    """Execute a JSON scenario file; return records for each checkpoint."""
    data = json.loads(path.read_text(encoding="utf-8"))
    clock = Clock(data["start"], tz=data.get("timezone"))
    records = [{"label": "start", "time": clock.now().isoformat()}]
    for index, step in enumerate(data.get("steps", []), start=1):
        action = step.get("action")
        if action == "advance":
            amount = {key: value for key, value in step.items() if key in {"seconds", "minutes", "hours", "days", "weeks", "years"}}
            clock.advance(**amount)
        elif action == "travel":
            clock.travel(step["to"])
        elif action == "rewind":
            clock.rewind(int(step.get("index", -1)))
        elif action == "snapshot":
            # Named snapshots are represented by history positions.
            step_index = len(clock._history)
            clock._named_snapshots = getattr(clock, "_named_snapshots", {})
            clock._named_snapshots[step.get("name", str(index))] = clock.snapshot()
        elif action == "restore":
            name = step["name"]
            try:
                clock.rewind(clock._named_snapshots[name])
            except (AttributeError, KeyError) as exc:
                raise ValueError(f"Unknown snapshot {name!r}") from exc
        else:
            raise ValueError(f"Unknown action at step {index}: {action!r}")
        records.append({"label": step.get("label", action), "time": clock.now().isoformat()})
    return records


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "replay":
            for record in replay_scenario(args.scenario):
                print(f"{record['label']}: {record['time']}")
            return 0
        if args.command == "now":
            clock = Clock(args.at, tz=args.tz)
        elif args.command == "advance":
            clock = Clock(args.at, tz=args.tz)
            clock.advance(seconds=args.seconds, days=args.days, years=args.years)
        else:
            clock = Clock(getattr(args, "start"), tz=args.tz)
            clock.travel(args.destination)
        print(clock.now().isoformat())
        return 0
    except (ValueError, KeyError, OSError, TypeError) as exc:
        print(f"timemachine: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
