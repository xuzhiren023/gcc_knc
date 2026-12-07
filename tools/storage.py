#!/usr/bin/env python3
"""Measure and limit this project's disk use. Hard links count once.

    python tools/storage.py          where the space is, against the limits
    python tools/storage.py --prune  remove old logs, worktrees of finished tickets, and build trees
                                     of merged tickets that nothing can still reach (see collect)
    python tools/storage.py --gc-dry-run   list what collect would remove and why the rest stays

Limits are in harness/policy.json. Pruning touches only those three things; pm.py approve also runs
collect after each merge.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

GIB = 2 ** 30
MIB = 2 ** 20


def tree_size(path, seen=None):
    """Bytes under PATH. Only large files are checked for hard links, which keeps this fast."""
    seen = set() if seen is None else seen
    total = 0
    stack = [path]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                    continue
                size = entry.stat(follow_symlinks=False).st_size
                if size >= MIB:
                    # DirEntry.stat does not fill these fields on Windows.
                    info = os.lstat(entry.path)
                    if info.st_nlink > 1:
                        key = (info.st_dev, info.st_ino)
                        if key in seen:
                            continue
                        seen.add(key)
                total += size
            except OSError:
                pass
    return total


def main_root(cwd=None):
    out = subprocess.run(["git", "worktree", "list", "--porcelain"], cwd=cwd, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, universal_newlines=True).stdout
    for line in out.splitlines():
        if line.startswith("worktree "):
            return os.path.normpath(line[len("worktree "):])
    # Git is not always on PATH in agent shells. A ticket worktree is at <root>/.work/<ticket>.
    path = os.path.normpath(cwd or os.getcwd())
    parent = os.path.dirname(path)
    return os.path.dirname(parent) if os.path.basename(parent) == ".work" else path


def work_area(root):
    """Ticket worktrees, the shared build area and agent state. Git-ignored, and inside the
    project folder so that Codex's sandbox can write to it."""
    return os.path.join(root, ".work")


def state_dir(root):
    return os.path.join(work_area(root), "_state")


def worktree(root, ticket_id):
    return os.path.join(work_area(root), ticket_id)


def active_ticket(root):
    """Fields of the ticket being worked on, for sessions the dispatcher did not start."""
    tickets = os.path.join(root, "work", "tickets")
    if not os.path.isdir(tickets):
        return {}
    for name in sorted(os.listdir(tickets)):
        with open(os.path.join(tickets, name), encoding="utf8") as f:
            front = f.read().split("---\n")[1] if name.endswith(".md") else ""
        fields = dict(line.split(": ", 1) for line in front.splitlines() if ": " in line)
        if fields.get("state") == "doing":
            return fields
    return {}


def shared_area(root):
    return os.path.join(work_area(root), "_shared")


# Each GCC lane has its own checkout and build tree. Dispatch sets KNC_GCC_SLOT for gcc2 through gcc5.
GCC_SLOTS = {"1": ("gcc", "gcc-build"), "2": ("gcc-2", "gcc-build-2"),
             "3": ("gcc-3", "gcc-build-3"), "4": ("gcc-4", "gcc-build-4"),
             "5": ("gcc-5", "gcc-build-5")}


def gcc_slot(slot=None):
    slot = str(slot or os.environ.get("KNC_GCC_SLOT") or "1")
    if slot not in GCC_SLOTS:
        raise ValueError("KNC_GCC_SLOT must be 1, 2, 3, 4 or 5, not %r" % slot)
    return slot


def gcc_tree(root, slot=None):
    return os.path.join(shared_area(root), GCC_SLOTS[gcc_slot(slot)][0])


def gcc_build_dir(root, slot=None, private=True):
    """The build tree for SLOT. KNC_GCC_BUILD names a ticket's private build of its own slot
    (owner 2026-11-30: a sandboxed engineer builds there, since it cannot replace outputs in the
    shared tree); it never redirects another slot, and private=False always gives the shared tree."""
    own = os.environ.get("KNC_GCC_BUILD")
    if private and own and gcc_slot(slot) == gcc_slot():
        return own
    return os.path.join(shared_area(root), GCC_SLOTS[gcc_slot(slot)][1])


