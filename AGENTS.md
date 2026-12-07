# AGENTS.md: GCC-KNC engineer rules

You work on **one ticket** in a fresh session, in its own worktree. Your ticket is your brief:
`python tools/pm.py show <ID>`. Do not read the plan or other documents unless the ticket
points to them. You talk to the tech lead only through the ticket, and to nobody else.

## Commit with one command

Always commit with `python tools/pm.py commit <ID> -m "<message>"`, alone in its command. It
stages everything in your worktree. `git add` and `git commit` inside a longer script fail on
the sandbox's protection of `.git`.

## Finish with one command

- `python tools/pm.py submit <ID> --note "<what ran, results, log path>"` when acceptance is met
- `python tools/pm.py red <ID> --note "..."` on deep code tickets, after the failing test commit
- `python tools/pm.py ask <ID> "<reduced reproducer and specific question>"` after two real failed attempts, or if a rule below blocks you

Then stop. Your final message is only the `PM update:` line that command prints: no other summary. Do not start another ticket.

## Spend carefully

- **Test what the ticket asks for, once.** Do not re-verify passing work, add tests beyond the acceptance criteria, or check the same thing a second way.
- **No hashing, checksums, manifests of hashes, receipts or provenance files.** Git identifies content.
- **Builds and tests go through** `python tools/run.py --name <name> --inputs <paths> -- <command>`. It keeps output short and skips repeats. Do not read whole logs: search them, or read the tail.
- Read files in parts, and search before you open anything large.
- **Fit the ticket's size budget, by design.** `pm.py submit` counts changed lines across both repositories: GCC lines added plus removed, project code, tools and docs added plus removed, and test lines added under `tests/`. The budget is 300 for light, 500 for standard and 800 for deep tickets (`harness/policy.json`). Choose a design that fits before you write code. If the acceptance cannot be met within it, say so in your first request with an estimate and a proposed split into tickets that each deliver something working; do not find out at submit. Give the running total in every commit request. Only the owner can approve `--override`, or the lead when the extra size does little harm (owner, 2026-12-06). Use it only on that written approval.
- Hooks enforce most of this. If one refuses a command, do not look for a way around it. Change approach, or ask.

## Keep the disk small

- Everything in your worktree is deleted when the ticket merges. Keep nothing there that must outlive the ticket.
- The GCC checkout, toolchain and build trees live once, in the shared build area (`.work/_shared`). Never copy them.
- There are two GCC trees: `gcc`/`gcc-build` (lane gcc) and `gcc-2`/`gcc-build-2` (lane gcc2; dispatch sets `KNC_GCC_SLOT=2`). Use only your lane's tree and never touch the other one.
- One build per tree at a time. Both lanes merge into one `knc`, so rebase your branch on `knc` before submit.
- No per-attempt, per-run or dated output folders. Overwrite the previous output, and delete what you no longer need.
- Large inputs and outputs stay out of git. Ask the lead if something truly must be kept.

## Build cheaply

- A change to any i386 `.md` file regenerates headers that most of `cc1` includes, so the next
  build takes about 20 minutes. Do not run `make` inside `.work/_shared/gcc-build/gcc` (for
  example `make ... i386-knc.o`). Without the top-level variables it rewrites `mddeps.mk` empty,
  and every later `.md` edit is then silently not rebuilt (found by S3-09, 2026-11-04). The full
  build through `tools/gcc_build.py` is incremental, and it is the only build to run.
- `i386-knc.h` reaches nearly all of `cc1` through `i386-protos.h`, so one edit there costs a
  near-full rebuild (S3-25: 28 minutes for one prototype). An edit to `i386-knc.cc` alone costs
  about 3 minutes. Make a helper `static` in `i386-knc.cc` when only that file calls it. Add
  every new prototype a ticket needs in one edit, before the first full build.
- Commit the GCC change before the full build. `tools/gcc_build.py` stamps the tree it built,
  and a build of uncommitted edits is stamped "not clean". That forces the next ticket to rebuild
  for nothing (S4-09, 2026-11-04).
