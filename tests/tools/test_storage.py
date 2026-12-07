"""Tests for the disk limits. Reviewer-owned, like the harness."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_harness import POLICY, Sandbox, deny, hook_policy  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools"))
import storage  # noqa: E402


class Measuring(unittest.TestCase):
    def test_hard_links_count_once_and_old_logs_go_first(self):
        with tempfile.TemporaryDirectory() as top:
            first = os.path.join(top, "a.bin")
            with open(first, "wb") as f:
                f.write(b"x" * (2 * storage.MIB))
            os.link(first, os.path.join(top, "b.bin"))
            self.assertEqual(storage.tree_size(top), 2 * storage.MIB)

            logs = os.path.join(top, "state", "logs")
            os.makedirs(logs)
            for age, name in enumerate(("new", "old")):
                path = os.path.join(logs, name)
                with open(path, "wb") as f:
                    f.write(b"x" * storage.MIB)
                os.utime(path, (1000 - age * 500, 1000 - age * 500))
            self.assertEqual(storage.prune_logs(os.path.join(top, "state"), 1), storage.MIB)
            self.assertEqual(os.listdir(logs), ["new"])


class Hook(unittest.TestCase):
    def test_tree_copies_and_downloads_need_the_ticket_to_allow_them(self):
        for command in ("cp -r build build2", "Copy-Item src dst -Recurse", "robocopy a b /E", "git clone x",
                        "tar xf a.tar", "curl -O https://x/y", "git worktree add ../x",
                        "python -c 'import shutil; shutil.copytree(1,2)'"):
            self.assertIn("space", deny(command) or "", command)
            self.assertIsNone(deny(command, {"PM_ALLOW_BULK": "yes"}), command)

    def test_over_the_limit_only_finishing_and_deleting_work(self):
        counts = {"over_limit": "Over."}
        for command in ("gcc a.c", "python x.py"):
            self.assertEqual(hook_policy.check_storage(command, counts, POLICY, {}, lambda: None), "Over.")
        for command in ("git commit -m x", "python tools/pm.py ask X y", "rm -rf out", "Remove-Item out -Recurse"):
            self.assertIsNone(hook_policy.check_storage(command, counts, POLICY, {}, lambda: None), command)

    def test_disk_is_measured_only_every_so_often(self):
        calls = []
        measure = lambda: calls.append(1) or "Over."  # noqa: E731
        every = POLICY["storage"]["hook_check_every_calls"]
        counts = {"tool_calls": every - 1}
        self.assertIsNone(hook_policy.check_storage("ls", counts, POLICY, {}, measure))
        self.assertEqual(calls, [])
        counts["tool_calls"] = every
        self.assertEqual(hook_policy.check_storage("ls", counts, POLICY, {}, measure), "Over.")
        self.assertEqual(calls, [1])


class Limits(Sandbox):
    def set_limits(self, **limits):
        path = os.path.join(self.root, "harness", "policy.json")
        with open(path, encoding="utf8") as f:
            policy = json.load(f)
        policy["storage"].update(limits)
        with open(path, "w", encoding="utf8") as f:
            json.dump(policy, f)

    def dispatch_dry(self):
        return subprocess.run([sys.executable, os.path.join(self.root, "tools", "dispatch.py"), "--dry-run"],
                              cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout

    def test_no_session_starts_over_the_limit_or_on_a_full_drive(self):
        self.assertIn("A-1 ready: engineer session", self.dispatch_dry())
        self.set_limits(project_hard_gib=0)
        out = self.dispatch_dry()
        self.assertIn("No session started", out)
        self.assertNotIn("engineer session", out)
        self.set_limits(project_hard_gib=100, min_drive_free_gib=10 ** 9)
        self.assertIn("No session started", self.dispatch_dry())

    def test_submit_refuses_large_files_and_oversized_worktrees(self):
        self.pm("start", "A-1")
        wt = self.worktree("A-1")
        self.commit_file("tests/regress/t.py", "assert 0\n", "test(A-1): x [red]", wt)
        with open(os.path.join(wt, "big.bin"), "wb") as f:
            f.write(b"x" * (2 * storage.MIB))
        self.git("add", "-A", cwd=wt)
        self.git("commit", "-qm", "feat(A-1): big", cwd=wt)
        out = self.pm("submit", "A-1", "--note", "n", cwd=wt).stdout
        self.assertIn("big.bin", out)
        self.assertIn("MiB", out)

        path = os.path.join(self.root, "harness", "policy.json")
        with open(path, encoding="utf8") as f:
            policy = json.load(f)
        policy["budgets"]["standard"]["disk_gib"] = 0
        with open(path, "w", encoding="utf8") as f:
            json.dump(policy, f)
        self.assertIn("worktree uses", self.pm("submit", "A-1", "--note", "n", cwd=wt).stdout)

    def test_hand_started_session_gets_the_active_tickets_limits(self):
        """No PM_ variables, as in a Codex session started by hand."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("PM_")}
        event = json.dumps({"session_id": "unit-hand", "tool_name": "Bash", "cwd": self.root,
                            "tool_input": {"command": "git clone x"}})
        hook = os.path.join(self.root, "harness", "hook_policy.py")

        def clone_decision():
            done = subprocess.run([sys.executable, hook], input=event, cwd=self.root, env=env,
                                  stdout=subprocess.PIPE, universal_newlines=True)
            return "deny" in done.stdout

        self.assertTrue(clone_decision())
        path = os.path.join(self.root, "work", "tickets", "A-1.md")
        with open(path, encoding="utf8") as f:
            text = f.read()
        with open(path, "w", encoding="utf8", newline="\n") as f:
            f.write(text.replace("state: ready", "state: doing\nallow_bulk: yes"))
        self.assertFalse(clone_decision())

    def test_missing_claude_stops_cleanly_and_leaves_the_ticket(self):
        self.pm("start", "A-1")
        wt = self.worktree("A-1")
        self.commit_file("src/a.py", "x = 1\n", "test(A-1): x [red]", wt)
        submitted = self.pm("submit", "A-1", "--note", "n", cwd=wt)
        self.assertEqual(submitted.returncode, 0, submitted.stdout)
        with tempfile.TemporaryDirectory() as empty:
            # A real claude on PATH would start a real, paid review of this test ticket.
            path = os.pathsep.join(d for d in os.environ["PATH"].split(os.pathsep) if not any(
                os.path.exists(os.path.join(d, tool)) for tool in ("claude.exe", "claude.cmd", "claude", "codex.exe", "codex.cmd", "codex")))
            env = dict(os.environ, APPDATA=empty, LOCALAPPDATA=empty, PM_ROLE="owner", PATH=path)
            done = subprocess.run([sys.executable, os.path.join(self.root, "tools", "dispatch.py")], cwd=self.root,
                                  env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("Could not find", done.stdout)
        self.assertEqual(self.state("A-1"), "review")

    def test_finding_the_project_without_git(self):
        with tempfile.TemporaryDirectory() as top:
            path = os.path.join(top, "proj", ".work", "T-1")
            os.makedirs(path)
            found = storage.main_root(path)
            self.assertEqual(os.path.normcase(found), os.path.normcase(os.path.join(top, "proj")))

    def test_run_wrapper_refuses_on_a_full_drive_and_trims_logs(self):
        self.set_limits(min_drive_free_gib=10 ** 9)
        done = subprocess.run([sys.executable, os.path.join(self.root, "tools", "run.py"), "--name", "t", "--",
                               sys.executable, "-c", "print(1)"], cwd=self.root, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(done.returncode, 3)
        self.assertIn("free", done.stdout)


OLD = 1000.0
BUILD = ("config.status", "Makefile")


def plant(root, ticket, state, approved="", trees=(), extra=()):
    """A ticket file and its shared folder; every planted file is old unless a test touches it."""
    tickets = os.path.join(root, "work", "tickets")
    os.makedirs(tickets, exist_ok=True)
    log = "- %s lead approve: merged\n" % approved if approved else ""
    with open(os.path.join(tickets, ticket + ".md"), "w", encoding="utf8", newline="\n") as f:
        f.write("---\nid: %s\nstate: %s\n---\nbody\n%s" % (ticket, state, log))
    for tree, markers in trees:
        path = os.path.join(root, ".work", "_shared", ticket, tree)
        os.makedirs(os.path.join(path, "gcc"))
        for name in markers:
            with open(os.path.join(path, name), "w") as f:
                f.write("x")
        with open(os.path.join(path, "gcc", "cc1"), "wb") as f:
            f.write(b"x" * storage.MIB)
        for dirpath, dirnames, filenames in os.walk(path, topdown=False):
            for name in filenames + dirnames:
                os.utime(os.path.join(dirpath, name), (OLD, OLD))
            os.utime(dirpath, (OLD, OLD))
    for name in extra:
        os.makedirs(os.path.join(root, ".work", "_shared", ticket, name))


class Collecting(unittest.TestCase):
    """Owner 2026-12-06: merged tickets' private build trees are garbage once nothing can reach
    them (review wf_16150ee0-dfc: the newest one is the head compiler, and wrappers embed paths)."""

    def collect(self, root, **kwargs):
        said = []
        freed = storage.collect(root, now=10.0 ** 6, out=said.append,
                                policy={"gc_keep_newest": 1, "gc_keep": ["S16"]}, **kwargs)
        return freed, said

    def test_only_unreachable_build_trees_of_merged_tickets_go(self):
        with tempfile.TemporaryDirectory() as root:
            shared = os.path.join(root, ".work", "_shared")
            plant(root, "S1", "done", "2026-12-01 10:00", [("gcc-build", BUILD)], extra=("census",))
            plant(root, "S2", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
            plant(root, "S3", "doing", "", [("gcc-build", BUILD)])
            plant(root, "S4", "done", "2026-12-01 10:00",
                  [("src", BUILD + (".git",)), ("tarball", BUILD + ("MAINTAINERS",)),
                   ("half", ("config.status",)), ("plain", ("Makefile",))])
            plant(root, "S5", "done", "2026-12-01 10:00", [("knc-build", BUILD)])
            plant(root, "S7", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
            plant(root, "S8", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
            plant(root, "S9", "done", "2026-12-02 10:00", [("gcc-build", BUILD)])
            plant(root, "S10", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
            plant(root, "S11", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
            plant(root, "S16", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
            # Unfinished work names S2 with backslashes and no _shared, S7 in a worktree note,
            # S8 inside a wrapper binary in its shared folder; S10 is in the lead's queue.
            plant(root, "T1", "todo")
            with open(os.path.join(root, "work", "tickets", "T1.md"), "a") as f:
                f.write("Use C:\\\\x\\\\.work\\\\_shared\\\\s2\\\\gcc-build\\\\gcc.\n")
            os.makedirs(os.path.join(root, ".work", "T1"))
            with open(os.path.join(root, ".work", "T1", "LEAD-REQUEST-1.md"), "w") as f:
                f.write("compare with S7/gcc-build/gcc/cc1\n")
            os.makedirs(os.path.join(shared, "T1", "bin"))
            with open(os.path.join(shared, "T1", "bin", "cc.exe"), "wb") as f:
                f.write(b"MZ\x00/S8/gcc-build\x00")
            os.makedirs(os.path.join(root, ".work", "_state"))
            with open(os.path.join(root, ".work", "_state", "lead-queue.txt"), "w") as f:
                f.write("python tools/card_run x.work/_shared/S10/gcc-build/a.out\n")
            # Done work naming S11 does not keep it; a top-level write keeps S5.
            with open(os.path.join(root, "work", "tickets", "S4.md"), "a") as f:
                f.write("S11/gcc-build\n")
            recent = os.path.join(shared, "S5", "knc-build", "config.log")
            with open(recent, "w") as f:
                f.write("x")
            os.utime(recent, (10.0 ** 6 - 600, 10.0 ** 6 - 600))
            os.makedirs(os.path.join(shared, "S1", "gcc-build.gc-7", "gcc"))

            freed, said = self.collect(root)

            gone = {t for t in ("S1", "S2", "S3", "S7", "S8", "S9", "S10", "S11", "S16")
                    if not os.path.isdir(os.path.join(shared, t, "gcc-build"))}
            self.assertEqual(gone, {"S1", "S11"}, said)
            self.assertFalse(os.path.exists(os.path.join(shared, "S1", "gcc-build.gc-7")))
            self.assertTrue(os.path.isdir(os.path.join(shared, "S1", "census")))
            for tree in ("src", "tarball", "half", "plain"):
                self.assertTrue(os.path.isdir(os.path.join(shared, "S4", tree)), tree)
            self.assertTrue(os.path.isdir(os.path.join(shared, "S5", "knc-build")), said)
            self.assertEqual(freed, 2 * (storage.MIB + 2))
            self.assertIn("kept _shared/S9/gcc-build: newest merged build (approved 2026-12-02 10:00)", said)

    def test_a_dry_run_removes_nothing_and_a_refused_rename_keeps_the_tree_whole(self):
        with tempfile.TemporaryDirectory() as root:
            plant(root, "S1", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
            plant(root, "S2", "done", "2026-12-02 10:00", [("gcc-build", BUILD)])
            tree = os.path.join(root, ".work", "_shared", "S1", "gcc-build")
            self.assertEqual(self.collect(root, dry_run=True)[0], storage.MIB + 2)
            self.assertTrue(os.path.isfile(os.path.join(tree, "gcc", "cc1")))
            real = os.rename

            def busy(src, dst):
                if src == tree:
                    raise PermissionError(13, "in use")
                return real(src, dst)

            with mock.patch.object(storage.os, "rename", side_effect=busy):
                freed, said = self.collect(root)
            self.assertEqual(freed, 0)
            self.assertTrue(os.path.isfile(os.path.join(tree, "gcc", "cc1")))
            self.assertTrue(any(line.startswith("kept _shared/S1/gcc-build: in use") for line in said), said)


class CollectingOnApprove(Sandbox):
    def test_approve_removes_an_older_merged_build_and_keeps_the_new_one(self):
        self.assertEqual(self.pm("start", "A-1").returncode, 0)
        wt = self.worktree("A-1")
        self.commit_file("src/a.py", "x = 1\n", "test(A-1): collect [red]", wt)
        self.assertEqual(self.pm("submit", "A-1", "--note", "n", cwd=wt).returncode, 0)
        plant(self.root, "O-1", "done", "2026-12-01 10:00", [("gcc-build", BUILD)])
        self.git("add", "-A")
        self.git("commit", "-qm", "old ticket")
        plant(self.root, "A-1", "review", "", [("gcc-build", BUILD)])
        self.git("checkout", "--", "work/tickets/A-1.md")
        done = self.pm("approve", "A-1", role="lead")
        self.assertEqual(done.returncode, 0, done.stdout)
        shared = os.path.join(self.root, ".work", "_shared")
        self.assertFalse(os.path.exists(os.path.join(shared, "O-1", "gcc-build")), done.stdout)
        self.assertTrue(os.path.isdir(os.path.join(shared, "A-1", "gcc-build")), done.stdout)


if __name__ == "__main__":
    unittest.main()