def project_bytes(root):
    return tree_size(root)


def load_policy(root):
    with open(os.path.join(root, "harness", "policy.json"), encoding="utf8") as f:
        return json.load(f)


def write_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path + ".tmp", "w", encoding="utf8") as f:
            json.dump(data, f)
        os.replace(path + ".tmp", path)
    finally:
        if os.path.exists(path + ".tmp"):
            os.remove(path + ".tmp")


def read_json(path):
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def cache_path(root):
    return os.path.join(state_dir(root), "storage-cache.json")


def _lock_path(root):
    return os.path.join(state_dir(root), "storage-measure.lock")


def measure(root, policy=None):
    """Walk the repository and record its size in the cache. Return bytes."""
    used = project_bytes(root)
    write_json_atomic(cache_path(root), {"at": time.time(), "bytes": used})
    return used


def _alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _start_measure(root):
    """Start one detached measurement unless one is running (lock file holding its PID)."""
    lock = _lock_path(root)
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                with open(lock) as f:
                    pid = int(f.read().strip() or 0)
                age = time.time() - os.path.getmtime(lock)
                held = (_alive(pid) or age < 60) and age < 3600
            except (OSError, ValueError):
                held = False
            if held:
                return
            try:
                os.remove(lock)
            except OSError:
                return
            continue
        os.close(fd)
        try:
            flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0
            child = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--measure"], cwd=root,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=flags, start_new_session=os.name != "nt")
            with open(lock, "w") as f:
                f.write(str(child.pid))
        except OSError:
            os.remove(lock)
        return


def check(root, policy, fast=False):
    """Return (level, message), where level is ok, soft or hard. A cache younger than
    storage.cache_minutes (default 30) replaces the walk. FAST never walks: a missing or stale cache
    gives the old value, or none, and starts one background measurement."""
    limits = policy["storage"]
    free = shutil.disk_usage(root).free / GIB
    if free < limits["min_drive_free_gib"]:
        return "hard", "The drive has %.0f GiB free; the project stops below %d GiB." % (free, limits["min_drive_free_gib"])
    cached = read_json(cache_path(root))
    fresh = "bytes" in cached and time.time() - cached.get("at", 0) < limits.get("cache_minutes", 30) * 60
    note = ""
    if fresh:
        used = cached["bytes"] / GIB
    elif fast:
        _start_measure(root)
        if "bytes" not in cached:
            return "ok", "The project size is not measured yet (a measurement has started)."
        used = cached["bytes"] / GIB
        note = " (measured %s)" % time.strftime("%H:%M", time.localtime(cached.get("at", 0)))
    else:
        used = measure(root) / GIB
    if used >= limits["project_hard_gib"]:
        return "hard", "The project uses %.1f GiB; the limit is %d GiB.%s" % (used, limits["project_hard_gib"], note)
    if used >= limits["project_soft_gib"]:
        return "soft", "The project uses %.1f GiB; it stops at %d GiB.%s" % (used, limits["project_hard_gib"], note)
    return "ok", "The project uses %.1f GiB of %d GiB.%s" % (used, limits["project_hard_gib"], note)


def prune_logs(state_dir, keep_mb):
    """Delete the oldest logs until they fit in KEEP_MB. Return bytes freed."""
    logs = os.path.join(state_dir, "logs")
    if not os.path.isdir(logs):
        return 0
    files = sorted((e for e in os.scandir(logs) if e.is_file()), key=lambda e: e.stat().st_mtime, reverse=True)
    kept = freed = 0
    for entry in files:
        size = entry.stat().st_size
        if kept + size <= keep_mb * MIB:
            kept += size
        else:
            os.remove(entry.path)
            freed += size
    return freed


def finished_worktrees(root):
    """Worktrees whose ticket is done. These should already be gone."""
    tickets = os.path.join(root, "work", "tickets")
    area = work_area(root)
    if not os.path.isdir(area):
        return []
    found = []
    for name in os.listdir(area):
        ticket = os.path.join(tickets, name + ".md")
        if not name.startswith("_") and os.path.exists(ticket):
            with open(ticket, encoding="utf8") as f:
                if re.search(r"^state: done$", f.read(), re.M):
                    found.append(os.path.join(area, name))
    return found


