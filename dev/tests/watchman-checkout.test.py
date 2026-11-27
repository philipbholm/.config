import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "watchman-checkout.sh"

FAKE_WATCHMAN = f"#!{sys.executable}\n" + '''import json, os, sys
from pathlib import Path
state = Path(os.environ["TEST_WATCHMAN_STATE"])
roots = json.loads(state.read_text()) if state.exists() else []
with open(os.environ["TEST_WATCHMAN_CALLS"], "a") as calls:
    calls.write(" ".join(sys.argv[1:]) + "\\n")
command = sys.argv[1]
if command == "watch-list":
    print(json.dumps({"roots": roots}))
elif command == "watch":
    roots.append(sys.argv[2])
elif command == "watch-del":
    roots = [root for root in roots if root != sys.argv[2]]
state.write_text(json.dumps(roots))
'''


class WatchmanCheckoutTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.main = self.root / "repo"
        for workspace in ["", "services/registries/", "apps/shell/"]:
            (self.main / workspace).mkdir(parents=True, exist_ok=True)
            (self.main / workspace / "package.json").write_text("{}")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                 "commit", "-q", "-m", "Create fixture")
        self.worktree = self.main / ".worktrees/feature"
        self.git("worktree", "add", "-q", "-b", "feature", str(self.worktree))
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        (bin_dir / "watchman").write_text(FAKE_WATCHMAN)
        (bin_dir / "watchman").chmod(0o755)
        self.calls = self.root / "watchman-calls"
        self.state = self.root / "watchman-state.json"
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
                    "TEST_WATCHMAN_CALLS": str(self.calls), "TEST_WATCHMAN_STATE": str(self.state)}

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.main), *args], check=True, capture_output=True)

    def run_script(self, *args, env=None):
        return subprocess.run(["bash", str(SCRIPT), *args], env=env or self.env, capture_output=True, text=True)

    def ignore_dirs(self, checkout):
        return json.loads((checkout / ".watchmanconfig").read_text())["ignore_dirs"]

    def watchman_calls(self):
        return [line for line in self.calls.read_text().splitlines() if line != "watch-list"]

    def test_main_checkout_skips_the_worktrees_and_every_workspace_node_modules(self):
        self.assertEqual(self.run_script(str(self.main)).returncode, 0)
        self.assertEqual(self.ignore_dirs(self.main), [
            ".claude/worktrees", ".worktrees", "apps/shell/node_modules", "node_modules",
            "services/registries/node_modules"])

    def test_worktree_skips_only_its_workspace_node_modules(self):
        self.assertEqual(self.run_script(str(self.worktree)).returncode, 0)
        self.assertEqual(self.ignore_dirs(self.worktree), [
            "apps/shell/node_modules", "node_modules", "services/registries/node_modules"])

    def test_watch_a_worktree_as_its_own_root(self):
        self.run_script(str(self.worktree))
        self.assertEqual(self.watchman_calls(), [f"watch {self.worktree}"])

    def test_leave_an_unwatched_main_checkout_for_tools_to_watch_on_demand(self):
        self.run_script(str(self.main))
        self.assertFalse(self.calls.exists() and self.watchman_calls())

    def test_rewatch_a_watched_checkout_whose_config_changed(self):
        self.state.write_text(json.dumps([str(self.main)]))
        self.run_script(str(self.main))
        self.assertEqual(self.watchman_calls(), [f"watch-del {self.main}", f"watch {self.main}"])

    def test_leave_a_current_watch_alone(self):
        self.run_script(str(self.worktree))
        self.calls.unlink()
        self.run_script(str(self.worktree))
        self.assertEqual(self.watchman_calls(), [])

    def test_hide_the_config_from_git(self):
        self.run_script(str(self.main), str(self.worktree))
        for checkout in [self.main, self.worktree]:
            status = subprocess.run(["git", "-C", str(checkout), "status", "--porcelain"],
                                    capture_output=True, text=True, check=True).stdout
            self.assertEqual(status, "")

    def test_check_reports_a_stale_config_or_a_missing_worktree_watch(self):
        self.assertEqual(self.run_script("--check", str(self.worktree)).returncode, 1)
        self.run_script(str(self.worktree))
        self.assertEqual(self.run_script("--check", str(self.worktree)).returncode, 0)
        self.state.write_text("[]")
        self.assertEqual(self.run_script("--check", str(self.worktree)).returncode, 1)

    def test_unwatch_a_checkout(self):
        self.run_script(str(self.worktree))
        self.calls.unlink()
        self.assertEqual(self.run_script("--unwatch", str(self.worktree)).returncode, 0)
        self.assertEqual(self.watchman_calls(), [f"watch-del {self.worktree}"])

    def test_write_the_config_without_watchman_installed(self):
        env = {**self.env, "PATH": "/usr/bin:/bin"}
        self.assertEqual(self.run_script(str(self.worktree), env=env).returncode, 0)
        self.assertIn("node_modules", self.ignore_dirs(self.worktree))


if __name__ == "__main__":
    unittest.main()
