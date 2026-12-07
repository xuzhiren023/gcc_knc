#!/usr/bin/env python3
"""The project board. Tickets in work/tickets/ are the only channel between agents.

Engineer:  start ID | commit ID -m M | red ID --note N | submit ID --note N [--override WHY] | ask ID TEXT
Lead:      approve ID [--note N] | changes ID TEXT | answer ID TEXT | defer ID TEXT | resume ID TEXT
Owner:     decide ID TEXT
Anyone:    board | status | show ID | inbox | usage | escalate ID TEXT
"""
import argparse
import contextlib
import datetime
import functools
import json
import os
import re
import subprocess
import sys
import time

import status
import storage

STATES_ACTIVE = ("doing", "red-review", "review", "changes", "blocked")
ROLES = {"engineer", "lead", "owner"}


class Refused(Exception):
    pass


_lock_depth = 0


@contextlib.contextmanager
def board_lock(root):
    """One board change at a time, so two dispatcher lanes never race in git. Re-entrant per process."""
    global _lock_depth
    if _lock_depth:
        _lock_depth += 1
        try:
            yield
        finally:
            _lock_depth -= 1
        return
    path = os.path.join(storage.state_dir(root), "board.lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    deadline = time.monotonic() + float(os.environ.get("PM_LOCK_WAIT", "900"))

    def wait_busy():
        if time.monotonic() >= deadline:
            raise Refused("the board is busy: %s is held by another pm or dispatcher process. "
                          "If none is running, it was left by a crash; remove it." % path)
        time.sleep(0.2)

    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError):
            # A sandboxed session killed mid-command leaves its lock behind (three times on 2026-11-12).
            if _lock_holder_gone(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
                else:
                    continue
            wait_busy()
    os.write(fd, str(os.getpid()).encode("ascii"))
    os.close(fd)
    _lock_depth = 1
    try:
        yield
    finally:
        _lock_depth = 0
        while True:
            try:
                os.remove(path)
                break
            except PermissionError:
                wait_busy()


def _lock_holder_gone(path):
    """True only when the lock names a process that certainly no longer exists; any doubt keeps the lock."""
    try:
        with open(path, encoding="ascii") as f:
            # Dispatcher locks add a start time after the PID line.
            pid = int(f.readline().strip())
    except (OSError, ValueError):
        return False  # being written, or unreadable: wait as before
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except OSError:
            return False
        return False
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if handle:
        code = ctypes.c_ulong()
        alive = kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) == 0 or code.value == 259  # STILL_ACTIVE
        kernel32.CloseHandle(handle)
        return not alive
    return ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER: no such process; access denied means alive


def lane_of(ticket):
    """gcc tickets share one GCC checkout and build; a ticket that only uses the build says lane: gcc."""
    return ticket.fields.get("lane") or ("gcc" if ticket.fields.get("gcc") == "yes" else "tools")


def gcc_slot(ticket):
    """Lanes gcc2 through gcc5 use their matching checkout and build; other lanes use slot 1."""
    return {"gcc2": "2", "gcc3": "3", "gcc4": "4", "gcc5": "5"}.get(lane_of(ticket), "1")


def run_git(*args, cwd=None, check=True, ticket=None):
    if ticket is not None:
        path = require_ticket_worktree(ticket.board, ticket)
        if canonical_path(cwd) != canonical_path(path):
            raise Refused("git cwd is not the ticket worktree")
    # Git emits UTF-8 (notes and diffs may hold non-ASCII text); Windows would decode with its ANSI code page.
    result = subprocess.run(("git",) + args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True, encoding="utf-8", errors="replace")
    if check and result.returncode != 0:
        raise Refused("git %s failed:\n%s" % (" ".join(args), result.stdout.strip()[:800]))
    return result.stdout.strip()


def canonical_path(path):
    return os.path.normcase(os.path.realpath(path))


def require_ticket_worktree(board, ticket):
    """Never let Git discover a parent repository through a missing ticket checkout."""
    path = board.worktree(ticket)
    if board.load(ticket.id).state == "done":
        raise Refused(ticket.id + " is done; its worktree cannot be used again")
    error = "ticket folder must be a registered worktree of this repository on " + ticket.fields["branch"]
    if not os.path.isdir(path):
        raise Refused(error + ": " + path)
    top = run_git("rev-parse", "--show-toplevel", cwd=path, check=False)
    records = run_git("worktree", "list", "--porcelain", "-z", cwd=board.root).split("\0\0")
    registered = False
    for record in records:
        fields = dict(field.split(" ", 1) for field in record.split("\0") if " " in field)
        if fields.get("worktree") and canonical_path(fields["worktree"]) == canonical_path(path):
            registered = fields.get("branch") == "refs/heads/" + ticket.fields["branch"]
            break
    if canonical_path(top) != canonical_path(path) or not registered or \
            run_git("branch", "--show-current", cwd=path) != ticket.fields["branch"]:
        raise Refused(error + ": " + path)
    return path


