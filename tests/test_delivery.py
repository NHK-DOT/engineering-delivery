"""Exercise the public command lines in disposable directories."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class ToolTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def command(self, *args, code=0):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        result = subprocess.run(args, cwd=self.root, env=env, capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return result

    def script(self, name, *args, code=0):
        result = self.command(sys.executable, SCRIPTS / (name + ".py"), *args, code=code)
        return json.loads(result.stdout) if result.stdout else None

    def stage(self, *args, code=0):
        return self.script("stages", "events", *args, code=code)

    def test_hold_resume_reopen(self):
        self.stage("hold", "1", "reason=confirm scope")
        state = self.stage("show")
        self.assertEqual(state["pending"]["evidence"]["reason"], "confirm scope")
        for number in range(1, 7):
            self.assertEqual(state["current"], number)
            args = [key + "=proof" for key in state["required"]]
            state = self.stage("pass", str(number), *args)
        self.assertIsNone(state["current"])
        state = self.stage("reopen", "3", "reason=contract changed")
        self.assertEqual([item["stage"] for item in state["passed"]], [1, 2])
        self.assertEqual(self.stage("show")["current"], 3)
        self.assertEqual(len((self.root / "events").read_text().splitlines()), 8)

    def test_order_and_fields(self):
        self.stage("hold", "1", "reason=need confirmation")
        before = (self.root / "events").read_bytes()
        self.stage("pass", "2", "scenarios=a", "decisions=b", code=2)
        self.stage("pass", "1", "scope=a", "acceptance=b", code=2)
        self.stage("hold", "1", "reason= ", code=2)
        self.stage("hold", "1", "reason=x", "reason=y", code=2)
        self.stage("reopen", "2", "reason=z", code=2)
        self.assertEqual(before, (self.root / "events").read_bytes())

    def test_corrupt_history_stops_append(self):
        path = self.root / "events"
        path.write_bytes(b'{"stage":1')
        self.stage("hold", "1", "reason=wait", code=2)
        self.assertEqual(path.read_bytes(), b'{"stage":1')

    def test_warmup_and_measurements(self):
        result = self.command(sys.executable, SCRIPTS / "measure.py", "--warmup", "1",
                              "--runs", "2", "--", sys.executable, "-c", "print('work')")
        data = json.loads(result.stdout)
        self.assertEqual(result.stderr.count("work"), 3)
        self.assertEqual(len(data["samples"]), 2)
        self.assertGreater(data["summary"]["median_wall_s"], 0)
        self.assertGreater(data["summary"]["peak_rss_kib"], 0)
        self.assertGreaterEqual(data["summary"]["median_cpu_s"], 0)

    def test_replay_stdin_for_each_sample(self):
        (self.root / "input").write_bytes(b"17\n25\n")
        data = self.script("measure", "--stdin", "input", "--warmup", "1", "--runs", "3",
                           "--", sys.executable, "-c",
                           "import sys\nsys.exit(sum(map(int, sys.stdin)) != 42)")
        self.assertEqual(len(data["samples"]), 3)
        self.script("measure", "--stdin", "missing", "--", "true", code=2)

    def test_failed_warmup_stops(self):
        result = self.script("measure", "--warmup", "1", "--runs", "3", "--",
                             sys.executable, "-c", "raise SystemExit(7)", code=1)
        self.assertEqual(result["failure"]["exit_code"], 7)
        self.assertEqual(result["failure"]["phase"], "warmup")
        self.assertEqual(result["samples"], [])
        self.assertNotIn("summary", result)

    def test_timeout(self):
        result = self.script("measure", "--timeout", "0.1", "--", sys.executable,
                             "-c", "import time\ntime.sleep(5)", code=124)
        self.assertTrue(result["failure"]["timed_out"])
        self.assertNotIn("summary", result)

    def test_invalid_budget(self):
        for duration in ("0", "nan", "inf", "-1"):
            self.script("measure", "--timeout", duration, "--", "true", code=2)

    def git(self, *args):
        return self.command("git", "-c", "user.name=Test", "-c",
                            "user.email=test@example.invalid", *args).stdout.strip()

    def versions(self):
        self.git("init", "-q")
        for value in ("before", "after"):
            (self.root / "data").write_text(value)
            self.git("add", "data")
            self.git("commit", "-qm", value)

    def test_range_preserves_index_and_local_changes(self):
        self.versions()
        path = self.root / "data"
        path.write_text("staged")
        self.git("add", "data")
        path.write_text("unstaged")
        (self.root / "extra").write_text("untracked")
        head = self.git("rev-parse", "HEAD")
        index = self.root / ".git/index"
        original = index.read_bytes()
        branch = self.git("symbolic-ref", "HEAD")
        result = self.script("rollback_check", "HEAD~1")
        self.assertTrue(result["worktree_dirty"])
        self.assertEqual(result["commits"], 1)
        self.assertEqual(result["changed_files"], 1)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("symbolic-ref", "HEAD"), branch)
        self.assertEqual(index.read_bytes(), original)
        self.assertEqual(path.read_text(), "unstaged")
        self.assertEqual((self.root / "extra").read_text(), "untracked")

    def test_invalid_ranges(self):
        self.versions()
        self.assertEqual(self.script("rollback_check", "HEAD", code=1)["reason"], "same_commit")
        result = self.script("rollback_check", "HEAD", "HEAD~1", code=1)
        self.assertFalse(result["is_ancestor"])
        self.script("rollback_check", "no-such-version", code=2)


if __name__ == "__main__":
    unittest.main()
