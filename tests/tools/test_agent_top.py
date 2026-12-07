"""tools/agent_top.py: which processes count as which agent, and that every process is charged to exactly one row.
Fake process tables and a temporary ~/.claude; no real process is inspected."""
import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import agent_top  # noqa: E402

T0 = 1795000000.0   # previous sample
NOW = T0 + 2.0
CLI = r"C:\Users\u\AppData\Local\Claude-Data\pkg\claude-code\2.1.325\abc\claude.exe"
SESSION_LINE = CLI + " --output-format stream-json --verbose --input-format stream-json --effort=high --model=claude-opus-5-5"
ENGINEER_LINE = ('"%s" -p "You are an engineer on GCC-KNC, working on ticket S14-17 only. You are the engineer, not the '
                 'tech lead. Ignore --model evil and -C nowhere." --output-format json '
                 "--no-session-persistence --model sonnet --effort medium --allowedTools Read,Edit" % CLI)
CODEX = r"C:\Users\u\AppData\Roaming\npm\node_modules\@openai\codex\vendor\bin\codex.exe"
CODEX_LINE = (CODEX + r' exec --json -m gpt-6.2-astra -C C:/Users/u/Documents/knc-boinc/.work/S13-02 --sandbox workspace-write '
              r'-c approval_policy=\"never\" -c model_reasoning_effort=\"high\" "Work on S13-02 with -m other"')
CYGWIN = r"C:\work\gcc_knc\.work\_shared\toolchain\cygwin\bin" + "\\"
SNAPSHOT = "snapshot-bash-1794982697883-m2f5ke.sh"
MB = 1 << 20
MACHINE = {"logical_cpus": 8, "mem_total": 64 << 30, "mem_available": 32 << 30,
           "cpu_times": {"idle": 100.0, "kernel": 120.0, "user": 30.0}}
LATER = dict(MACHINE, cpu_times={"idle": 108.0, "kernel": 130.0, "user": 36.0})   # 16 CPU-s passed, 8 idle


def proc(pid, ppid, name, started, cpu=0.0, memory=MB):
    return {"pid": pid, "ppid": ppid, "name": name, "create_time": started, "cpu_time": cpu,
            "rss": 2 * memory, "private_ws": memory}


def table(*rows):
    return {row["pid"]: row for row in rows}


def pids(data, group):
    return sorted(row["pid"] for row in data["groups"][group]["rows"] if row["pid"])