def main_checkout():
    """The first worktree is the main checkout, wherever this runs from."""
    for line in run_git("worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            return line[len("worktree "):]
    raise Refused("not in a git repository")


class Board:
    def __init__(self):
        self.root = main_checkout()
        self.dir = os.path.join(self.root, "work", "tickets")
        with open(os.path.join(self.root, "harness", "policy.json"), encoding="utf8") as f:
            self.policy = json.load(f)

    def ids(self):
        if not os.path.isdir(self.dir):
            return []
        return sorted(name[:-3] for name in os.listdir(self.dir) if name.endswith(".md"))

    def tickets(self):
        return [self.load(ticket_id) for ticket_id in self.ids()]

    def load(self, ticket_id):
        path = os.path.join(self.dir, ticket_id + ".md")
        if not os.path.exists(path):
            raise Refused("no ticket " + ticket_id)
        with open(path, encoding="utf8") as f:
            text = f.read()
        match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
        if not match:
            raise Refused(ticket_id + " has no front matter")
        fields = dict(line.split(": ", 1) if ": " in line else (line.rstrip(":"), "")
                      for line in match.group(1).splitlines())
        return Ticket(self, ticket_id, fields, match.group(2))

    def budget(self, ticket):
        budget = dict(self.policy["budgets"][ticket.fields.get("depth", "standard")])
        # The lead can raise these on a ticket: many small test files, sessions lost to harness faults, or owner-granted room.
        for limit in ("new_test_files", "sessions", "input_tokens"):
            if ticket.fields.get(limit):
                budget[limit] = int(ticket.fields[limit])
        # Owner, 2026-11-14: a research ticket can ask for maximum reasoning effort.
        if ticket.fields.get("effort"):
            budget["effort"] = ticket.fields["effort"]
        return budget

    def worktree(self, ticket):
        return storage.worktree(self.root, ticket.id)

    def state_dir(self):
        path = storage.state_dir(self.root)
        os.makedirs(path, exist_ok=True)
        return path


class Ticket:
    def __init__(self, board, ticket_id, fields, body):
        self.board, self.id, self.fields, self.body = board, ticket_id, fields, body

    @property
    def state(self):
        return self.fields["state"]

    def deps(self):
        return [d.strip() for d in self.fields.get("deps", "").split(",") if d.strip()]

    def save(self, verb, entry=None):
        with board_lock(self.board.root):
            self._save(verb, entry)

    def _save(self, verb, entry):
        if entry:
            today = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            role = os.environ.get("PM_ROLE", "engineer")
            self.body = self.body.rstrip("\n") + "\n\n- %s %s %s: %s\n" % (today, role, verb, entry)
        path = os.path.join(self.board.dir, self.id + ".md")
        front = "\n".join("%s: %s" % item for item in self.fields.items())
        with open(path, "w", encoding="utf8", newline="\n") as f:
            f.write("---\n%s\n---\n%s" % (front, self.body))
        root = self.board.root
        paths = [path]
        try:
            paths.append(status.write(self.board, next_action(self.board)))
        except Exception as problem:  # The status page must never stop the work.
            print("Status page not updated: %s" % problem)
        run_git("add", "--", *paths, cwd=root)
        run_git("commit", "-q", "-m", "pm: %s %s -> %s" % (self.id, verb, self.state), "--", *paths, cwd=root)
        line = status.update_line(self)
        print("PM update: " + line)
        if self.state in status.NOTIFY_STATES:
            try:
                status.notify("GCC-KNC", line)
            except OSError:
                pass


def require_role(*allowed):
    role = os.environ.get("PM_ROLE", "engineer")
    if role not in ROLES:
        raise Refused("unknown PM_ROLE " + role)
    if role not in allowed:
        raise Refused("this action belongs to the %s, not the %s" % (" or ".join(allowed), role))


def require_state(ticket, *allowed):
    if ticket.state not in allowed:
        raise Refused("%s is in state %s; expected %s" % (ticket.id, ticket.state, " or ".join(allowed)))


def limit_text(board, text):
    limit = board.policy["note_max_chars"]
    if len(text) > limit:
        raise Refused("note is %d characters; the limit is %d. Point to the log path instead of quoting it."
                      % (len(text), limit))
    return " ".join(text.split())


def next_action(board, lane=None):
    """Who should act next, and on what: (role, ticket) or None. Finish before starting.
    With a lane, only that lane's tickets count, and the WIP limit applies per lane."""
    tickets = board.tickets()
    done = {t.id for t in tickets if t.state == "done"}
    if lane:
        tickets = [t for t in tickets if lane_of(t) == lane]
    for states, role in ((("review", "red-review", "blocked"), "lead"), (("changes", "doing"), "engineer")):
        for ticket in tickets:
            if ticket.state in states:
                return role, ticket
    active = sum(t.state in STATES_ACTIVE for t in tickets)
    if active >= board.policy["wip_limit"]:
        return None
    for ticket in tickets:
        if ticket.state == "ready" and all(d in done for d in ticket.deps()):
            return "engineer", ticket
    return None


def added_lines(diff):
    current = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("+") and current:
            yield current, line[1:]


def gcc_current_branch(board, ticket):
    path = storage.gcc_tree(board.root, gcc_slot(ticket))
    if ticket.fields.get("gcc") != "yes" or not os.path.exists(os.path.join(path, ".git")):
        return None
    return run_git("branch", "--show-current", cwd=path)


def gcc_checkout(board, ticket, allow_dirty=False):
    """WIP is one per tree: a GCC checkout may belong only to this ticket, or be idle on knc or detached.
    The second tree is a git worktree of the first (its .git is a file), so both share knc."""
    if ticket.fields.get("gcc") != "yes":
        return None
    path = storage.gcc_tree(board.root, gcc_slot(ticket))
    if not os.path.exists(os.path.join(path, ".git")):
        raise Refused("GCC checkout missing: " + path)
    if not allow_dirty and run_git("status", "--porcelain", cwd=path):
        raise Refused("uncommitted changes in the GCC checkout")
    branch = run_git("branch", "--show-current", cwd=path)
    if branch not in ("knc", "", ticket.fields["branch"]):
        raise Refused("GCC checkout is on another branch: " + branch)
    return path


def free_knc(gcc):
    """Detach any other GCC tree that has knc checked out, so knc can move or be checked out here.
    Detaching changes no file, and a tree left on knc while knc moves would look dirty."""
    here = os.path.normcase(os.path.realpath(gcc))
    tree = None
    for line in run_git("worktree", "list", "--porcelain", cwd=gcc).splitlines():
        if line.startswith("worktree "):
            tree = line[len("worktree "):]
        elif line == "branch refs/heads/knc" and os.path.normcase(os.path.realpath(tree)) != here:
            run_git("checkout", "-q", "--detach", cwd=tree)


def merge_clean(cwd, ref, *options, integration="main", git=None):
    """Abort our failed merge and report conflicts before any board update can stage them."""
    git = git or run_git
    try:
        git("merge", *options, ref, cwd=cwd)
    except Refused as error:
        paths = git("diff", "--name-only", "--diff-filter=U", cwd=cwd)
        merge_head = git("rev-parse", "--git-path", "MERGE_HEAD", cwd=cwd)
        if os.path.exists(os.path.join(cwd, merge_head)):
            git("merge", "--abort", cwd=cwd)
        if git("status", "--porcelain", cwd=cwd):
            raise Refused("merge failed; checkout is not clean after abort: " + cwd) from error
        raise Refused("merge refused (%s): %s; ask the lead to merge %s into the ticket branch.\n%s"
                      % (cwd, paths or "no conflicting paths", integration, error)) from error


def submit_problems(board, ticket, cwd):
    """Return (hard problems, budget problems) for this branch against main."""
    git = functools.partial(run_git, ticket=ticket)
    policy = board.policy
    budget = board.budget(ticket)
    hard, soft = [], []
    if git("status", "--porcelain", cwd=cwd):
        hard.append("uncommitted changes in the worktree")
    base = git("merge-base", "main", "HEAD", cwd=cwd)
    try:
        git("merge-tree", "--write-tree", "--name-only", "main", "HEAD", cwd=cwd)
    except Refused as error:
        # Exits nonzero on conflict; --name-only lists the conflicted paths, then CONFLICT messages.
        detail = str(error)
        paths = []
        for line in detail.splitlines()[1:]:
            if not line.strip() or line.startswith(("CONFLICT", "Auto-merging", "fatal:")):
                if paths:
                    break
                continue
            if len(line) != 40 or " " in line:
                paths.append(line)
        if "CONFLICT" in detail:
            hard.append("branch conflicts with current main" + (": " + ", ".join(dict.fromkeys(paths)) if paths else ""))
        else:
            hard.append("could not check merge with current main: " + detail)
    subjects = git("log", "--format=%s", base + "..HEAD", cwd=cwd).splitlines()
    gcc = gcc_checkout(board, ticket)
    gcc_diff = "knc..." + ticket.fields["branch"] if gcc else None
    if gcc:
        subjects += run_git("log", "--format=%s", "knc.." + ticket.fields["branch"], cwd=gcc).splitlines()
        # GCC changes require lead integration; engineers cannot write worktree git metadata.
        if subprocess.call(["git", "merge-base", "--is-ancestor", "knc", ticket.fields["branch"]], cwd=gcc,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
            hard.append("the GCC branch lacks the current knc head: ask the lead to merge knc into the ticket branch")
    if not subjects:
        hard.append("no commits on this branch")
    if ticket.fields.get("type", "code") == "code" and not any("[red]" in s for s in subjects):
        hard.append("no [red] test commit: this is test-driven work")

    names = git("diff", "--name-status", base + "...HEAD", cwd=cwd).splitlines()
    new_tests = 0
    for line in names:
        parts = line.split("\t")
        status, path = parts[0], parts[-1]
        # The lead may open one protected folder to one ticket with allow_protected (comma list of prefixes).
        allowed = [p.strip() for p in ticket.fields.get("allow_protected", "").split(",") if p.strip()]
        if (any(path.startswith(p) or path == p for p in policy["protected_paths"])
                and not any(path.startswith(a) for a in allowed)):
            hard.append("protected path changed: %s (raise it with ask)" % path)
        is_new = status.startswith("A")
        if is_new and re.search(policy["receipt_files"], path):
            hard.append("receipt-style file added: %s (put one short note on the ticket instead)" % path)
        if is_new and any(path.startswith(p) for p in policy["test_paths"]):
            new_tests += 1

    limits = policy["storage"]
    total_bytes = 0
    for line in names:
        parts = line.split("\t")
        if parts[0].startswith(("A", "M", "R", "C")):
            size = int(git("cat-file", "-s", "HEAD:" + parts[-1], cwd=cwd))
            total_bytes += size
            if size > limits["max_file_mb"] * storage.MIB:
                hard.append("%s is %.1f MiB; the limit is %d MiB. Large data stays out of git."
                            % (parts[-1], size / storage.MIB, limits["max_file_mb"]))
    if total_bytes > limits["max_diff_mb"] * storage.MIB:
        hard.append("this change adds %.1f MiB of files; the limit is %d MiB"
                    % (total_bytes / storage.MIB, limits["max_diff_mb"]))
    worktree_gib = storage.tree_size(cwd) / storage.GIB
    if worktree_gib > budget["disk_gib"]:
        hard.append("the worktree uses %.1f GiB; the budget is %d GiB. Delete build outputs first."
                    % (worktree_gib, budget["disk_gib"]))

    test_added = code_added = 0
    for line in git("diff", "--numstat", base + "...HEAD", cwd=cwd).splitlines():
        added, removed, path = line.split("\t", 2)
        if added == "-":
            continue
        if any(path.startswith(p) for p in policy["test_paths"]):
            test_added += int(added)
        else:
            code_added += int(added) + int(removed)
    if gcc:
        for line in run_git("diff", "--numstat", gcc_diff, cwd=gcc).splitlines():
            added, removed, _ = line.split("\t", 2)
            if added != "-":
                code_added += int(added) + int(removed)
    if test_added + code_added > budget["changed_lines"]:
        soft.append("%d changed lines; the budget is %d, so split the ticket"
                    % (test_added + code_added, budget["changed_lines"]))
    if new_tests > budget["new_test_files"]:
        soft.append("%d new test files; the budget is %d" % (new_tests, budget["new_test_files"]))
    if test_added >= policy["test_ratio_min_lines"] and test_added > policy["test_to_code_ratio"] * max(code_added, 1):
        soft.append("%d test lines for %d code lines; test the acceptance criteria, not every path"
                    % (test_added, code_added))

    hash_rx = re.compile(policy["hash_in_diff"], re.I)
    # A ticket whose deliverable hashes payloads names those paths in hash_ok, set by the lead (S11-01).
    hash_ok = re.compile(ticket.fields["hash_ok"]) if ticket.fields.get("hash_ok") else None
    for path, text in added_lines(git("diff", "-U0", base + "...HEAD", cwd=cwd)):
        if hash_rx.search(text) and not (hash_ok and hash_ok.search(path)):
            hard.append("hashing added in %s: %s" % (path, text.strip()[:80]))
            break
    return hard, soft


def cmd_start(board, args):
    require_role("engineer")
    ticket = board.load(args.id)
    require_state(ticket, "ready", "changes", "doing")
    if ticket.state == "ready":
        action = next_action(board, lane_of(ticket))
        if action is None or action[1].id != ticket.id:
            raise Refused("%s cannot start now: its dependencies or the WIP limit prevent it" % ticket.id)
    path = board.worktree(ticket)
    os.makedirs(storage.shared_area(board.root), exist_ok=True)
    branch = ticket.fields.setdefault("branch", "%s/%s" % (ticket.fields.get("sprint", "s0"), ticket.id))
    if os.path.isdir(path):
        require_ticket_worktree(board, ticket)
    # Resuming keeps this ticket's own uncommitted GCC work; any other checkout must be clean.
    gcc = gcc_checkout(board, ticket, allow_dirty=gcc_current_branch(board, ticket) == branch)
    if gcc:
        exists = run_git("branch", "--list", branch, cwd=gcc)
        target = (branch,) if exists else ("-b", branch, "knc")
        run_git("checkout", "-q", *target, cwd=gcc)
    if not os.path.isdir(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        exists = run_git("branch", "--list", branch, cwd=board.root)
        target = (path, branch) if exists else ("-b", branch, path)
        run_git("worktree", "add", "-q", *target, cwd=board.root)
    require_ticket_worktree(board, ticket)
    if ticket.state != "doing":
        ticket.fields["state"] = "doing"
        ticket.save("start")
    print("worktree: " + path)


def cmd_commit(board, args):
    """Commit the worktree or shared GCC. Codex's sandbox protects .git and exempts only plain commands, so
    git add or git commit inside a longer script fails."""
    require_role("engineer")
    ticket = board.load(args.id)
    require_state(ticket, "doing")
    worktree = board.worktree(ticket)
    if args.gcc:
        worktree = gcc_checkout(board, ticket, allow_dirty=True)
        if worktree is None:
            raise Refused("--gcc requires a gcc: yes ticket")
        if not run_git("branch", "--list", "knc", cwd=worktree):
            run_git("branch", "knc", "releases/gcc-16.2.0", cwd=worktree)
        branch = ticket.fields["branch"]
        if run_git("branch", "--show-current", cwd=worktree) in ("knc", ""):
            exists = run_git("branch", "--list", branch, cwd=worktree)
            target = (branch,) if exists else ("-b", branch, "knc")
            run_git("checkout", "-q", *target, cwd=worktree)
    git = run_git if args.gcc else functools.partial(run_git, ticket=ticket)
    git("add", "-A", cwd=worktree)
    if not git("status", "--porcelain", cwd=worktree):
        raise Refused("nothing to commit")
    git("commit", "-q", "-m", args.message, cwd=worktree)
    print(git("log", "-1", "--format=%h %s", cwd=worktree))


def cmd_red(board, args):
    require_role("engineer")
    ticket = board.load(args.id)
    require_state(ticket, "doing")
    ticket.fields["state"] = "red-review"
    ticket.fields["head"] = run_git("rev-parse", "--short", "HEAD", cwd=board.worktree(ticket), ticket=ticket)
    ticket.save("red", limit_text(board, args.note))
    print("%s is waiting for the lead to approve the failing tests" % ticket.id)


def cmd_submit(board, args):
    require_role("engineer")
    ticket = board.load(args.id)
    require_state(ticket, "doing")
    note = limit_text(board, args.note)
    if ticket.fields.get("depth") == "deep" and ticket.fields.get("red_approved") != "yes" \
            and ticket.fields.get("type", "code") == "code":
        raise Refused("deep ticket: run pm.py red and wait for approval first")
    worktree = board.worktree(ticket)
    hard, soft = submit_problems(board, ticket, worktree)
    if soft and not args.override:
        hard += soft
    if hard:
        tail = ("\nBudget items are soft: if the lead has approved the size, resubmit with --override '<reason>'."
                if soft and not args.override else "")
        raise Refused("submit refused:\n  - " + "\n  - ".join(hard) + tail)
    if soft:
        note += " | OVER BUDGET (%s): %s" % ("; ".join(soft), args.override)
    ticket.fields["state"] = "review"
    ticket.fields["head"] = run_git("rev-parse", "--short", "HEAD", cwd=worktree, ticket=ticket)
    if ticket.fields.get("gcc") == "yes":
        ticket.fields["gcc_head"] = run_git("rev-parse", ticket.fields["branch"], cwd=gcc_checkout(board, ticket))
    ticket.save("submit", note)
    print("%s submitted at %s. End this session." % (ticket.id, ticket.fields["head"]))


def machine_check(worktree, slot="1", *, ticket=None):
    """Run the branch's own T0 before it can merge, so approval never rests on a report alone.
    T0 uses the GCC build of the ticket's slot."""
    checks = []
    if os.path.exists(os.path.join(worktree, "tools", "check")):
        env = dict(os.environ, KNC_GCC_SLOT=slot)
        checks.append(("tools/check t0", [sys.executable, os.path.join("tools", "check"), "t0"], env))
    card_paths = ("tools/card_run", "tools/card_run_remote.sh", "tools/claude-pin.c",
                  "tools/claude-unpack.c")
    if run_git("diff", "--name-only", "main...HEAD", "--", *card_paths, cwd=worktree, ticket=ticket):
        env = os.environ.copy()
        python = sys.executable
        if sys.platform != "cygwin":
            try:
                with open(os.path.join(worktree, "toolchain", "manifest.json"), encoding="utf8") as f:
                    tc = os.path.join(storage.main_root(worktree), json.load(f)["root"])
            except (OSError, ValueError, KeyError) as error:
                raise Refused("not merged: cannot locate Cygwin card test runtime: %s" % error)
            env["PATH"] = os.pathsep.join(os.path.join(tc, p) for p in ("cross/bin", "cygwin/bin")) + \
                os.pathsep + env.get("PATH", "")
            python = os.path.join(tc, "cygwin", "bin", "python3.12.exe")
        checks.append(("Cygwin tests/tools/test_card_*.py",
                       [python, "tools/run.py", "--name", "approve-card", "--inputs", "tools", "tests/tools",
                        "--", "python3.12.exe", "-m", "unittest", "discover", "-s", "tests/tools",
                        "-p", "test_card_*.py"], env))
    note = ""
    for label, command, env in checks:
        if ticket is not None:
            require_ticket_worktree(ticket.board, ticket)
        try:
            done = subprocess.run(command, cwd=worktree, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                                  errors="replace", timeout=1200)
        except subprocess.TimeoutExpired:
            # T0's tests/regress reached ~600 s by 2026-11-06 (S5-10/S5-11 host models); 20 minutes until it is split.
            raise Refused("not merged: %s ran past 20 minutes. Use pm.py changes." % label)
        except OSError as error:
            raise Refused("not merged: %s could not run: %s" % (label, error))
        if done.returncode != 0:
            raise Refused("not merged: %s failed. Use pm.py changes.\n%s" % (label, done.stdout[-1500:]))
        note += " Machine check: %s passed." % label
    return note


def cmd_approve(board, args):
    with contextlib.ExitStack() as locks:
        locks.enter_context(board_lock(board.root))
        require_role("lead", "owner")
        ticket = board.load(args.id)
        require_state(ticket, "review", "red-review")
        if ticket.state == "red-review":
            ticket.fields.update(state="doing", red_approved="yes")
            ticket.save("approve-red", limit_text(board, args.note or "tests approved"))
            print(ticket.id + ": failing tests approved")
            return
        branch = ticket.fields["branch"]
        worktree = require_ticket_worktree(board, ticket)
        git = functools.partial(run_git, ticket=ticket)
        note = limit_text(board, args.note or "merged")
        message = "Merge %s: %s" % (ticket.id, ticket.fields.get("title", ""))
        gcc = gcc_checkout(board, ticket)
        if run_git("status", "--porcelain", cwd=board.root) or \
                run_git("branch", "--show-current", cwd=board.root) != "main":
            raise Refused("main checkout must be clean and on main before merging a ticket")
        if git("status", "--porcelain", cwd=worktree) or \
                git("branch", "--show-current", cwd=worktree) != branch:
            raise Refused("ticket worktree must be clean and on " + branch)
        if gcc and run_git("rev-parse", branch, cwd=gcc) != ticket.fields.get("gcc_head"):
            raise Refused("GCC branch moved since submit; submit again before approval")
        checked_main = run_git("rev-parse", "HEAD", cwd=board.root)
        host_head = run_git("rev-parse", "HEAD", cwd=worktree, ticket=ticket)
        if gcc:
            gcc_head = run_git("rev-parse", branch, cwd=gcc)
            previous = run_git("branch", "--show-current", cwd=gcc)
            run_git("checkout", "-q", branch, cwd=gcc)
        try:
            merge_clean(worktree, "main", "--no-edit", git=git)
            if gcc:
                merge_clean(gcc, "knc", "--no-edit", integration="knc")
            locks.close()
            try:
                note += machine_check(worktree, gcc_slot(ticket), ticket=ticket)
            finally:
                locks.enter_context(board_lock(board.root))
            require_state(board.load(ticket.id), "review")
            require_ticket_worktree(board, ticket)
            changed = run_git("log", "--format=", "--name-only", checked_main + "..HEAD", cwd=board.root)
            if any(path and not (path.startswith("work/") or path == "STATUS.md")
                   for path in changed.splitlines()):
                raise Refused("main changed during approval checks; approve again")
        except Refused:
            # Keep submitted branch tips retryable if either integration or the check fails.
            git("reset", "--hard", host_head, cwd=worktree)
            if gcc:
                run_git("reset", "--hard", gcc_head, cwd=gcc)
                run_git("checkout", "-q", previous, cwd=gcc)
            raise
        if gcc:
            main_head = run_git("rev-parse", "HEAD", cwd=board.root)
            knc_head = run_git("rev-parse", "knc", cwd=gcc)
            # When knc is an ancestor the merge tree is the branch tree. Build the commit and move
            # knc without a merge, so checkout rewrites no file (a rewrite forces a GCC rebuild).
            ancestor = subprocess.call(["git", "merge-base", "--is-ancestor", "knc", branch], cwd=gcc,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
            fast = False
            free_knc(gcc)
            # A batch-check or test-only ticket's branch may carry no GCC commit: nothing to merge.
            if run_git("rev-parse", branch, cwd=gcc) == knc_head:
                fast = True
            elif ancestor:
                merge = run_git("commit-tree", branch + "^{tree}", "-p", "knc", "-p", branch,
                                "-m", message, cwd=gcc)
                run_git("update-ref", "refs/heads/knc", merge, knc_head, cwd=gcc)
                fast = True
            run_git("checkout", "-q", "knc", cwd=gcc)
            try:
                if not fast:
                    merge_clean(gcc, branch, "--no-ff", "-q", "-m", message, integration="knc")
                merge_clean(board.root, branch, "--no-ff", "-q", "-m", message)
            except Refused:
                # Both checkouts were clean. Restore both integration tips and clear conflicts.
                run_git("reset", "--hard", main_head, cwd=board.root)
                run_git("reset", "--hard", knc_head, cwd=gcc)
                run_git("checkout", "-q", previous, cwd=gcc)
                raise
        else:
            merge_clean(board.root, branch, "--no-ff", "-q", "-m", message)
        try:
            require_ticket_worktree(board, ticket)
            run_git("worktree", "remove", "--force", worktree, cwd=board.root)
        except (Refused, OSError) as error:
            leftover = "leftover worktree folder %s: %s" % (worktree, error)
            note += " | " + leftover
            print(leftover)
        ticket.fields["state"] = "done"
        ticket.save("approve", note)
        print(ticket.id + ": approved and merged")
    # Owner 2026-12-06: merged tickets' private build trees are garbage once nothing can reach them.
    # Outside the board lock, and never able to undo the merge above.
    try:
        storage.collect(board.root)
    except Exception as problem:
        print("Build-tree collection skipped: %s" % problem)


def cmd_changes(board, args):
    require_role("lead", "owner")
    ticket = board.load(args.id)
    require_state(ticket, "review", "red-review")
    rounds = int(ticket.fields.get("rounds", "0")) + 1
    ticket.fields["rounds"] = str(rounds)
    if rounds > board.policy["max_review_rounds"]:
        ticket.fields.update(state="owner", resume="changes")
        ticket.save("escalate", "over %d review rounds: %s" % (board.policy["max_review_rounds"], args.text))
        print(ticket.id + ": too many review rounds, sent to the owner")
        return
    ticket.fields["state"] = "changes"
    ticket.save("changes", args.text)
    print(ticket.id + ": changes requested")


def cmd_ask(board, args):
    require_role("engineer")
    ticket = board.load(args.id)
    require_state(ticket, "doing", "changes")
    ticket.fields["state"] = "blocked"
    ticket.save("ask", limit_text(board, args.text))
    print("%s is waiting for an answer. End this session." % ticket.id)


def cmd_answer(board, args):
    require_role("lead", "owner")
    ticket = board.load(args.id)
    require_state(ticket, "blocked")
    ticket.fields["state"] = "doing"
    ticket.save("answer", args.text)
    print(ticket.id + ": answered")


def cmd_escalate(board, args):
    ticket = board.load(args.id)
    if ticket.state in ("done", "owner"):
        raise Refused("%s is already %s" % (ticket.id, ticket.state))
    ticket.fields.update(state="owner", resume=ticket.state)
    ticket.save("escalate", limit_text(board, args.text))
    print(ticket.id + ": sent to the owner")


def cmd_defer(board, args):
    """A scripted lead hands a ticket to the interactive lead (card run, hand commit, harness change), not to
    the owner, whose inbox is for the owner's decisions (2026-11-12: S10-12 and S11-01 landed there twice)."""
    require_role("lead")
    ticket = board.load(args.id)
    if ticket.state in ("done", "owner", "lead"):
        raise Refused("%s is already %s" % (ticket.id, ticket.state))
    ticket.fields.update(state="lead", resume=ticket.state)
    ticket.save("defer", limit_text(board, args.text))
    print(ticket.id + ": waits for the interactive lead")


def cmd_resume(board, args):
    require_role("lead")
    ticket = board.load(args.id)
    require_state(ticket, "lead")
    ticket.fields["state"] = ticket.fields.pop("resume", "doing")
    ticket.save("resume", args.text)
    print("%s: back to %s" % (ticket.id, ticket.state))


def cmd_decide(board, args):
    require_role("owner")
    ticket = board.load(args.id)
    require_state(ticket, "owner")
    ticket.fields["state"] = ticket.fields.pop("resume", "doing")
    ticket.save("decide", args.text)
    print("%s: decision recorded, back to %s" % (ticket.id, ticket.state))


def cmd_board(board, _args):
    tickets = board.tickets()
    action = next_action(board)
    for ticket in tickets:
        print("%-7s %-10s %-8s %s" % (ticket.id, ticket.state, ticket.fields.get("depth", ""),
                                      ticket.fields.get("title", "")))
    print("\nNext: " + ("%s on %s" % (action[0], action[1].id) if action else "nothing can move"))
    waiting = [t.id for t in tickets if t.state == "owner"]
    if waiting:
        print("Waiting for the owner: " + ", ".join(waiting))
    lead = [t.id for t in tickets if t.state == "lead"]
    if lead:
        print("Waiting for the interactive lead: " + ", ".join(lead))


def cmd_status(board, _args):
    print(status.write(board, next_action(board)))


def cmd_show(board, args):
    ticket = board.load(args.id)
    print("\n".join("%s: %s" % item for item in ticket.fields.items()))
    print(ticket.body)


def cmd_inbox(board, _args):
    waiting = [t for t in board.tickets() if t.state == "owner"]
    if not waiting:
        print("Nothing needs the owner.")
    for ticket in waiting:
        entries = [line for line in ticket.body.splitlines() if line.startswith("- 2")]
        print("%s %s\n  %s" % (ticket.id, ticket.fields.get("title", ""), entries[-1] if entries else ""))


def cmd_usage(board, _args):
    path = os.path.join(board.state_dir(), "ledger.jsonl")
    totals = {}
    if os.path.exists(path):
        with open(path, encoding="utf8") as f:
            for line in f:
                entry = json.loads(line)
                item = totals.setdefault((entry["ticket"], entry["role"]), [0, 0, 0])
                item[0] += 1
                item[1] += entry.get("input_tokens", 0)
                item[2] += entry.get("output_tokens", 0)
    print("%-7s %-9s %8s %14s %10s" % ("ticket", "role", "sessions", "input tokens", "output"))
    for (ticket, role), (count, tokens_in, tokens_out) in sorted(totals.items()):
        print("%-7s %-9s %8d %14d %10d" % (ticket, role, count, tokens_in, tokens_out))
    for agent, (count, tokens_in) in sorted(status.hand_usage(board.root).items()):
        print("%-7s %-9s %8d %14d" % ("by hand", agent, count, tokens_in))


def parser():
    top = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = top.add_subparsers(dest="action")
    sub.required = True

    def add(name, func, *params):
        cmd = sub.add_parser(name)
        cmd.set_defaults(func=func)
        for param, kwargs in params:
            cmd.add_argument(param, **kwargs)

    ident = ("id", {})
    add("board", cmd_board)
    add("inbox", cmd_inbox)
    add("usage", cmd_usage)
    add("status", cmd_status)
    add("show", cmd_show, ident)
    add("start", cmd_start, ident)
    add("commit", cmd_commit, ident, ("--gcc", {"action": "store_true"}),
        ("-m", {"dest": "message", "required": True}))
    add("red", cmd_red, ident, ("--note", {"required": True}))
    add("submit", cmd_submit, ident, ("--note", {"required": True}), ("--override", {}))
    add("approve", cmd_approve, ident, ("--note", {}))
    for name, func in (("changes", cmd_changes), ("ask", cmd_ask), ("answer", cmd_answer),
                       ("escalate", cmd_escalate), ("decide", cmd_decide),
                       ("defer", cmd_defer), ("resume", cmd_resume)):
        add(name, func, ident, ("text", {}))
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        board = Board()
        if args.func in (cmd_board, cmd_inbox, cmd_show, cmd_approve):
            args.func(board, args)
        else:
            with board_lock(board.root):
                args.func(board, args)
    except Refused as refusal:
        print("REFUSED: %s" % refusal, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
