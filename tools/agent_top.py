#!/usr/bin/env python3
"""Local monitor: Claude Code sessions, Claude subagents and Codex runs on this host, with CPU, memory and run time.

Windows, Python 3.8+, standard library only. Read-only: it reads the process table and the metadata files Claude Code
keeps under ~/.claude (session registry, subagent sidecar files, the first record of a subagent transcript for its
start time). It never opens key files and never shows prompt or transcript text.

    python tools/agent_top.py            serve the page on http://127.0.0.1:8765
    python tools/agent_top.py --once     print one text table and exit
    python tools/agent_top.py --json     print one JSON snapshot and exit
"""
import argparse
import ctypes
import datetime
import glob
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# --- Windows process collector -------------------------------------------------------------------------------------
# One NtQuerySystemInformation call returns every process with its parent, start time, CPU time and memory, whoever
# owns it and without opening a handle. Checked field by field against Win32_Process on the Z840 (2026-11-18).

SYSTEM_PROCESS_INFORMATION, SYSTEM_PROCESS_ID_INFORMATION, PROCESS_COMMAND_LINE = 5, 0x58, 60
QUERY_LIMITED = 0x1000
LENGTH_MISMATCH, BUFFER_TOO_SMALL, BUFFER_OVERFLOW = 0xC0000004, 0xC0000023, 0x80000005
EPOCH_AS_FILETIME = 116444736000000000   # 1970-01-01 in 100 ns ticks since 1601
TICK = 1e-7


class UnicodeString(ctypes.Structure):
    _fields_ = [("Length", ctypes.c_ushort), ("MaximumLength", ctypes.c_ushort), ("Buffer", ctypes.c_void_p)]


class ProcessInformation(ctypes.Structure):
    """SYSTEM_PROCESS_INFORMATION up to PrivatePageCount; pointer-sized fields keep the layout right on 32-bit too."""
    _fields_ = [
        ("NextEntryOffset", ctypes.c_ulong), ("NumberOfThreads", ctypes.c_ulong),
        ("WorkingSetPrivateSize", ctypes.c_longlong), ("HardFaultCount", ctypes.c_ulong),
        ("NumberOfThreadsHighWatermark", ctypes.c_ulong), ("CycleTime", ctypes.c_ulonglong),
        ("CreateTime", ctypes.c_longlong), ("UserTime", ctypes.c_longlong), ("KernelTime", ctypes.c_longlong),
        ("ImageName", UnicodeString), ("BasePriority", ctypes.c_long),
        ("UniqueProcessId", ctypes.c_void_p), ("InheritedFromUniqueProcessId", ctypes.c_void_p),
        ("HandleCount", ctypes.c_ulong), ("SessionId", ctypes.c_ulong), ("UniqueProcessKey", ctypes.c_void_p),
        ("PeakVirtualSize", ctypes.c_size_t), ("VirtualSize", ctypes.c_size_t), ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t), ("PrivatePageCount", ctypes.c_size_t),
    ]


class ProcessIdInformation(ctypes.Structure):
    _fields_ = [("ProcessId", ctypes.c_void_p), ("ImageName", UnicodeString)]


class FileTime(ctypes.Structure):
    _fields_ = [("low", ctypes.c_ulong), ("high", ctypes.c_ulong)]


class MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                                "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]


if os.name == "nt":
    _ntdll = ctypes.WinDLL("ntdll")
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32")
    _query_system = _ntdll.NtQuerySystemInformation
    _query_system.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    _query_system.restype = ctypes.c_ulong
    _query_process = _ntdll.NtQueryInformationProcess
    _query_process.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong,
                               ctypes.POINTER(ctypes.c_ulong)]
    _query_process.restype = ctypes.c_ulong
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t),
                                                 ctypes.POINTER(ctypes.c_size_t)]
    _kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MemoryStatus)]
    _kernel32.GetSystemTimes.argtypes = [ctypes.POINTER(FileTime)] * 3
    _kernel32.GetActiveProcessorCount.argtypes = [wintypes.WORD]
    _kernel32.GetActiveProcessorCount.restype = wintypes.DWORD
    _kernel32.QueryDosDeviceW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
    _shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    _shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)

_buffer_hint = 1 << 20