@unittest.skipUnless(os.name == "nt", "agent_top reads the Windows process table")
class CommandLines(unittest.TestCase):
    def test_codex_roles_come_from_the_subcommand_not_from_the_word_codex(self):
        run = agent_top.describe_codex("codex.exe", agent_top.split_args(CODEX_LINE))
        self.assertEqual((run["role"], run["model"], run["effort"], run["ticket"]),
                         ("exec", "gpt-6.2-astra", "high", "S13-02"))
        self.assertEqual(agent_top.base(run["project"]), "knc-boinc")
        for line in (' -c features.code_mode_host=true app-server --analytics-default-enabled',
                     ' -c "forced_login_method=\\"chatgpt\\"" exec-server --remote https://x'):
            self.assertEqual(agent_top.describe_codex("codex.exe", agent_top.split_args(CODEX + line))["role"], "service")
        # A global option's value is not the subcommand, and the option does not hide the subcommand after it.
        added = agent_top.split_args(CODEX + r" --add-dir C:\review exec -C C:\w\.work\S1-01 prompt")
        self.assertEqual(agent_top.describe_codex("codex.exe", added)["role"], "exec")
        # The launcher's command line also contains "codex.exe exec"; only the binary itself is a run.
        wrapper = agent_top.split_args("python.exe codex_affinity.py " + CODEX_LINE)
        self.assertIsNone(agent_top.describe_codex("python3.12.exe", wrapper))

    def test_claude_code_is_told_from_the_desktop_app_and_from_its_own_helpers(self):
        def is_cli(line, name="claude.exe"):
            return agent_top.is_claude_cli(name, agent_top.split_args(line))

        store = r'"C:\Program Files\WindowsApps\AnthropicPBC.Claude_5\app\Claude.exe"'
        self.assertFalse(is_cli(store))
        self.assertFalse(is_cli(r"C:\Users\u\AppData\Local\AnthropicClaude\app-1.2.3\claude.exe"))
        self.assertFalse(is_cli(r"C:\Users\u\AppData\Local\AnthropicClaude\claude.exe"))
        self.assertFalse(is_cli(r"C:\tools\claude.exe --type=renderer --lang=en"))
        self.assertFalse(is_cli("rg --no-config --files"))            # bundled ripgrep: same binary, argv[0] is rg
        self.assertTrue(is_cli(SESSION_LINE))
        self.assertTrue(is_cli(r"C:\Users\u\.local\bin\claude.exe"))
        self.assertTrue(is_cli(r"node.exe C:\Users\u\AppData\Roaming\npm\node_modules\@anthropic-ai\claude-code\cli.js",
                               "node.exe"))
        self.assertFalse(is_cli(r"node.exe C:\app\server.js", "node.exe"))
        self.assertFalse(agent_top.is_claude_cli("claude.exe", []))   # command line unreadable: do not guess

    def test_options_inside_a_prompt_are_not_read_as_options(self):
        engineer = agent_top.describe_claude(agent_top.split_args(ENGINEER_LINE))
        self.assertEqual((engineer["headless"], engineer["model"], engineer["effort"], engineer["ticket"], engineer["lead"]),
                         (True, "sonnet", "medium", "S14-17", False))
        lead = agent_top.describe_claude(agent_top.split_args(
            CLI + ' -p "You are the tech lead on GCC-KNC. Ticket S14-17 is in state review." --model opus'))
        self.assertTrue(lead["lead"])
        session = agent_top.describe_claude(agent_top.split_args(SESSION_LINE))
        self.assertEqual((session["headless"], session["model"], session["effort"]), (False, "claude-opus-5-5", "high"))
        bare = agent_top.describe_claude(agent_top.split_args(CLI + " --resume --model opus"))
        self.assertEqual((bare["model"], bare["resume"]), ("opus", ""))