# Garbage collection of private build trees (owner, 2026-12-06: "if the build tree is taking space
# for any ticket that has been successfully merged, we need to remove it ... like garbage
# collection"). A merged ticket's GCC build tree can be rebuilt from git. Its results, prefixes,
# logs and card evidence are never touched. Review wf_16150ee0-dfc: the newest merged build is
# often the head compiler that later tickets are told to use, and unfinished work can reach a
# tree through wrapper binaries or scripts, so a tree goes only when nothing can still reach it.
GC_RECENT_MINUTES = 60
GC_ROOTS = ("tools", "tests", "harness")
SCAN_LIMIT = 4 * MIB
# Files a later job can use a compiler through: scripts, lists, notes and wrapper programs. Logs,
# assembly, objects and dumps only record past runs.
SCAN_SUFFIXES = {"", ".sh", ".py", ".ps1", ".bat", ".cmd", ".txt", ".md", ".json", ".files", ".list",
                 ".mk", ".cfg", ".ini", ".toml", ".yaml", ".yml", ".exe", ".c", ".cc", ".f90"}


def ticket_fields(root, ticket_id):
    path = os.path.join(root, "work", "tickets", ticket_id + ".md")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf8", errors="replace") as f:
        text = f.read().replace("\r\n", "\n")
    parts = text.split("---\n")
    front = parts[1] if len(parts) > 2 else ""
    fields = dict(line.split(": ", 1) for line in front.splitlines() if ": " in line)
    approved = re.findall(r"^- (\d{4}-\d\d-\d\d \d\d:\d\d) \S+ approve", text, re.M)
    fields["_approved"] = approved[-1] if approved else ""
    return fields


