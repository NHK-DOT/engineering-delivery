#!/usr/bin/env python3
"""Measure a bounded, foreground local benchmark on Linux. JSON goes to stdout."""

import argparse
import json
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time


def measure(command, timeout, stdin):
    start = time.perf_counter()
    with subprocess.Popen(command, start_new_session=True, stdin=stdin,
                          stdout=sys.stderr) as proc:
        timed_out = False

        def terminate_group():
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        def expire(signum, frame):
            nonlocal timed_out
            timed_out = True
            terminate_group()

        previous = signal.signal(signal.SIGALRM, expire)
        try:
            signal.setitimer(signal.ITIMER_REAL, timeout)
            # wait4 provides per-run usage. RUSAGE_CHILDREN would retain earlier RSS peaks.
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        except BaseException:
            terminate_group()
            raise
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
        return dict(wall_s=time.perf_counter() - start,
                    cpu_s=usage.ru_utime + usage.ru_stime,
                    max_rss_kib=usage.ru_maxrss,
                    exit_code=proc.returncode, timed_out=timed_out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--warmup", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=60, help="seconds per run")
    parser.add_argument("--stdin", type=Path, help="reopen this input file for every run")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- program [arguments]")
    args = parser.parse_args()
    if not sys.platform.startswith("linux"):
        parser.error("requires Linux for max RSS in KiB")
    if args.runs < 1 or args.warmup < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("runs and timeout must be positive, warmup must be nonnegative")
    if args.command[:1] != ["--"] or len(args.command) < 2:
        parser.error("use -- followed by a local benchmark command")
    if args.stdin is not None and not args.stdin.is_file():
        parser.error("--stdin requires a regular input file")
    samples = []
    report = dict(warmup=args.warmup, runs=args.runs, timeout_s=args.timeout, samples=samples)
    for i in range(-args.warmup, args.runs):
        try:
            with open(args.stdin or os.devnull, "rb") as source:
                sample = measure(args.command[1:], args.timeout, source)
        except (OSError, OverflowError, ValueError) as error:
            parser.error(str(error))
        if sample["timed_out"] or sample["exit_code"]:
            report["failure"] = dict(phase="warmup" if i < 0 else "run", **sample)
            print(json.dumps(report))
            return 124 if sample["timed_out"] else 1
        if i >= 0:
            samples.append(sample)
    report["summary"] = dict(
        median_wall_s=statistics.median(s["wall_s"] for s in samples),
        median_cpu_s=statistics.median(s["cpu_s"] for s in samples),
        peak_rss_kib=max(s["max_rss_kib"] for s in samples),
    )
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
