#!/usr/bin/env python3
"""Inspect a local Git range. No checkout, revert, index update or remote access."""

import argparse
import json
import os
import subprocess
import sys


def git(*args, check=True):
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        env=dict(os.environ, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1"),
        stdout=subprocess.PIPE, text=True, check=check,
    )


def commit(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").stdout.strip()


def inspect(stable, candidate):
    base, tip = commit(stable), commit(candidate)
    ancestry = git("merge-base", "--is-ancestor", base, tip, check=False)
    if ancestry.returncode not in (0, 1):
        ancestry.check_returncode()
    report = dict(stable=base, candidate=tip,
                  is_ancestor=ancestry.returncode == 0,
                  shallow=git("rev-parse", "--is-shallow-repository").stdout.strip() == "true",
                  candidate_is_head=tip == commit("HEAD"),
                  worktree_dirty=bool(git("status", "--porcelain=v1", "-unormal").stdout))
    if base == tip or not report["is_ancestor"]:
        report["reason"] = "same_commit" if base == tip else "ancestry_not_established"
        return report, 1
    span = base + ".." + tip
    report["commits"] = int(git("rev-list", "--count", span).stdout)
    report["merge_commits"] = int(git("rev-list", "--count", "--merges", span).stdout)
    report["changed_files"] = git("diff", "--no-ext-diff", "--no-textconv", "--name-only",
                                  "-z", base, tip, "--").stdout.count("\0")
    return report, 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stable", help="independently verified known-good revision")
    parser.add_argument("candidate", nargs="?", default="HEAD")
    args = parser.parse_args()
    try:
        report, status = inspect(args.stable, args.candidate)
    except (subprocess.CalledProcessError, OSError, UnicodeError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return status


if __name__ == "__main__":
    sys.exit(main())
