#!/usr/bin/env python3
"""Append evidence in delivery order. The lead agent judges the evidence."""

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path


FIELDS = {
    1: ("scope", "acceptance", "confirmation"),
    2: ("scenarios", "decisions"),
    3: ("candidate", "review_a", "review_b", "responses", "resolution"),
    4: ("baseline", "candidate", "experiment", "budget"),
    5: ("maintenance", "tests", "coverage"),
    6: ("monitor", "trigger", "rollback", "drill"),
}


def advance(passed, event):
    """Replay past events using the same constraints as new ones."""
    if not isinstance(event, dict):
        raise ValueError("expected a JSON object")
    action, stage, evidence = (event.get(k) for k in ("action", "stage", "evidence"))
    if type(stage) is not int or stage not in FIELDS or action not in ("pass", "hold", "reopen"):
        raise ValueError("invalid stage or action")
    required = FIELDS[stage] if action == "pass" else ("reason",)
    if not isinstance(evidence, dict) or set(evidence) != set(required) or not all(
        isinstance(v, str) and v.strip() for v in evidence.values()
    ):
        raise ValueError(f"provide one nonempty key=value for each of {', '.join(required)}")
    if action == "reopen":
        if stage > len(passed):
            raise ValueError("can only reopen a previously passed stage")
        del passed[stage - 1:]
    elif stage != len(passed) + 1:
        raise ValueError("cannot skip or repeat a stage; show the log or reopen an earlier stage")
    elif action == "pass":
        passed.append(event)


def record(args):
    passed, latest = [], None
    writing = args.action != "show"
    if not writing and not args.log.exists():
        raise ValueError("log not found; start with a new empty file")
    with args.log.open("a+" if writing else "r", encoding="utf-8") as log:
        fcntl.flock(log, fcntl.LOCK_EX if writing else fcntl.LOCK_SH)
        log.seek(0)
        for line_no, line in enumerate(log, 1):
            try:
                if not line.endswith("\n"):
                    raise ValueError("incomplete line")
                latest = json.loads(line)
                advance(passed, latest)
            except ValueError as error:
                raise ValueError(f"log line {line_no}: {error}") from error
        if writing:
            evidence = {}
            for item in args.fields:
                key, sep, value = item.partition("=")
                if not sep or key in evidence:
                    raise ValueError("use unique key=value arguments")
                evidence[key] = value.strip()
            latest = dict(time=datetime.now(timezone.utc).isoformat(), action=args.action,
                          stage=args.stage, evidence=evidence)
            advance(passed, latest)
            log.write(json.dumps(latest, ensure_ascii=False) + "\n")
            log.flush()
            os.fsync(log.fileno())
    current = len(passed) + 1 if len(passed) < len(FIELDS) else None
    return dict(current=current, required=FIELDS.get(current, ()), passed=passed,
                pending=latest if latest and latest["action"] != "pass" else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("action", choices=("show", "hold", "pass", "reopen"))
    parser.add_argument("stage", type=int, nargs="?", choices=FIELDS)
    parser.add_argument("fields", nargs="*", help="key=value; use reason=... for hold or reopen")
    args = parser.parse_args()
    if (args.action == "show") != (args.stage is None):
        parser.error("specify a stage for hold, pass or reopen only")
    os.umask(0o077)
    try:
        print(json.dumps(record(args), ensure_ascii=False, indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