@unittest.skipUnless(os.name == "nt", "agent_top reads the Windows process table")
class Snapshot(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        (self.home / "sessions").mkdir()
        self.lines, self.images = {}, {}

    def register(self, pid, started, session="s-1", cwd=r"C:\work\gcc_knc", name="lead", **more):
        entry = dict(pid=pid, sessionId=session, cwd=cwd, name=name, kind="interactive", status="busy",
                     procStart=str(int(round((started + agent_top.FILETIME_EPOCH) * 1e7))), **more)
        (self.home / "sessions" / ("%d.json" % pid)).write_text(json.dumps(entry), encoding="utf8")

    def build(self, procs, previous, now=NOW, adopted=None, mask=lambda pid: None, shells=None, runtimes=(), owned=None):
        return agent_top.build(procs, previous, T0, now, LATER, MACHINE, str(self.home),
                               lambda process: self.lines.get(process["pid"]), 2.0, adopted,
                               lambda process: self.images.get(process["pid"], ""), mask, runtimes, shells, owned)

    def row(self, data, group, pid):
        return next(row for row in data["groups"][group]["rows"] if row["pid"] == pid)

    def test_a_session_is_charged_its_own_tree_and_a_nested_agent_is_not_counted_twice(self):
        self.register(100, T0 - 3600)
        self.lines.update({100: SESSION_LINE, 130: ENGINEER_LINE, 150: CODEX_LINE})
        before = table(proc(100, 1, "claude.exe", T0 - 3600, cpu=50.0),
                       proc(110, 100, "bash.exe", T0 - 60, cpu=1.0),
                       proc(130, 110, "claude.exe", T0 - 50, cpu=4.0),
                       proc(150, 110, "codex.exe", T0 - 40, cpu=2.0))
        after = table(proc(100, 1, "claude.exe", T0 - 3600, cpu=51.0, memory=300 * MB),
                      proc(110, 100, "bash.exe", T0 - 60, cpu=1.5, memory=10 * MB),
                      proc(120, 110, "cc1.exe", T0 + 1.0, cpu=0.8, memory=90 * MB),     # started inside the window
                      proc(130, 110, "claude.exe", T0 - 50, cpu=6.0, memory=200 * MB),
                      proc(131, 130, "python.exe", T0 - 45, cpu=0.0, memory=20 * MB),
                      proc(150, 110, "codex.exe", T0 - 40, cpu=2.2, memory=80 * MB),
                      proc(160, 9999, "explorer.exe", T0 - 9000, cpu=5.0))
        data = self.build(after, before)
        session = self.row(data, "claude_sessions", 100)
        self.assertEqual((session["name"], session["status"], session["procs"]), ("lead", "busy", 3))
        self.assertAlmostEqual(session["cpu"], 100 * (1.0 + 0.5 + 0.8) / 2.0)
        self.assertAlmostEqual(session["cpu_self"], 50.0)
        self.assertEqual(session["mem"], 400 * MB)
        self.assertAlmostEqual(session["runtime"], 3602.0)
        engineer = self.row(data, "claude_subagents", 130)
        self.assertEqual((engineer["name"], engineer["second"], engineer["procs"]), ("Engineer S14-17", "lead", 2))
        self.assertAlmostEqual(engineer["cpu"], 100.0)
        run = self.row(data, "codex_subagents", 150)
        self.assertEqual((run["name"], run["second"]), ("Codex S13-02", "knc-boinc"))
        self.assertIn("lead", run["sub"])                                 # who started it
        self.assertEqual(data["total"]["procs"], 6)                       # explorer is nobody's
        self.assertAlmostEqual(data["total"]["cpu"], 100 * (2.3 + 2.0 + 0.2) / 2.0)
        self.assertAlmostEqual(data["machine"]["cpu_percent"], 50.0)
        self.assertAlmostEqual(data["machine"]["cpu_busy"], 400.0)        # 8 CPU-seconds in 2 s
        self.assertAlmostEqual(data["machine"]["cpu_unseen"], 400.0 - 100 * 4.5 / 2.0)
        self.assertIn("lead", agent_top.text_report(data))

    def test_each_kind_of_process_lands_in_its_group_and_only_agents_are_totalled(self):
        self.register(100, T0 - 3600)
        self.register(140, T0 - 50, session="s-2", name="inner")
        self.lines.update({100: SESSION_LINE, 115: "rg --no-config --files", 130: ENGINEER_LINE, 140: SESSION_LINE,
                           150: CODEX_LINE, 170: CODEX + " -c x=1 app-server",
                           180: CODEX + ' "SECRET prompt typed at an interactive session"'})
        procs = table(proc(50, 1, "python.exe", T0 - 100),                              # a dispatcher: not an agent
                      proc(100, 1, "claude.exe", T0 - 3600, memory=300 * MB),
                      proc(110, 100, "bash.exe", T0 - 60, memory=10 * MB),
                      proc(115, 100, "claude.exe", T0 - 1, memory=5 * MB),              # Claude Code's own ripgrep
                      proc(130, 50, "claude.exe", T0 - 90, memory=200 * MB),            # headless, under no agent
                      proc(140, 110, "claude.exe", T0 - 50, memory=100 * MB),           # interactive, under an agent
                      proc(150, 50, "codex.exe", T0 - 40, memory=80 * MB),
                      proc(170, 1, "codex.exe", T0 - 900, memory=90 * MB),
                      proc(180, 1, "codex.exe", T0 - 800, memory=70 * MB))
        data = self.build(procs, procs)
        self.assertEqual(pids(data, "claude_sessions"), [100])
        self.assertEqual(pids(data, "claude_subagents"), [130, 140])
        self.assertEqual(pids(data, "codex_subagents"), [150])
        self.assertEqual(pids(data, "other"), [170, 180])
        self.assertEqual(self.row(data, "claude_sessions", 100)["procs"], 3)            # itself, bash, ripgrep
        self.assertEqual((data["groups"]["other"]["procs"], data["groups"]["other"]["mem"]), (2, 160 * MB))
        self.assertEqual((data["total"]["procs"], data["total"]["mem"]), (6, 695 * MB))
        self.assertNotIn("SECRET", json.dumps(data))                                    # a prompt is never a label

    def test_a_registry_file_left_by_a_dead_session_does_not_name_another_process(self):
        self.register(100, T0 - 7200, name="yesterday's session")       # same pid, different start time
        self.register(4242, T0 - 9000)                                  # its process is gone
        self.lines[100] = SESSION_LINE
        procs = table(proc(100, 1, "claude.exe", T0 - 600))
        data = self.build(procs, procs)
        self.assertNotIn("yesterday", self.row(data, "claude_sessions", 100)["name"])

    def test_cpu_is_time_used_in_the_window_over_the_length_of_the_window(self):
        self.register(100, T0 - 3600)
        self.lines[100] = SESSION_LINE
        before = table(proc(100, 1, "claude.exe", T0 - 3600, cpu=50.0), proc(120, 100, "old.exe", T0 - 500, cpu=300.0))
        after = table(proc(100, 1, "claude.exe", T0 - 3600, cpu=51.0),
                      proc(120, 100, "cc1.exe", T0 + 0.5, cpu=0.8))     # pid 120 is a new process now
        data = self.build(after, before, now=T0 + 1.0)                  # a 1 s window with a 2 s interval
        self.assertAlmostEqual(self.row(data, "claude_sessions", 100)["cpu"], 100 * (1.0 + 0.8) / 1.0)

    def test_a_reused_parent_pid_is_not_a_parent_but_a_younger_cygwin_parent_is(self):
        self.register(100, T0 - 60)
        self.lines[100] = SESSION_LINE
        procs = table(proc(100, 1, "claude.exe", T0 - 60), proc(110, 100, "sh.exe", T0 - 10),
                      proc(200, 100, "old.exe", T0 - 5000),             # older than its "parent"
                      proc(300, 7001, "cc1.exe", T0 - 20))              # its Cygwin parent 110 exec'd after starting it
        self.assertEqual(self.row(self.build(procs, procs), "claude_sessions", 100)["procs"], 2)
        self.assertEqual(self.row(self.build(procs, procs, adopted={300: 110}), "claude_sessions", 100)["procs"], 3)

    def test_work_whose_windows_parent_exited_is_found_again(self):
        self.register(100, T0 - 3600)
        self.lines.update({100: SESSION_LINE, 150: CODEX_LINE, 151: CODEX_LINE.replace("S13-02", "S13-03"),
                           110: 'bash.exe -c "source /c/Users/u/.claude/shell-snapshots/%s && make"' % SNAPSHOT,
                           300: 'bash.exe -c "source /c/Users/u/.claude/shell-snapshots/%s && nohup build"' % SNAPSHOT})
        self.images.update({
            100: CLI, 150: CODEX, 151: CODEX, 200: CYGWIN + "g++.exe",
            300: r"C:\Program Files\Git\usr\bin\bash.exe",
            400: r"C:\Users\u\Documents\knc-boinc\.work\S13-02\build\capture.exe",
            401: r"C:\Users\u\Documents\knc-boinc\.work\S13-02\build\worker.exe",
            500: CYGWIN + "sh.exe", 501: CYGWIN + "cc1.exe", 600: CYGWIN + "make.exe", 601: CYGWIN + "sh.exe",
            700: r"C:\Program Files\Mozilla\firefox.exe"})
        procs = table(proc(100, 1, "claude.exe", T0 - 3600), proc(110, 100, "bash.exe", T0 - 100),
                      proc(150, 8888, "codex.exe", T0 - 500), proc(151, 8889, "codex.exe", T0 - 400),
                      proc(200, 7001, "g++.exe", T0 - 5, cpu=4.0),       # Cygwin knows its parent is 110
                      proc(300, 7002, "bash.exe", T0 - 90),              # background shell of session 100
                      proc(301, 300, "sleep.exe", T0 - 80),
                      proc(400, 7003, "capture.exe", T0 - 30),           # runs from run 150's worktree
                      proc(401, 400, "worker.exe", T0 - 29),
                      proc(500, 7004, "sh.exe", T0 - 20),                # pinned to run 150's CPUs
                      proc(501, 500, "cc1.exe", T0 - 19),
                      proc(600, 7005, "make.exe", T0 - 10),              # nothing ties it to one agent
                      proc(601, 600, "sh.exe", T0 - 9),
                      proc(700, 7006, "firefox.exe", T0 - 9000))         # not agent work at all
        pinned, full = (0x3FFF, 0xFFFF), (0xFFFF, 0xFFFF)
        masks = {150: pinned, 500: pinned, 501: pinned}
        data = self.build(procs, procs, adopted={200: 110}, mask=lambda pid: masks.get(pid, full))
        self.assertEqual(self.row(data, "claude_sessions", 100)["procs"], 5)    # 100, 110, 200, 300, 301
        self.assertEqual(self.row(data, "codex_subagents", 150)["procs"], 5)    # 150, 400, 401, 500, 501
        self.assertEqual(self.row(data, "codex_subagents", 151)["procs"], 1)
        self.assertEqual([row["procs"] for row in data["groups"]["detached"]["rows"]], [2])
        self.assertIn("gcc_knc", data["groups"]["detached"]["rows"][0]["name"])
        self.assertEqual(data["total"]["procs"], 13)

    def test_an_affinity_shared_by_two_runs_decides_nothing(self):
        self.lines.update({150: CODEX_LINE, 151: CODEX_LINE.replace("S13-02", "S13-03")})
        self.images[500] = r"C:\cygwin64\bin\sh.exe"
        procs = table(proc(150, 8888, "codex.exe", T0 - 500), proc(151, 8889, "codex.exe", T0 - 400),
                      proc(500, 7004, "sh.exe", T0 - 20))
        data = self.build(procs, procs, mask=lambda pid: (0x3FFF, 0xFFFF))
        self.assertEqual([row["procs"] for row in data["groups"]["codex_subagents"]["rows"]], [1, 1])

    def test_one_agent_program_does_not_pull_in_the_rest_of_a_parentless_tree(self):
        self.register(100, T0 - 3600)
        self.lines[100] = SESSION_LINE
        self.images.update({900: r"C:\Windows\explorer.exe", 910: r"C:\Program Files\Chrome\chrome.exe",
                            920: r"C:\Windows\System32\cmd.exe", 930: r"C:\work\gcc_knc\build\hello.exe"})
        procs = table(proc(100, 1, "claude.exe", T0 - 3600), proc(900, 7000, "explorer.exe", T0 - 9000),
                      proc(910, 900, "chrome.exe", T0 - 8000, memory=900 * MB), proc(920, 900, "cmd.exe", T0 - 300),
                      proc(930, 920, "hello.exe", T0 - 5, memory=2 * MB))
        detached = self.build(procs, procs)["groups"]["detached"]
        self.assertEqual((detached["procs"], detached["mem"]), (1, 2 * MB))

    def test_a_session_opened_in_the_home_folder_does_not_claim_everything_under_it(self):
        home = os.path.expanduser("~")
        self.register(100, T0 - 3600, cwd=home)
        self.lines[100] = SESSION_LINE
        self.images[930] = os.path.join(home, "Documents", "other", "tool.exe")
        procs = table(proc(100, 1, "claude.exe", T0 - 3600), proc(930, 7000, "tool.exe", T0 - 5))
        self.assertEqual(self.build(procs, procs)["groups"]["detached"]["rows"], [])

    def test_a_process_stays_with_its_agent_after_its_parent_exits(self):
        self.register(100, T0 - 3600)
        self.lines[100] = SESSION_LINE
        self.images[120] = r"C:\Program Files\Python312\python.exe"     # a system program: its path says nothing
        owned = {}
        first = table(proc(100, 1, "claude.exe", T0 - 3600), proc(110, 100, "pwsh.exe", T0 - 30),
                      proc(120, 110, "python.exe", T0 - 20))
        self.assertEqual(self.row(self.build(first, first, owned=owned), "claude_sessions", 100)["procs"], 3)
        later = table(proc(100, 1, "claude.exe", T0 - 3600), proc(120, 110, "python.exe", T0 - 20))
        self.assertEqual(self.row(self.build(later, later, owned=owned), "claude_sessions", 100)["procs"], 2)
        reused = table(proc(100, 1, "claude.exe", T0 - 3600), proc(120, 110, "python.exe", T0 - 1))   # another process
        self.assertEqual(self.row(self.build(reused, reused, owned=owned), "claude_sessions", 100)["procs"], 1)

    def test_a_background_shell_seen_after_its_session_shell_exited_is_still_tied_to_the_session(self):
        self.register(100, T0 - 3600)
        self.lines.update({100: SESSION_LINE, 110: "bash.exe -c source " + SNAPSHOT, 300: "bash.exe -c source " + SNAPSHOT})
        shells = {}
        first = table(proc(100, 1, "claude.exe", T0 - 3600), proc(110, 100, "bash.exe", T0 - 100))
        self.build(first, first, shells=shells)
        later = table(proc(100, 1, "claude.exe", T0 - 3600), proc(300, 7002, "bash.exe", T0 - 90))
        self.assertEqual(self.row(self.build(later, later, shells=shells), "claude_sessions", 100)["procs"], 2)
        # The same snapshot name under a different process with pid 100 proves nothing.
        other = table(proc(100, 1, "claude.exe", T0 - 50), proc(300, 7002, "bash.exe", T0 - 40))
        self.register(100, T0 - 50)
        self.assertEqual(self.row(self.build(other, other, shells=shells), "claude_sessions", 100)["procs"], 1)

    def agent(self, folder, name, meta=None, session="s-1", prefix=None, age=5.0, first=600.0):
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.fromtimestamp(NOW - first, datetime.timezone.utc).isoformat()
        transcript = folder / ("agent-%s.jsonl" % name)
        transcript.write_text(json.dumps({"sessionId": session, "agentId": name, "timestamp": stamp,
                                          "message": {"content": "secret prompt"}}) + "\n", encoding="utf8")
        os.utime(transcript, (NOW - age, NOW - age))
        if meta is not None:
            sidecar = folder / ("agent-%s.meta.json" % name)
            sidecar.write_text(json.dumps(meta), encoding="utf8")
            os.utime(sidecar, (NOW - age, NOW - age))
        if prefix is not None:
            done = folder / ("agent-%s.prefix.json" % name)
            done.write_text("{}", encoding="utf8")
            os.utime(done, (NOW - prefix, NOW - prefix))

    def test_only_subagents_that_are_running_now_are_counted(self):
        self.register(100, T0 - 3600)
        self.register(200, T0 - 1800, session="s-2", name="other")
        self.lines.update({100: SESSION_LINE, 200: SESSION_LINE})
        project = self.home / "projects" / "C--work-gcc-knc"
        agents = project / "s-1" / "subagents"
        running = {"agentType": "general-purpose", "description": "x86 identity check", "model": "sonnet"}
        self.agent(agents, "run", running)
        self.agent(agents, "silent", dict(running, description="long build"), age=1500.0)          # waiting on a tool
        self.agent(agents, "done", dict(running, finished=True), prefix=5.0)
        self.agent(agents, "marked", dict(running, finished=True))                                 # sidecar alone says so
        self.agent(agents, "stopped", dict(running, stoppedByUser=True))
        self.agent(agents, "resumed", dict(running, description="resumed"), prefix=900.0)          # old finish marker
        self.agent(agents, "copy", None)                                                           # fork: no sidecar
        self.agent(agents, "foreign", running, session="s-0")                                      # copied records
        self.agent(agents, "leftover", running, age=7200.0)                                        # before this process
        live = agents / "workflows" / "wf_live"
        self.agent(live, "w1", {"agentType": "workflow-subagent", "description": "finder", "workflowPhase": "Research"})
        self.agent(live, "w2", {"agentType": "workflow-subagent", "description": "finished finder"}, prefix=5.0)
        self.agent(live, "w3", {"agentType": "workflow-subagent", "description": "journalled"})
        (live / "journal.jsonl").write_bytes(
            b'{"type":"launched"}\n{"type":"started","key":"k","agentId":"w1"}\n{"type":"started","key":"k","agentId":"w3"}\n'
            b'{"type":"result","key":"k","agentId":"w3","result":{}}\n{"type":"result","agentId":"w4","result":"\xe2\x82')
        ended = agents / "workflows" / "wf_ended"
        self.agent(ended, "w9", {"agentType": "workflow-subagent", "description": "old run"})
        (project / "s-1" / "workflows").mkdir()
        (project / "s-1" / "workflows" / "wf_ended.json").write_text('{"status":"completed"}', encoding="utf8")
        self.agent(project / "s-2" / "subagents", "o1", dict(running, description="theirs"), session="s-2")
        # A session folder nobody is running: its agents are not running either.
        self.agent(project / "s-dead" / "subagents", "ghost", running, session="s-dead")

        procs = table(proc(100, 1, "claude.exe", T0 - 3600), proc(200, 1, "claude.exe", T0 - 1800))
        data = self.build(procs, procs)
        rows = {row["name"]: row for row in data["groups"]["claude_subagents"]["rows"]}
        self.assertEqual(sorted(rows), ["finder", "long build", "resumed", "theirs", "x86 identity check"])
        self.assertEqual(data["groups"]["claude_subagents"]["count"], 5)
        self.assertEqual((rows["finder"]["second"], rows["finder"]["cpu"], rows["finder"]["pid"]), ("lead", None, None))
        self.assertIn("Research", rows["finder"]["sub"])
        self.assertEqual(rows["theirs"]["second"], "other")
        self.assertAlmostEqual(rows["x86 identity check"]["runtime"], 600.0, delta=1.0)
        self.assertAlmostEqual(rows["resumed"]["runtime"], 5.0, delta=1.0)        # since it was resumed, not first run
        self.assertIn("4 subagents", self.row(data, "claude_sessions", 100)["sub"])
        self.assertNotIn("secret prompt", json.dumps(data))

    def test_two_processes_with_one_session_id_do_not_double_a_subagent(self):
        self.register(100, T0 - 3600)
        self.register(300, T0 - 100)                                    # the same session, resumed in a new process
        self.lines.update({100: SESSION_LINE, 300: SESSION_LINE})
        self.agent(self.home / "projects" / "p" / "s-1" / "subagents", "run", {"description": "check"})
        procs = table(proc(100, 1, "claude.exe", T0 - 3600), proc(300, 1, "claude.exe", T0 - 100))
        self.assertEqual(self.build(procs, procs)["groups"]["claude_subagents"]["count"], 1)


@unittest.skipUnless(os.name == "nt", "agent_top reads the Windows process table")
class LocalOnly(unittest.TestCase):
    def test_the_process_list_is_served_only_to_a_browser_addressing_this_machine(self):
        class Fixed:
            def sample(self):
                return {"ok": True}

        handler = type("Handler", (agent_top.Handler,), {"monitor": Fixed()})
        server = agent_top.Server(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # whatever HTTP_PROXY says
        url = "http://127.0.0.1:%d/" % server.server_port
        with direct.open(url + "api/snapshot", timeout=5) as reply:
            self.assertEqual(json.load(reply), {"ok": True})
        with direct.open(url, timeout=5) as reply:
            self.assertIn(b"api/snapshot", reply.read())                 # the page that polls it
        for name in ("attacker.example", "localhost.attacker.example", "127.0.0.1.attacker.example"):
            rebound = urllib.request.Request(url + "api/snapshot", headers={"Host": "%s:%d" % (name, server.server_port)})
            with self.assertRaises(urllib.error.HTTPError) as refused:
                direct.open(rebound, timeout=5)
            self.assertEqual(refused.exception.code, 403)
        with self.assertRaises(OSError):                                 # a second monitor must not share the port
            agent_top.Server(("127.0.0.1", server.server_port), handler).server_close()


if __name__ == "__main__":
    unittest.main()