def snapshot():
    """{pid: process} for every process: pid, ppid, name, create_time (Unix seconds), cpu_time (user + kernel seconds),
    rss (working set), private_ws (private working set, Task Manager's "Memory"), in bytes."""
    global _buffer_hint
    size, needed = _buffer_hint, ctypes.c_ulong(0)
    while True:
        buffer = (ctypes.c_char * size)()
        status = _query_system(SYSTEM_PROCESS_INFORMATION, buffer, size, ctypes.byref(needed))
        if status == 0:
            break
        if status not in (LENGTH_MISMATCH, BUFFER_TOO_SMALL):
            raise OSError("NtQuerySystemInformation failed: NTSTATUS 0x%08X" % status)
        size = max(size, needed.value) + (1 << 16)   # the list can grow between the two calls
    _buffer_hint = max(1 << 16, needed.value + needed.value // 4)
    out, offset, entry_size = {}, 0, ctypes.sizeof(ProcessInformation)
    while offset + entry_size <= size:
        entry = ProcessInformation.from_buffer(buffer, offset)
        pid, name = entry.UniqueProcessId or 0, entry.ImageName
        out[pid] = {
            "pid": pid, "ppid": entry.InheritedFromUniqueProcessId or 0,
            "name": ctypes.wstring_at(name.Buffer, name.Length // 2) if name.Buffer and name.Length else "",
            "create_time": (entry.CreateTime - EPOCH_AS_FILETIME) * TICK if entry.CreateTime else 0.0,
            "cpu_time": (entry.UserTime + entry.KernelTime) * TICK,
            "rss": entry.WorkingSetSize, "private_ws": entry.WorkingSetPrivateSize,
        }
        if not entry.NextEntryOffset:
            break
        offset += entry.NextEntryOffset
    return out


def cmdline(pid):
    """A process's command line, or None when it cannot be read (another user's process, or it has exited)."""
    handle = _kernel32.OpenProcess(QUERY_LIMITED, False, int(pid))
    if not handle:
        return None
    try:
        size, needed = 2048, ctypes.c_ulong(0)
        for _ in range(4):
            buffer = (ctypes.c_char * size)()
            status = _query_process(handle, PROCESS_COMMAND_LINE, buffer, size, ctypes.byref(needed))
            if status == 0:
                text = UnicodeString.from_buffer(buffer)
                return ctypes.wstring_at(text.Buffer, text.Length // 2) if text.Buffer and text.Length else ""
            if status not in (LENGTH_MISMATCH, BUFFER_TOO_SMALL, BUFFER_OVERFLOW) or needed.value <= size:
                return None
            size = needed.value + 64
        return None
    finally:
        _kernel32.CloseHandle(handle)


_devices = {}


def image_path(pid):
    """Full path of a process's program as a drive path, "" if unknown. Needs no handle, so it also works for
    processes of the Codex sandbox user, whose command lines cannot be read."""
    text = ctypes.create_unicode_buffer(1024)
    info = ProcessIdInformation()
    info.ProcessId = pid
    info.ImageName.MaximumLength = 2048
    info.ImageName.Buffer = ctypes.cast(text, ctypes.c_void_p).value
    if _query_system(SYSTEM_PROCESS_ID_INFORMATION, ctypes.byref(info), ctypes.sizeof(info), None) != 0:
        return ""
    path = text.value[:info.ImageName.Length // 2]
    for attempt in range(2):
        for device, drive in _devices.items():
            if path.lower().startswith(device.lower() + "\\"):
                return drive + path[len(device):]
        if attempt == 0:   # \Device\HarddiskVolume3 -> C:
            target = ctypes.create_unicode_buffer(512)
            for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                if _kernel32.QueryDosDeviceW(letter + ":", target, 512):
                    _devices[target.value] = letter + ":"
    return path


def affinity(pid):
    """(process mask, system mask) of logical CPUs the process may run on, or None when it cannot be read."""
    handle = _kernel32.OpenProcess(QUERY_LIMITED, False, int(pid))
    if not handle:
        return None
    try:
        own, machine = ctypes.c_size_t(), ctypes.c_size_t()
        if not _kernel32.GetProcessAffinityMask(handle, ctypes.byref(own), ctypes.byref(machine)):
            return None
        return own.value, machine.value
    finally:
        _kernel32.CloseHandle(handle)


def system():
    """Logical CPUs, physical memory, and machine CPU seconds since boot (kernel includes idle)."""
    memory = MemoryStatus()
    memory.dwLength = ctypes.sizeof(MemoryStatus)
    idle, kernel, user = FileTime(), FileTime(), FileTime()
    if not _kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)) or not _kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        raise ctypes.WinError(ctypes.get_last_error())
    seconds = lambda value: ((value.high << 32) | value.low) * TICK
    return {"logical_cpus": _kernel32.GetActiveProcessorCount(0xFFFF) or os.cpu_count() or 1,
            "mem_total": memory.ullTotalPhys, "mem_available": memory.ullAvailPhys,
            "cpu_times": {"idle": seconds(idle), "kernel": seconds(kernel), "user": seconds(user)}}


PS_ROW = re.compile(r"^[A-Z]?\s*(\d+)\s+(\d+)\s+\d+\s+(\d+)\s", re.M)   # PID PPID PGID WINPID


def cygwin_parents(ps_programs):
    """{Windows pid: parent's Windows pid} from each Cygwin or MSYS runtime's own process table.

    When a Cygwin program execs another one, Windows records as parent a stub that exits at once, so most of a
    build (make, sh, g++, cc1) has no living Windows parent. The runtime still knows the real parent."""
    links = {}
    for program in ps_programs:
        try:
            done = subprocess.run([program, "-l", "-a"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=3, creationflags=0x08000000)   # no console window
        except (OSError, subprocess.SubprocessError):
            continue
        rows = PS_ROW.findall(done.stdout.decode("utf8", "replace"))
        windows_pid = {pid: int(winpid) for pid, _, winpid in rows}
        for pid, parent, winpid in rows:
            if parent != pid and parent in windows_pid:
                links[int(winpid)] = windows_pid[parent]
    return links


# --- Command lines --------------------------------------------------------------------------------------------------

def split_args(command_line):
    """Split a Windows command line the way the C runtime does."""
    if not command_line:
        return []
    count = ctypes.c_int()
    argv = _shell32.CommandLineToArgvW(command_line, ctypes.byref(count))
    if not argv:
        return []
    try:
        return [argv[i] for i in range(count.value)]
    finally:
        _kernel32.LocalFree(argv)


def read_flags(argv, valued):
    """({flag: first value or True, flag + '[]': every value}, positional arguments) of argv[1:].
    A flag listed in `valued` takes the next argument, so the prompt after -p is never read as options."""
    found, positional, i = {}, [], 1
    while i < len(argv):
        arg = argv[i]
        if arg.startswith("--") and "=" in arg:
            key, value = arg.split("=", 1)
            found.setdefault(key, value)
            found.setdefault(key + "[]", []).append(value)
        elif arg in valued and i + 1 < len(argv) and not (valued[arg] == "optional" and argv[i + 1].startswith("-")):
            found.setdefault(arg, argv[i + 1])
            found.setdefault(arg + "[]", []).append(argv[i + 1])
            i += 1
        elif arg.startswith("-") and len(arg) > 1:
            found.setdefault(arg, True)
        else:
            positional.append(arg)
        i += 1
    return found, positional


CLAUDE_VALUED = dict.fromkeys(
    ["--model", "--effort", "--output-format", "--input-format", "--allowedTools", "--allowed-tools",
     "--disallowedTools", "--add-dir", "--permission-prompt-tool", "--permission-mode", "--session-id",
     "--system-prompt", "--append-system-prompt", "--mcp-config", "--settings", "--max-turns", "--agents",
     "--fallback-model", "--setting-sources", "--plugin-dir"], "required")
CLAUDE_VALUED.update({"-p": "optional", "--print": "optional", "-r": "optional", "--resume": "optional",
                      "-c": "optional"})
CODEX_VALUED = dict.fromkeys(["-m", "--model", "-C", "--cd", "-c", "--config", "-s", "--sandbox", "-p", "--profile",
                              "-a", "--ask-for-approval", "--remote", "--environment-id", "--concurrent-requests",
                              "--output-schema", "-o", "--output-last-message", "--color", "-i", "--image",
                              "--add-dir", "--enable", "--disable", "--local-provider"], "required")
CODEX_HEADLESS = {"exec", "e", "review"}
CODEX_SERVICE = {"app-server", "exec-server", "mcp-server", "mcp", "proto", "cloud", "responses-api-proxy"}
CODEX_KNOWN = CODEX_HEADLESS | CODEX_SERVICE | {"resume", "fork", "login", "logout", "apply", "completion",
                                                "sandbox", "debug", "features", "help"}
TICKET = re.compile(r"\b[A-Z]{1,3}\d{1,3}-\d{1,3}\b")


def text_flag(flags, *names):
    for name in names:
        if isinstance(flags.get(name), str):
            return flags[name]
    return ""


def base(path):
    return re.split(r"[\\/]", path.rstrip("\\/"))[-1] if path else ""


def folder_key(path):
    """A path in the form used to compare folders: backslashes, lower case, trailing separator."""
    return os.path.normcase(os.path.normpath(path)).rstrip("\\") + "\\" if path else ""


def is_claude_cli(name, argv):
    """Claude Code itself, not the desktop app (Electron Claude.exe and its --type= helper processes)."""
    if not argv:
        return False
    lowered = name.lower()
    if lowered in ("claude.exe", "claude"):
        # Claude Code runs its bundled ripgrep as claude.exe with argv[0] "rg": a helper, charged to its session.
        if base(argv[0]).lower() not in ("claude.exe", "claude"):
            return False
        helper = any(arg.startswith("--type=") for arg in argv[1:3])
        desktop = re.search(r"[\\/](app(-[^\\/]+)?|AnthropicClaude)[\\/]claude\.exe$", argv[0], re.I)
        return not helper and not desktop
    if lowered in ("node.exe", "node", "bun.exe", "bun"):
        return any(re.search(r"[\\/]@anthropic-ai[\\/]claude-code[\\/]|[\\/]claude-code[\\/]cli\.js$", arg, re.I)
                   for arg in argv[1:3])
    return False


def describe_claude(argv):
    flags, _ = read_flags(argv, CLAUDE_VALUED)
    prompt = flags.get("-p", flags.get("--print"))
    ticket = TICKET.search(prompt) if isinstance(prompt, str) else None
    # Only a ticket id and who the prompt addresses are taken from a prompt; its text is never shown.
    return {"model": text_flag(flags, "--model"), "effort": text_flag(flags, "--effort"),
            "resume": text_flag(flags, "--resume", "--session-id"), "headless": prompt is not None,
            "ticket": ticket.group(0) if ticket else "",
            "lead": isinstance(prompt, str) and bool(re.match(r"\s*You are the tech lead\b", prompt))}


def describe_codex(name, argv):
    """None unless this is the codex binary; else its role ('exec', 'service' or 'interactive') and labels."""
    if name.lower() not in ("codex.exe", "codex") or not argv:
        return None
    flags, positional = read_flags(argv, CODEX_VALUED)
    # Only a fixed subcommand word is kept: the first argument of an interactive session is its prompt.
    command = positional[0] if positional and positional[0] in CODEX_KNOWN else ""
    role = "exec" if command in CODEX_HEADLESS else "service" if command in CODEX_SERVICE else "interactive"
    effort = ""
    for setting in flags.get("-c[]", []) + flags.get("--config[]", []):
        match = re.match(r"model_reasoning_effort\s*=\s*[\\\"']*([\w-]+)", setting)
        if match:
            effort = match.group(1)
    worktree = text_flag(flags, "-C", "--cd")
    project = re.match(r"(.*?)[\\/]\.work[\\/][^\\/]+[\\/]?$", worktree)
    return {"role": role, "command": command, "model": text_flag(flags, "-m", "--model"), "effort": effort,
            "worktree": worktree, "ticket": base(worktree), "project": project.group(1) if project else ""}


# --- Claude Code's own metadata -------------------------------------------------------------------------------------

FILETIME_EPOCH = 11644473600   # seconds between 1601-01-01 and 1970-01-01
SLACK = 2.0                    # seconds between writes that belong to one event
QUIET = 1800                   # a running subagent that wrote nothing for this long is flagged, not dropped


def claude_home():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def read_json(path):
    try:
        with open(path, encoding="utf8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def modified(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def session_registry(home, procs):
    """{pid: registry entry} for ~/.claude/sessions/<pid>.json files whose process is the one that wrote them.
    Files outlive a killed session, and one session id can have several, so the start time must match."""
    live = {}
    for path in glob.glob(os.path.join(home, "sessions", "*.json")):
        stem = os.path.basename(path)[:-5]
        if not stem.isdigit() or int(stem) not in procs:
            continue
        entry = read_json(path)
        try:
            started = int(entry["procStart"]) * TICK - FILETIME_EPOCH
        except (TypeError, KeyError, ValueError):
            continue
        if abs(started - procs[int(stem)]["create_time"]) < 0.01:
            live[int(stem)] = entry
    return live


_first_records = {}


def first_record(path):
    """(session id, start time) from the first record of a subagent transcript; the prompt in it is not kept."""
    if path not in _first_records:
        try:
            with open(path, "rb") as handle:
                record = json.loads(handle.readline(4 << 20))
            stamp = datetime.datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).timestamp()
            _first_records[path] = (record.get("sessionId"), stamp)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None, None
    return _first_records[path]


def workflow_done(folder):
    """Agent ids a workflow run's journal has a result for."""
    done = set()
    try:
        with open(os.path.join(folder, "journal.jsonl"), encoding="utf8", errors="replace") as handle:
            for line in handle:
                match = re.match(r'\{"type":"(\w+)"(?:,"key":"[^"]*")?,"agentId":"([^"]+)"', line)
                if match and match.group(1) != "started":
                    done.add(match.group(2))
                elif not match and '"agentId"' in line[:400]:
                    try:
                        record = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(record, dict) and record.get("agentId") and record.get("type") != "started":
                        done.add(record["agentId"])
    except OSError:
        pass
    return done


def inprocess_subagents(home, registry, procs, now, label):
    """Rows for subagents (Agent tool, Workflow tool) running inside a live session's process.

    Rule, checked against live and finished agents of Claude Code 2.1.325: the sidecar agent-<id>.meta.json exists
    (a fork copies transcripts without it) and is not marked finished or stopped; agent-<id>.prefix.json, written
    when an agent finishes, is not as new as the transcript (a resumed agent keeps an old one); a workflow agent has
    no result in its run's journal; the files were written by this process, not an earlier one with the same
    session id; and the transcript's own session id is this session's. Recent writes are not the test: an agent
    waiting on a ten-minute command writes nothing."""
    rows, claimed = [], set()
    # Two live processes can carry one session id: a transcript goes to the newest one that can have written it.
    for pid, entry in sorted(registry.items(), key=lambda item: -procs[item[0]]["create_time"]):
        session = entry.get("sessionId")
        if not session or not re.match(r"^[\w-]+$", session):
            continue
        for folder in glob.glob(os.path.join(home, "projects", "*", session, "subagents")):
            transcripts = [(path, None) for path in glob.glob(os.path.join(folder, "agent-*.jsonl"))]
            for run in glob.glob(os.path.join(folder, "workflows", "wf_*")):
                finished_run = os.path.exists(os.path.join(os.path.dirname(folder), "workflows",
                                                           os.path.basename(run) + ".json"))
                if not finished_run:
                    transcripts += [(path, run) for path in glob.glob(os.path.join(run, "agent-*.jsonl"))]
            journals = {}
            for path, run in transcripts:
                stem, agent = path[:-6], os.path.basename(path)[6:-6]
                meta, written, meta_written = read_json(stem + ".meta.json"), modified(path), modified(stem + ".meta.json")
                if meta is None or written is None or meta_written is None:
                    continue
                if meta.get("finished") is True or meta.get("stoppedByUser") is True:
                    continue
                last = max(written, meta_written)
                finished = modified(stem + ".prefix.json")
                if finished is not None and finished >= last - SLACK:
                    continue
                if run:
                    if run not in journals:
                        journals[run] = workflow_done(run)
                    if agent in journals[run]:
                        continue
                if last < procs[pid]["create_time"] - SLACK:
                    continue
                owner, started = first_record(path)
                if owner != session or path in claimed:
                    continue
                claimed.add(path)
                if finished is not None and meta_written > finished + SLACK:
                    started = meta_written   # resumed: the sidecar is rewritten when the new run starts
                kind = "workflow agent" if run else "agent"
                quiet = "quiet for %d min" % ((now - written) // 60) if now - written > QUIET else ""
                rows.append({
                    "kind": "inprocess", "pid": None, "owner": pid, "status": None, "procs": None,
                    "name": str(meta.get("description") or agent)[:120], "second": label(pid),
                    "sub": join(kind, str(meta.get("workflowPhase") or ""), str(meta.get("model") or ""), quiet),
                    "cpu": None, "cpu_self": None, "mem": None, "mem_self": None, "rss": None,
                    "started": started, "runtime": max(0.0, now - started) if started else None,
                })
    return rows


# --- Trees and rates ------------------------------------------------------------------------------------------------

def parent_links(procs, adopted):
    """{pid: parent pid}. A Windows parent pid is trusted only when that process is alive and not younger than the
    child (else the pid was reused). `adopted` supplies the Cygwin parent for a process whose Windows parent is
    gone; it comes from a table read after the snapshot and may be younger, because a Cygwin parent that execs
    becomes a new Windows process."""
    links = {}
    for pid, proc in procs.items():
        for candidate, by_age in ((proc["ppid"], True), (adopted.get(pid), False)):
            parent = procs.get(candidate)
            if parent and candidate and candidate != pid and (
                    not by_age or parent["create_time"] <= proc["create_time"] + 0.001):
                links[pid] = candidate
                break
    return links


def child_map(links):
    kids = {}
    for pid, parent in links.items():
        kids.setdefault(parent, []).append(pid)
    return kids


def subtree(root, kids, stops):
    """root and its descendants, not descending into other agents' roots: every process is charged to one row."""
    members, stack = [root], [root]
    seen = {root}
    while stack:
        for kid in kids.get(stack.pop(), ()):
            if kid not in stops and kid not in seen:
                seen.add(kid)
                members.append(kid)
                stack.append(kid)
    return members


def owner_root(pid, links, roots):
    """The nearest ancestor that is itself an agent row, or None."""
    seen = {pid}
    while pid in links and links[pid] not in seen:
        pid = links[pid]
        if pid in roots:
            return pid
        seen.add(pid)
    return None


def cpu_seconds(proc, previous, previous_at):
    """CPU seconds this process used since the previous sample."""
    old = previous.get(proc["pid"])
    if old and abs(old["create_time"] - proc["create_time"]) < 0.001:
        return max(0.0, proc["cpu_time"] - old["cpu_time"])
    return proc["cpu_time"] if proc["create_time"] >= previous_at else 0.0


# --- One snapshot ---------------------------------------------------------------------------------------------------

WATCHED = {"claude.exe", "claude", "codex.exe", "codex", "node.exe", "node", "bun.exe", "bun"}
SHELLS = {"bash.exe", "sh.exe", "zsh.exe", "pwsh.exe", "powershell.exe"}
SHELL_SNAPSHOT = re.compile(r"snapshot-[a-z]+-\d+-\w+\.\w+")
GROUPS = ("claude_sessions", "claude_subagents", "codex_subagents", "detached", "other")
COUNTED = GROUPS[:4]
NOTES = [
    "CPU is the share of one logical CPU averaged over the sampling window, so a row can exceed 100%. Memory is "
    "private working set, the figure Task Manager shows. A row covers the agent's own process and every process it "
    "started (shells, compilers, tests); each process is charged to its nearest agent only, so rows add up.",
    "Claude subagents started with the Agent or Workflow tool run inside their session's process: they have no CPU "
    "or memory of their own, and the commands they start are counted in that session's row. Headless runs "
    "(claude -p, as tools/dispatch.py starts engineers) are separate processes and are measured like sessions. "
    "A session's busy or idle state is what Claude Code last recorded and can lag.",
    "Codex subagents are headless 'codex exec' runs. The Codex desktop app's servers are listed but not counted; "
    "its threads run inside them and cannot be told apart.",
    "Cygwin and MSYS programs lose their Windows parent when they exec, so the parent is taken from the Cygwin "
    "process table, then from the session a background shell was started by, then from a Codex run's worktree or "
    "CPU affinity. Parentless work that still cannot be tied to one agent is shown as detached work when its "
    "program lives under an agent's folder or a Cygwin install; a system program (python, git) left running by "
    "a shell that has exited is shown only if the monitor saw it while its parent was alive. Processes that "
    "start and exit between two samples are missed, so very bursty work reads low.",
]


def join(*parts):
    return " · ".join(part for part in parts if part)


def no_path(proc):
    return ""


def build(procs, previous, previous_at, now, machine, previous_machine, home, command_line, interval,
          adopted=None, image=no_path, mask=affinity, runtimes=(), shells=None, owned=None):
    """The JSON the page shows. procs and previous are snapshots; command_line and image map a process to text;
    adopted is cygwin_parents(); runtimes are the folders of trusted Cygwin or MSYS installs. shells and owned are
    memory between calls: which session each Bash-tool shell snapshot belongs to, and which agent each process was
    last charged to."""
    wall = max(now - previous_at, 0.001)
    links = parent_links(procs, adopted or {})
    registry = session_registry(home, procs)
    shells = {} if shells is None else shells
    owned = {} if owned is None else owned
    agents = {}
    for pid, proc in procs.items():
        if proc["name"].lower() not in WATCHED:
            continue
        argv = split_args(command_line(proc))
        if is_claude_cli(proc["name"], argv) or (pid in registry and proc["name"].lower().startswith("claude")):
            agents[pid] = ("claude", describe_claude(argv))
        elif describe_codex(proc["name"], argv):
            agents[pid] = ("codex", describe_codex(proc["name"], argv))
    roots = set(agents)

    # A command a session left running in the background loses its parent when the tool call returns. Its shell
    # still names the session's snapshot file, which the session's attached shells tie to the session.
    loose = []
    for pid, proc in procs.items():
        if proc["name"].lower() in SHELLS:
            token = SHELL_SNAPSHOT.search(command_line(proc) or "")
            owner = owner_root(pid, links, roots) if token else None
            if owner is not None and agents[owner][0] == "claude":
                shells[token.group(0)] = (owner, procs[owner]["create_time"])
            elif token and pid not in links:
                loose.append((pid, token.group(0)))
    for pid, token in loose:
        owner, started = shells.get(token, (None, None))
        if owner in agents and procs[owner]["create_time"] == started <= procs[pid]["create_time"]:
            links[pid] = owner
    # A process charged to an agent stays with it when its parent exits between two samples.
    for pid, proc in procs.items():
        owner, started = owned.get((pid, proc["create_time"]), (None, None))
        if pid not in links and owner in agents and procs[owner]["create_time"] == started:
            links[pid] = owner
    kids = child_map(links)
    members = {pid: subtree(pid, kids, roots) for pid in agents}
    charged = {member for tree in members.values() for member in tree}

    def label(pid):
        family, info = agents[pid]
        entry = registry.get(pid, {})
        if family == "codex":
            return "Codex " + (info["ticket"] or info["command"] or "session")
        if entry.get("name"):
            return str(entry["name"])[:120]
        if info["ticket"]:
            return ("Lead review " if info["lead"] else "Engineer ") + info["ticket"]
        session = entry.get("sessionId") or info["resume"]
        return ("Headless run " if info["headless"] else "Session ") + (session[:8] if session else "pid %d" % pid)

    # Work whose parent exited. A Codex run gets what runs from its worktree or shares its CPU affinity; the rest
    # is grouped by the agent folder or Cygwin install its program lives in.
    runs = {pid: info for pid, (family, info) in agents.items() if family == "codex" and info["role"] == "exec"}
    worktrees = sorted(((folder_key(info["worktree"]), pid) for pid, info in runs.items() if info["worktree"]),
                       reverse=True)
    masks = {}
    for pid in runs:
        pinned = mask(pid)
        if pinned and pinned[0] != pinned[1]:
            masks.setdefault(pinned[0], []).append(pid)
    installs = {folder_key(root): base(root) for root in runtimes}
    places, profile = {}, folder_key(os.path.expanduser("~"))
    for pid, (family, info) in agents.items():
        place = (info["project"] or info["worktree"]) if family == "codex" else registry.get(pid, {}).get("cwd", "")
        if place and not profile.startswith(folder_key(place)):   # a session opened in the home folder owns nothing
            places[folder_key(place)] = base(place)

    def under(path, folders):
        return max((folder for folder in folders if path.startswith(folder)), key=len, default=None) if path else None

    detached = {}
    for pid, proc in procs.items():
        if pid in links or pid in charged or pid in (0, 4):
            continue
        tree = subtree(pid, kids, roots)   # a parent comes before its children
        paths = {member: folder_key(image(procs[member])) for member in tree}
        pinned = mask(pid) if masks else None
        same = masks.get(pinned[0], []) if pinned else []
        covered = set()
        # Only what is anchored is taken: the whole tree when its root is, else the branches that start at a
        # program under an agent's folder. One build started from a hand-opened terminal must not pull in
        # everything else under explorer.exe.
        for member in tree:
            if member in covered:
                continue
            path = paths[member]
            run = next((owner for folder, owner in worktrees if path and path.startswith(folder)), None)
            if run is None and member == pid and len(same) == 1:
                run = same[0]
            place = under(path, places)
            install = under(path, installs) if member == pid else None
            if run is None and place is None and install is None:
                continue
            part = [one for one in subtree(member, kids, roots) if one not in covered]
            covered.update(part)
            if run is not None:
                members[run].extend(part)
                continue
            if place is None:   # a shell from a Cygwin install: name it after where most of its programs live
                votes = {}
                for one in part:
                    voted = under(paths[one], places)
                    if voted:
                        votes[voted] = votes.get(voted, 0) + 1
                place = max(votes, key=lambda voted: (votes[voted], len(voted))) if votes else None
            detached.setdefault(places[place] if place else installs[install], []).extend(part)
    owned.clear()
    for owner, tree in members.items():
        for member in tree[1:]:
            owned[(member, procs[member]["create_time"])] = (owner, procs[owner]["create_time"])
    for pid in agents:
        owner = owner_root(pid, links, roots)
        if owner is not None:
            owned[(pid, procs[pid]["create_time"])] = (owner, procs[owner]["create_time"])

    def measure(pids):
        group = [procs[pid] for pid in pids]
        return {"cpu": round(sum(100.0 * cpu_seconds(proc, previous, previous_at) / wall for proc in group), 2),
                "mem": sum(proc["private_ws"] for proc in group), "rss": sum(proc["rss"] for proc in group),
                "procs": len(group)}

    groups = {key: [] for key in GROUPS}
    inside = inprocess_subagents(home, registry, procs, now, label)
    for pid, (family, info) in agents.items():
        proc, owner = procs[pid], owner_root(pid, links, roots)
        own = measure([pid])
        row = dict(measure(members[pid]), kind="process", pid=pid, name=label(pid), status=None, second="",
                   cpu_self=own["cpu"], mem_self=own["mem"], started=proc["create_time"],
                   runtime=max(0.0, now - proc["create_time"]))
        effort = info["effort"] + " effort" if info["effort"] else ""
        launched = "started by " + label(owner) if owner else ""
        if family == "claude":
            entry = registry.get(pid, {})
            headless = info["headless"] or entry.get("kind") not in (None, "interactive")
            row["sub"] = join(base(entry.get("cwd", "")), info["model"], effort)
            if headless or owner:
                group = "claude_subagents"
                row["second"] = label(owner) if owner else "own process"
                row["sub"] = join("headless run" if headless else "nested session", row["sub"])
            else:
                group = "claude_sessions"
                status = str(entry.get("status") or "")
                row["status"] = status if status in ("busy", "idle") else None
                row["second"] = status
                running = sum(1 for inner in inside if inner["owner"] == pid)
                row["sub"] = join(row["sub"], "%d subagent%s running" % (running, "" if running == 1 else "s")
                                  if running else "")
        elif info["role"] == "exec":
            group = "codex_subagents"
            row["second"] = base(info["project"]) or base(os.path.dirname(info["worktree"]))
            row["sub"] = join(info["model"], effort, launched)
        else:
            group = "other"
            row["second"] = "desktop app or service" if info["role"] == "service" else "interactive session"
            row["sub"] = join(info["model"], launched)
        groups[group].append(row)
    groups["claude_subagents"].extend(inside)
    for place, pids in detached.items():
        names = {}
        for pid in pids:
            names[procs[pid]["name"]] = names.get(procs[pid]["name"], 0) + 1
        common = sorted(names.items(), key=lambda item: (-item[1], item[0]))[:4]
        started = min(procs[pid]["create_time"] for pid in pids)
        row = dict(measure(pids), kind="detached", pid=None, name="Detached work in " + place, status=None,
                   second="parent process exited", sub=", ".join("%s ×%d" % item for item in common),
                   started=started, runtime=max(0.0, now - started))
        row.update(cpu_self=row["cpu"], mem_self=row["mem"])
        groups["detached"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: (row["started"] or 0, row["pid"] or 0, row["name"]))

    def summary(rows):
        measured = [row for row in rows if row["kind"] != "inprocess"]
        return {"count": len(rows), "cpu": round(sum(row["cpu"] for row in measured), 2),
                "mem": sum(row["mem"] for row in measured), "procs": sum(row["procs"] for row in measured),
                "rows": rows}

    out = {key: summary(rows) for key, rows in groups.items()}
    old, new = previous_machine["cpu_times"], machine["cpu_times"]
    span = (new["kernel"] + new["user"]) - (old["kernel"] + old["user"])
    busy = span - (new["idle"] - old["idle"])
    # CPU the machine spent that no sampled process accounts for: processes that started and exited between the
    # two samples, and interrupts. An upper bound on agent work this page misses. pid 0's "CPU time" is idle time.
    seen = sum(cpu_seconds(proc, previous, previous_at) for pid, proc in procs.items() if pid != 0)
    return {
        "host": socket.gethostname(), "time": now, "interval": interval, "sample_seconds": round(wall, 2),
        "machine": {"logical_cpus": machine["logical_cpus"], "mem_total": machine["mem_total"],
                    "mem_available": machine["mem_available"],
                    "cpu_percent": round(100.0 * busy / span, 1) if span > 0 else 0.0,
                    "cpu_busy": round(100.0 * busy / wall, 1),
                    "cpu_unseen": round(max(0.0, 100.0 * (busy - seen) / wall), 1)},
        "groups": out,
        "total": {"cpu": round(sum(out[key]["cpu"] for key in COUNTED), 2),
                  "mem": sum(out[key]["mem"] for key in COUNTED), "procs": sum(out[key]["procs"] for key in COUNTED)},
        "notes": NOTES,
    }


def trusted_runtimes(extra=()):
    """Folders holding a Cygwin or MSYS ps.exe this monitor may run. The list is fixed (Git for Windows, this
    project's toolchain Cygwin, and any given with --cygwin), never discovered from running processes. The project
    toolchain is writable by Codex engineer sessions like the rest of .work/_shared, and the owner's own sessions
    run programs from it all day; the monitor adds no exposure beyond that, and none if it is left out."""
    project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Git", "usr", "bin"),
                  os.path.join(project, ".work", "_shared", "toolchain", "cygwin", "bin")] + list(extra)
    found = []
    for folder in candidates:
        folder = os.path.abspath(folder)
        if os.path.isfile(os.path.join(folder, "ps.exe")) and folder not in found:
            found.append(folder)
    return found


class Monitor:
    """Takes a sample when asked, at most once per interval, and keeps the previous one to turn CPU time into a rate."""

    def __init__(self, interval, home=None, runtimes=None):
        self.interval, self.home = interval, home or claude_home()
        self.runtimes = trusted_runtimes() if runtimes is None else runtimes
        # C:\Program Files\Git\usr\bin -> C:\Program Files\Git; ...\cygwin\bin -> ...\cygwin
        self.roots = [re.sub(r"(\\usr)?\\bin$", "", folder, flags=re.I) for folder in self.runtimes]
        self.places = [folder_key(root) for root in self.roots]
        profile = folder_key(os.path.expanduser("~"))
        self.places.append(profile)
        self.skip = profile + "appdata\\"
        self.lock = threading.Lock()
        self.previous = self.result = None
        self.lines, self.images, self.shells, self.owned = {}, {}, {}, {}

    def remembered(self, table, proc, read):
        key = (proc["pid"], proc["create_time"])
        if key not in table:
            table[key] = read(proc["pid"])
        return table[key]

    def command_line(self, proc):
        return self.remembered(self.lines, proc, cmdline)

    def image(self, proc):
        return self.remembered(self.images, proc, image_path)

    def adopted(self, procs):
        """Ask the Cygwin runtimes only when some parentless process could be theirs."""
        links = parent_links(procs, {})
        for pid, proc in procs.items():
            if pid in links or pid in (0, 4):
                continue
            program = folder_key(self.image(proc))
            if not program.startswith(self.skip) and any(program.startswith(place) for place in self.places):
                return cygwin_parents([os.path.join(folder, "ps.exe") for folder in self.runtimes])
        return {}

    def sample(self):
        with self.lock:
            # Intervals come from the monotonic clock, so setting the system clock cannot freeze or skew the page.
            tick = time.monotonic()
            if self.result is not None and tick - self.previous[0] < 0.9 * self.interval:
                return self.result
            if self.previous is None or tick - self.previous[0] > max(10.0, 5 * self.interval):
                self.previous = (time.monotonic(), snapshot(), system())   # nobody was watching: a fresh window
                time.sleep(min(1.0, self.interval))
            tick, at, procs, machine = time.monotonic(), time.time(), snapshot(), system()
            before_tick, before, before_machine = self.previous
            before_at = at - (tick - before_tick)
            result = build(procs, before, before_at, at, machine, before_machine, self.home, self.command_line,
                           self.interval, self.adopted(procs), self.image, affinity, self.roots, self.shells,
                           self.owned)
            own = procs.get(os.getpid())
            result["monitor_cpu"] = round(100.0 * cpu_seconds(own, before, before_at) / max(at - before_at, 0.001), 2
                                          ) if own else 0.0
            self.previous, self.result = (tick, procs, machine), result
            alive = {(pid, proc["create_time"]) for pid, proc in procs.items()}
            self.lines = {key: line for key, line in self.lines.items() if key in alive}
            self.images = {key: path for key, path in self.images.items() if key in alive}
            return result


# --- Output ---------------------------------------------------------------------------------------------------------

TITLES = {"claude_sessions": "Claude sessions", "claude_subagents": "Claude subagents",
          "codex_subagents": "Codex subagents", "detached": "Detached work", "other": "Also running, not counted"}


def megabytes(value):
    return "%.0f MB" % (value / 1048576.0) if value < 1000 * 1048576 else "%.2f GB" % (value / 1073741824.0)


def duration(seconds):
    if seconds is None:
        return "-"
    seconds = int(max(0, seconds))
    days, hours, minutes = seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60
    if days:
        return "%dd %dh" % (days, hours)
    return "%dh %02dm" % (hours, minutes) if hours else "%dm %02ds" % (minutes, seconds % 60)


def text_report(data):
    machine, lines = data["machine"], []
    lines.append("%s  CPU averaged over %.1f s  machine %.0f%% busy on %d CPUs, %s used of %s" % (
        data["host"], data["sample_seconds"], machine["cpu_percent"], machine["logical_cpus"],
        megabytes(machine["mem_total"] - machine["mem_available"]), megabytes(machine["mem_total"])))
    for key in GROUPS:
        group = data["groups"][key]
        if key in ("detached", "other") and not group["rows"]:
            continue
        lines.append("")
        lines.append("%s: %d   CPU %.1f%%   memory %s   %d processes" % (
            TITLES[key], group["count"], group["cpu"], megabytes(group["mem"]), group["procs"]))
        lines.append("  %7s %10s %9s %8s %5s  %s" % ("PID", "CPU", "MEMORY", "RUN TIME", "PROCS", "NAME"))
        for row in group["rows"]:
            measured = row["kind"] != "inprocess"
            lines.append("  %7s %10s %9s %8s %5s  %-44.44s %s" % (
                row["pid"] or "-", "%.1f%%" % row["cpu"] if measured else "in session",
                megabytes(row["mem"]) if measured else "", duration(row["runtime"]), row["procs"] or "-",
                row["name"], join(row["second"], row.get("sub", "")).replace(" · ", " | ").replace("×", "x")))
    total = data["total"]
    lines.append("")
    lines.append("All agents: CPU %.1f%% (%.1f cores)   memory %s   %d processes" % (
        total["cpu"], total["cpu"] / 100.0, megabytes(total["mem"]), total["procs"]))
    lines.append("Machine: CPU %.1f%%, of which %.1f%% was in no process seen at a sample (short-lived processes, "
                 "interrupts); some of that is agent work" % (machine["cpu_busy"], machine["cpu_unseen"]))
    return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    monitor = None
    page = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agent_top.html")

    def reply(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        # Only a browser on this machine, addressing this machine by name, may read the process list.
        host = self.headers.get("Host", "").rsplit(":", 1)[0].lower()
        if host not in ("127.0.0.1", "localhost"):
            return self.reply(403, "text/plain; charset=utf-8", b"local use only\n")
        path = self.path.split("?", 1)[0]
        try:
            if path in ("/", "/index.html"):
                with open(self.page, "rb") as handle:
                    return self.reply(200, "text/html; charset=utf-8", handle.read())
            if path == "/api/snapshot":
                return self.reply(200, "application/json", json.dumps(self.monitor.sample()).encode("utf8"))
        except Exception as error:   # the page shows the status; the next poll starts clean
            return self.reply(500, "text/plain; charset=utf-8", ("%s\n" % type(error).__name__).encode("ascii"))
        return self.reply(404, "text/plain; charset=utf-8", b"not found\n")

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    # The default sets SO_REUSEADDR, which on Windows lets a second monitor bind a port the first still serves.
    allow_reuse_address = False
    daemon_threads = True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between samples (default 2)")
    parser.add_argument("--once", action="store_true", help="print one text table and exit")
    parser.add_argument("--json", action="store_true", help="print one JSON snapshot and exit")
    parser.add_argument("--open", action="store_true", help="open the page in the default browser")
    parser.add_argument("--cygwin", action="append", default=[], metavar="BIN",
                        help="bin folder of another Cygwin or MSYS install whose ps.exe may be run (repeatable)")
    args = parser.parse_args(argv)
    if os.name != "nt":
        print("agent_top reads the Windows process table; this host is not Windows.", file=sys.stderr)
        return 2
    monitor = Monitor(max(0.5, args.interval), runtimes=trusted_runtimes(args.cygwin))
    if args.once or args.json:
        data = monitor.sample()
        sys.stdout.reconfigure(errors="replace")
        print(json.dumps(data, indent=1) if args.json else text_report(data))
        return 0
    Handler.monitor = monitor
    try:
        server = Server(("127.0.0.1", args.port), Handler)
    except OSError as error:
        print("Cannot listen on 127.0.0.1:%d (%s). Is the monitor already running? Else try --port." % (
            args.port, error), file=sys.stderr)
        return 2
    url = "http://127.0.0.1:%d/" % server.server_port
    print("Agent monitor: %s  (Ctrl+C stops it)" % url, flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