def _plain_dir(path):
    """A real folder: not a symlink, not a junction or other reparse point."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    if os.path.islink(path) or getattr(info, "st_file_attributes", 0) & 0x400:
        return False
    return os.path.isdir(path)


def build_trees(folder):
    """Top-level folders of FOLDER that are configured GCC build trees: they hold config.status
    and a Makefile, and are not a source checkout (no .git, no MAINTAINERS)."""
    found = []
    try:
        with os.scandir(folder) as entries:
            names = [entry.path for entry in entries]
    except OSError:
        return found
    for path in names:
        if not _plain_dir(path) or ".gc-" in os.path.basename(path):
            continue
        has = lambda name: os.path.lexists(os.path.join(path, name))
        if has("config.status") and has("Makefile") and not has(".git") and not has("MAINTAINERS"):
            found.append(path)
    return sorted(found)


def newest_write(tree):
    """Latest modification time of anything in TREE (a build may still be writing into it)."""
    newest = 0.0
    stack = [tree]
    while stack:
        folder = stack.pop()
        try:
            newest = max(newest, os.lstat(folder).st_mtime)
            with os.scandir(folder) as entries:
                for entry in entries:
                    info = entry.stat(follow_symlinks=False)
                    newest = max(newest, info.st_mtime)
                    if entry.is_dir(follow_symlinks=False) and not entry.is_symlink():
                        stack.append(entry.path)
        except OSError:
            continue
    return newest


def _normal(data):
    """Bytes with every run of slashes and backslashes made one '/', lower-cased."""
    return re.sub(rb"[\\/]+", b"/", data).lower()


def _texts_under(folder, limit=SCAN_LIMIT, skip=()):
    """Contents of every file under FOLDER smaller than LIMIT, binaries included (wrappers embed
    paths)."""
    stack = [folder]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                listed = list(entries)
        except OSError:
            continue
        for entry in listed:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if ".gc-" not in entry.name and entry.name != ".git" and entry.path not in skip:
                        stack.append(entry.path)
                elif (os.path.splitext(entry.name)[1].lower() in SCAN_SUFFIXES
                      and entry.stat(follow_symlinks=False).st_size < limit):
                    with open(entry.path, "rb") as f:
                        yield entry.path, f.read()
            except OSError:
                continue


def _label(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _worktree_own_files(tree):
    """LEAD-*.md notes, untracked files, and files the branch changed against main."""
    if not os.path.isdir(tree):
        return []
    own = [os.path.join(tree, name) for name in os.listdir(tree) if name.startswith("LEAD-")]
    for args in (["ls-files", "-o", "--exclude-standard"], ["diff", "--name-only", "main...HEAD"],
                 ["diff", "--name-only"]):
        done = subprocess.run(["git", "-C", tree] + args, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, universal_newlines=True)
        own += [os.path.join(tree, line) for line in done.stdout.splitlines() if line.strip()]
    return sorted(set(path for path in own if os.path.isfile(path)))


def live_references(root):
    """(who, normalized bytes) for everything that unfinished work could use a build tree through:
    every ticket not done, its worktree and its shared folder (scripts and wrapper binaries), the
    lead's card queue, and the tracked tools, tests and harness."""
    tickets = os.path.join(root, "work", "tickets")
    unfinished = []
    if os.path.isdir(tickets):
        for name in sorted(os.listdir(tickets)):
            if name.endswith(".md"):
                fields = ticket_fields(root, name[:-3]) or {}
                if fields.get("state") != "done":
                    unfinished.append(name[:-3])
                    with open(os.path.join(tickets, name), "rb") as f:
                        yield "work/tickets/" + name, _normal(f.read())
    for ticket in unfinished:
        shared = os.path.join(shared_area(root), ticket)
        if os.path.isdir(shared):
            for path, data in _texts_under(shared, skip=set(build_trees(shared))):
                yield _label(root, path), _normal(data)
        # A worktree is a full checkout; only its notes and what the ticket added or changed are its own.
        tree = worktree(root, ticket)
        for path in _worktree_own_files(tree):
            try:
                if os.path.getsize(path) < SCAN_LIMIT:
                    with open(path, "rb") as f:
                        yield _label(root, path), _normal(f.read())
            except OSError:
                continue
    queue = os.path.join(state_dir(root), "lead-queue.txt")
    if os.path.isfile(queue):
        with open(queue, "rb") as f:
            yield ".work/_state/lead-queue.txt", _normal(f.read())
    for top in GC_ROOTS:
        for path, data in _texts_under(os.path.join(root, top)):
            yield os.path.relpath(path, root).replace(os.sep, "/"), _normal(data)


def remove_tree(path):
    """Rename PATH aside, then delete it. Return (removed, failed paths). A tree whose rename is
    refused is in use (Windows keeps open files and running programs from moving) and stays whole."""
    aside = path + ".gc-%d" % os.getpid()
    try:
        os.rename(path, aside)
    except OSError as error:
        return False, [str(error)]
    failed = []

    def retry(func, target, _info):
        try:
            os.chmod(target, 0o700)
            func(target)
        except OSError:
            failed.append(target)

    long_path = aside
    if os.name == "nt" and not aside.startswith("\\\\?\\"):
        long_path = "\\\\?\\" + os.path.abspath(aside)
    shutil.rmtree(long_path, onerror=retry)
    if os.path.lexists(aside) and not failed:
        failed.append(aside)
    return True, failed


