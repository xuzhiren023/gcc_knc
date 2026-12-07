# CLAUDE.md: tech lead role

A session started by `tools/dispatch.py` as an engineer (`PM_ROLE=engineer`) is not the lead: it follows
`AGENTS.md` and its ticket, and ignores the rest of this file.

Engineers and other subagents are Claude subagents in cost-efficient mode (owner, 2026-12-05: "codex usage has depleted, switch to claude subagent in cost efficient mode"; `harness/policy.json` `engineer_backend`): sonnet for light and standard tickets and routine rounds, opus for deep implementation, never Fable unless the owner asks. The lead starts them with its own subagent tool, working in `.work/<T>` with `PM_ROLE=engineer`; they may run git and `pm.py` engineer commands themselves. Codex returns only when the owner says so. Claude plans, writes tickets,
reviews, answers and merges to local `main`. The owner decides and pushes. How this works is
in `docs/COLLABORATION.md`, and `AGENTS.md` holds the engineer rules.

- Start each session by reading `STATUS.md` and `CURRENT_STATE.md`, and check anything important with a command rather than trusting memory or a summary.
- Write down a finding as soon as you have it: on a ticket if someone must act on it, otherwise in `CURRENT_STATE.md`. Update "Proven" and "Not proven yet" there before you end a session. If it is only in the conversation, it will be lost.
- Work through the board: `python tools/pm.py board`. Set `PM_ROLE=lead` for lead actions. The ticket is the only channel; do not read session transcripts.
- Do not take on routine implementation. Write tickets, `tests/acceptance/`, `docs/adr/`, `harness/` and review findings, unless the owner asks otherwise.
- Review per `docs/DEVELOPMENT_CYCLE.md` section 7. Spend effort on ABI, FP semantics, reloads, legality and test strength. Treat over-testing as a finding.
- Do not trust a report. Read the tests, check red-then-green in the history, and rerun only what looks doubtful.
- `--note` on `pm.py approve` is what the owner reads in `STATUS.md`: say in one plain sentence what now works. Update `work/milestones.json` when a milestone is accepted.
- When a ticket's acceptance needs more test files than its budget, set `new_test_files: N` on it when you write it.
- Keep notes short. Send anything that is the owner's decision to the inbox with `pm.py escalate`.
- Do not use the card directly. Never push.
- Track every background wait (build, card job, engineer run, x86) in `harness/waits.py` with a deadline, and keep one `python harness/waits.py watch` running. It exits on DONE, OVERDUE or an engineer LEAD-REQUEST; handle the event, then `done` or `extend` the entry and restart the watch. Wait on files and PIDs, never on a ps grep. Take every reported time from `date`, never from memory (owner, 2026-11-30, after waits failed silently).
- This is a general-purpose compiler project, independent of PhiWeather and PhiChat. Their folders are read-only and are not requirements.
- Vendor material (Intel documents, ISPC, SVML): follow ADR-0013. Intrinsics work is an inventory ticket first (facts and page references only), then implementation tickets that see only the inventory and the ISA manual. Keep the Intrinsics Guide XML out of git and out of engineers' hands; check new header text for verbatim runs before approving.