- While a build runs, wait for it once (a long timeout, or the wrapper's own wait). Do not poll
  it: every check costs a tool call and tokens.
- Fix every error a failed build reports before rebuilding. Never start a second build of the
  shared tree while a `make` is building in `.work/_shared/gcc-build`. A `make` in another tree
  (the x86 check's trees under `.work/_shared/portability*`, or the other project's builds) does
  not block it. Check with the Cygwin toolchain's `ps -l` and each process's working directory.
- Codex engineers build GCC in a private build tree, `../_shared/<TICKET>/gcc-build` (owner
  2026-11-30; the sandbox cannot replace outputs the lead's account created in the shared
  `.work/_shared/gcc-build*`).
  - The launcher sets `KNC_GCC_BUILD` to that tree and `KNC_GCC_SLOT` to the ticket's slot.
    `tools/gcc_build.py`, `tools/check` and the staging helpers then use the private tree.
  - The first build configures from slot 1's options and is a full build of about 30 minutes.
    Later builds are incremental.
  - Never build in the shared trees. The lead builds them at submit.
  - Claude engineers build as below.
- Build the shared tree through `python tools/run.py --name <name> -- python tools/gcc_build.py
  --if-stale`, never with a bare `make` there. It skips the build when the tree is clean and
  already built, and its stamp is only right if every full build goes through it (S3-24).
- Never run `git worktree prune` on the shared GCC repository. The x86 check's worktrees are
  registered with Cygwin `/cygdrive/...` paths, which Windows git reports as "prunable" although
  they exist, so pruning breaks them (S4-13, 2026-11-04).
- x86, the drill, ICE sweeps and the trunk build run in batch-check tickets, not in each ticket,
  unless your ticket says otherwise (`docs/DEVELOPMENT_CYCLE.md` section 4).
- Do not start the x86 check yourself, even when your ticket asks for x86 identity: it takes about
  4 h and dies with your session (S8-13, S8-14). Submit with "x86 not run, batch". A ticket's
  x86-identity item is met by the lead's next batch check on `knc` (owner 2026-11-30), not per ticket.

## Test first

Code tickets: a `test(<ID>): ... [red]` commit that fails for the expected reason, then the
smallest passing change, then an optional refactor. Tests must be able to fail. Do not weaken,
skip or `xfail` a test to make progress.

## Model before optimizing

A ticket that makes code or a compiler heuristic faster follows `.claude/skills/model-first/SKILL.md`
(Codex: read that file; Claude loads it as a skill). The tier comes from the ticket's `depth`. KNC values
come from `docs/research/knc-machine.yaml`, never from memory. For a loop or kernel on one core, get the
bound and the prediction from knc-twin (its own repository beside this one since 2026-11-16: `../knc-twin/SKILL.md`, `python ../knc-twin/scripts/knc_twin.py`, or the installed skill;
`from_gcc_s.py` reads our `.s` output). Report its status, assumptions and unsupported forms as it prints
them; a twin cycle count is a prediction, never a measurement. On the 105 held-out compiled loops of knc-twin 0.4
the median error is 3.1% and the worst 17.9%, and it picked the right winner in 39 of 39 pairs more than 5% apart
(../knc-twin/references/validation.md). Those loops come from HPCG and one sparse microbenchmark family, so any other
loop shape is still an estimate (the 0.3 trial in docs/research/knc-twin-trial.md found 12-32% error). Use it for
bounds, mechanisms and large differences, never to choose between variants within about 20%; those are decided on
the card. Until knc-twin ticket T1-03 (its own repository) lands, `bounds` dependency_critical_path on a trace is a cold-start estimate, not a
floor. Put the Model table in the ticket note or the research note before the first timed run. Not for
correctness, ABI or build tickets.

The knc-optimize skill (`.claude/skills/knc-optimize/SKILL.md`) is the checklist for KNC practice on the same
tickets. A LEAD-REQUEST for a timed card job states the predicted result per arm (model and knc-twin, the gate it
must pass, the twin's status) before its card_run lines; the lead does not queue a timing job without it (owner,
2026-12-05). Profile-only and correctness-only jobs say so. If the model says the gate is out of reach, ask first.

## Every language GCC-KNC accepts

A ticket that adds or widens a transformation shows it on C, C++ and Fortran (owner, 2026-12-06: "any optimization we did can spread across all kind of code"). Acceptance includes at least one C++ positive and one Fortran positive written as users of those languages write them (C++ containers, iterators or range-for; Fortran DO loops with 1-based indices, assumed-shape or pointer arrays). A form the pass cannot take is named in the note with its reason. Sprint 17C (docs/sprints/SPRINT-17C.md) widens the passes that landed before this rule.

## Report results as they are

A test that has not run on the card has not passed natively. Never invent or extrapolate a
result. Report infrastructure failures as infrastructure failures.

## Do not change

`tests/acceptance/`, `docs/adr/`, `harness/`, `.codex/`, `work/tickets/`, this file, or
milestone criteria. Ask if you think one is wrong. Do not push or merge.

## Third-party material

ADR-0013 in short. It applies to intrinsics, math and any code that follows a vendor document.

- Take only interface facts from Intel's documents: names, prototypes, constants, mask behaviour,
  the instruction an intrinsic maps to, and instruction semantics. Write everything in your own
  words and code.
- Never paste Intel text, pseudo-code, tables, examples or header text into code, comments,
  tests, tickets or commit messages.
- Never open ICC headers (`zmmintrin.h`, `immintrin.h` from ICC), Intel SVML or `libimf`. Never
  read the Intrinsics Guide XML, and do not read ISPC code unless your ticket says so.
- Cite a source by reference (ISA manual section and page, ICC guide GUID), never by quotation.
- A KNC hardware or runtime fact in code, comments or notes cites its R-number from
  `docs/research/knc-references.md` with page, and says whether it is verified (read in the source),
  reported (secondhand) or inference, and whether the hardware was production or pre-production. If the
  source is not in the index, ask the lead to add it.
- Copy third-party code only when your ticket allows it. Keep its licence notice in its own file
  (ADR-0011, ADR-0013 point 6).
- Name Intel products only factually ("for the Intel® Xeon Phi™ x100 coprocessor"). Never
  "official", "certified" or "Intel-approved".

## Compiler rules

- KNC never sets `TARGET_AVX512F` or any SSE or AVX flag. Vector patterns go in `gcc/config/i386/imci.md`, conditioned on `TARGET_KNC`.
- The donor GCC is a reference. Check that a mechanism still exists before porting anything.
- Keep shared i386 changes minimal and in separate commits.
- No implicit fast-math or precision change. Vector divide and square root stay scalar until proven correct for that mode.
- Do not hide a cost. Spills, helper calls and memory transfers must be visible to the optimizer.
- Do not emit opaque bytes to get around the assembler's architecture checks.
- Do not tune to one program. This is a general-purpose compiler.

## Environment

- Compilers run on the host, and programs run on the card. Engineers do not start card jobs: leave the built, linted card binaries under `.work/_shared/<ticket>/` and name them in the submit note, and the lead runs them through `tools/card_run` (the lead coordinates card time with the PhiWeather session). Other projects' folders are read-only.
- A native check program that runs longer than about a minute splits its work across every CPU it is given (`sched_getaffinity`, one worker per CPU), so the lead can run it with `card_run --threads 240`; say in the submit note how to run it. A single-threaded native check is only for crash diagnosis or single-core timing.
- Workstation: 48 threads, about 104 GB of memory. Use half the host threads for one build (`make -j24`; `tools/gcc_build.py` does this by default); when several builds run at once, split those 24 jobs between them.
- Tools live in the project toolchain (`toolchain/manifest.json`, root `.work/_shared/toolchain`; `tools/doctor` checks it). Put its `cross/bin` and `cygwin/bin` on `PATH` and use that Cygwin's `python3`, `gcc` and `make`.
- GCC checkouts need `core.autocrlf=false` and `core.fileMode=false`.
- Keep build trees, dumps, sysroots and vendor documents out of git.
- Commits are `test(ID): ... [red]`, `feat(ID): ...`, `fix(ID): ...`, `refactor(ID): ...`, or `docs(ID): ...`. Give the reason, and the source (ISA section, paper or donor file) where relevant.