def collect(root, dry_run=False, now=None, out=print, policy=None):
    """Remove the build trees of done tickets that nothing can still reach. Return bytes freed.
    Kept: the newest merged build(s) (gc_keep_newest, the head compiler later tickets use), trees
    of tickets in gc_keep, trees named ("<ticket>/<tree>" or "_shared/<ticket>/") by unfinished work
    or tracked tools, trees written in the last GC_RECENT_MINUTES, and trees in use."""
    policy = policy if policy is not None else load_policy(root).get("storage", {})
    keep_newest = int(policy.get("gc_keep_newest", 1))
    excluded = set(policy.get("gc_keep", []))
    now = now if now is not None else time.time()
    area = shared_area(root)
    if not os.path.isdir(area):
        return 0
    freed = 0
    candidates = []
    for name in sorted(os.listdir(area)):
        folder = os.path.join(area, name)
        if not _plain_dir(folder):
            continue
        for leftover in sorted(os.listdir(folder)):
            path = os.path.join(folder, leftover)
            if ".gc-" in leftover and _plain_dir(path):
                size = tree_size(path)
                if dry_run:
                    out("would finish removing _shared/%s/%s" % (name, leftover))
                else:
                    shutil.rmtree(path, ignore_errors=True)
                    out("finished removing _shared/%s/%s" % (name, leftover))
                freed += size - (0 if dry_run else tree_size(path))
        fields = ticket_fields(root, name)
        if not fields or fields.get("state") != "done" or name in excluded:
            continue
        for tree in build_trees(folder):
            candidates.append((fields["_approved"], name, tree))
    if not candidates:
        return freed
    newest = sorted(candidates, reverse=True)[:keep_newest]
    references = list(live_references(root))
    for approved, ticket, tree in candidates:
        name = "_shared/%s/%s" % (ticket, os.path.basename(tree))
        if (approved, ticket, tree) in newest:
            out("kept %s: newest merged build (approved %s)" % (name, approved or "?"))
            continue
        exact = ("%s/%s" % (ticket, os.path.basename(tree))).lower().encode()
        folder = ("_shared/%s/" % ticket).lower().encode()
        users = sorted({who for who, data in references if exact in data or folder in data})
        if users:
            out("kept %s: named by %s" % (name, ", ".join(users[:8]) + (" ..." if len(users) > 8 else "")))
            continue
        if newest_write(tree) >= now - GC_RECENT_MINUTES * 60:
            out("kept %s: written in the last %d minutes" % (name, GC_RECENT_MINUTES))
            continue
        size = tree_size(tree)
        if dry_run:
            out("would remove %s (%.2f GiB)" % (name, size / GIB))
            freed += size
            continue
        moved, failed = remove_tree(tree)
        if not moved:
            out("kept %s: in use (%s)" % (name, failed[0]))
        elif failed:
            out("partly removed %s: %d paths remain, first %s; the next run retries" % (name, len(failed), failed[0]))
            freed += size - tree_size(tree + ".gc-%d" % os.getpid())
        else:
            out("removed %s (%.2f GiB)" % (name, size / GIB))
            freed += size
    return freed


def report(root, policy):
    seen = set()
    rows = [("Git history", tree_size(os.path.join(root, ".git"), seen))]
    tracked = sum(tree_size(e.path, seen) if e.is_dir(follow_symlinks=False) else e.stat().st_size
                  for e in os.scandir(root) if e.name not in (".git", ".work"))
    rows.append(("Main checkout", tracked))
    area = work_area(root)
    if os.path.isdir(area):
        for entry in os.scandir(area):
            labels = {"_shared": "Shared build area", "_state": "Agent logs"}
            label = labels.get(entry.name, "Worktree " + entry.name)
            rows.append((label, tree_size(entry.path, seen)))
    for label, size in sorted(rows, key=lambda r: -r[1]):
        print("%8.2f GiB  %s" % (size / GIB, label))
    print("Free on this drive: %.0f GiB" % (shutil.disk_usage(root).free / GIB))
    measure(root)
    print(check(root, policy)[1])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prune", action="store_true")
    parser.add_argument("--gc-dry-run", action="store_true")
    parser.add_argument("--measure", action="store_true", help="refresh the size cache (background use)")
    args = parser.parse_args(argv)
    root = main_root()
    if args.measure:
        try:
            measure(root)
        finally:
            try:
                os.remove(_lock_path(root))
            except OSError:
                pass
        return 0
    policy = load_policy(root)
    if args.gc_dry_run:
        print("collect would free %.2f GiB" % (collect(root, dry_run=True) / GIB))
        return 0
    if args.prune:
        freed = prune_logs(state_dir(root), policy["storage"]["logs_keep_mb"])
        print("Old logs removed: %.1f MiB" % (freed / MIB))
        for path in finished_worktrees(root):
            subprocess.run(["git", "worktree", "remove", "--force", path], cwd=root)
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
            print("Removed finished worktree: " + path)
        print("Build trees removed: %.2f GiB" % (collect(root) / GIB))
    report(root, policy)
    return 0


if __name__ == "__main__":
    sys.exit(main())
