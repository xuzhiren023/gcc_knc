# S15-34: ECC on/off/on plan for the 7120P (bandwidth proposal P6)

2026-11-19. Plan only. The engineer touched no card, ssh session, MPSS setting or system
configuration. The lead runs every change and every restore, in a card window agreed
with knc-boinc and PhiWeather (the owner approved the experiment on 2026-11-19, with
the lead's conditions in the ticket). Source labels follow `knc-references.md`:
**V** read in the source here, **R** reported, **E** inference.

Lead answers (2026-11-19): the window is not set. The card is with PhiWeather and knc-boinc
for about 3 hours from roughly 10:30 EST, and an ECC reset kills every project's work, so the
lead books a separate **exclusive** window with both projects and the owner; this plan assumes
one. S15-30's P2 winner is not known yet: the P2 rows are conditional and run only if a winner
exists by the window, otherwise the original settings only (omit the P2 flags).

## Sources: the documented way to switch ECC

| Fact | Source | Label |
| --- | --- | --- |
| ECC is optional on the card's GDDR5 interface | R01 p.27 (index); datasheet text "option to enable ECC" | V |
| CLI: `micsmc --ecc [status\|enable\|disable]` returns or changes the ECC state on all coprocessors; `-a` skips `--ecc` | Colfax/Vladimirov 2nd ed. (R19) printed p.69, section 1.5 | V text, Linux host, MPSS 3.x era |
| Sequence for MPSS 2.1/3.0 era: reset the card to ready, set ECC, wait for ready, restart the card; the same listing then restarts the MPSS service | Rahman (R02) printed p.109, Listing 7-3. Its text mixes `micctrl` and `micsmc` spellings, so treat the order as the evidence, not the flag names | R |
| `micinfo` Board group prints "ECC Mode" (sample shows Enabled) and the Memory group prints "GDDR Size" | R02 printed p.109 | V sample, old MPSS |
| Windows GUI: MicSmc Advanced > Settings puts the card in maintenance mode, changes ECC, restarts the coprocessor; failures go to the Error Log | R02 printed p.187-188 | R |
| Windows MPSS 3.8 commands: `micctrl -s` status, `-r` reset to ready, `-w` wait, `-b` boot, `--start` boot all | MPSS 3.8 Windows README 328510-001US, section 2.2.3-2.2.4, p.7 | V |
| Historical gain: 177 on / 192 off GB/s STREAM triad, pre-production 7120P, MPSS 2.1.6720-15 (+8.47%) | R09 p.5 | R, pre-production |
| A second report claims 20-27% from ECC off | Fang et al., ICPE 2014 (R07), "ECC Effects" paragraph, citing another source | R, secondhand, not used for the prediction |

Answers to the ticket's questions, with their level of evidence:

- **Command.** Linux form `micsmc --ecc disable|enable|status` (R19 p.69). On this Windows
  host the equivalent is `MicSmc.exe --ecc ...` or the MicSmc GUI Advanced > Settings (R02
  p.187). **Step 0 of the checks confirms the flag exists in the installed 3.8.6 build before
  any change.** No local source documents the 3.8.6 Windows flag spelling: that is a gap, not an assumption.
- **Reset or reboot.** Every source requires the card to be in the reset ("ready") state or
  maintenance mode, and the card to be booted afterwards (R02 p.109, p.187). No source
  documents a host reboot or a flash update (`micflash`) for ECC. Do not flash. If the card
  does not boot after the change, stop and escalate.
- **Memory size (E).** ECC check bits come out of the same GDDR, so the usable size should
  rise by about 1/31 when ECC is off (about 0.5 GB of 16 GB). The R02 p.109 sample,
  7936 MB with ECC enabled, equals 31/32 of 8 GB and is consistent with that, but it is one
  old sample. Record `GDDR Size` and `MemTotal` in all three states and report the change
  as measured, not assumed. A different size changes the physical page set, so it also
  changes the mapping the P2 work depends on.
- **Running work.** A reset kills every process on the card, ends ssh sessions and empties
  its RAM file system (staged binaries, COI scratch). The owner's OS settings
  (CURRENT_STATE "Card OS state set by the owner, 2026-11-11") are lost at a card reboot
  and must be reapplied after each boot. No job of any project may be running or queued.

## Read-only checks

Run these in an earlier window, about 3 minutes, no change. Nothing in this section writes.

1. `MicSmc.exe --help` under a 60 s watchdog the lead started, to see whether `--ecc` is
   listed. MicSmc hung in the driver on 2026-11-09 (CURRENT_STATE card health): if it hangs,
   do not retry, note it, and use the GUI path or stop. Never kill a process another
   project started.
2. `micctrl -s` (expect online) and `micinfo -group Board` (record `ECC Mode`, stepping, SKU)
   and `micinfo -group Memory` or the full `micinfo` (record `GDDR Size`, `GDDR Speed`).
3. `python tools/card_run --threads 4 --timeout 120 --file ../_shared/S15-34/ecc_probe.sh sh ecc_probe.sh`
   (kernel, `MemTotal`, hugepage sysctls, hugetlbfs mount, governor, frequency, temperature,
   filtered dmesg for ECC or machine-check events). This is the "A0" record: the restore target.
4. Ledger check: no foreign job running or queued; knc-boinc and PhiWeather agree the window
   in writing on their tickets.
5. Write the restore target down: ECC Mode Enabled, `GDDR Size`, `MemTotal`, kernel string, governor
   `performance`, `nr_overcommit_hugepages` 4096, hugetlbfs at `/mnt/huge`, `huge_page=1` on the kernel line.

## Decision rule

Written before any run; the lead does not change it after seeing a number.

Metric: median of the 5 samples of each case, decimal GB/s, as printed by `membw.mic`.
ON baseline for a case = mean of the A1 and A2 medians (tier 1) or the A1 median (tier 2).
Gain G = B / ON - 1.

Validity gates. If any fails, the result is "no result" and no gain is claimed:

- V1 state: B shows ECC Mode Disabled; A2 shows Enabled with `GDDR Size` and `MemTotal` equal to A1.
- V2 drift: A2 and A1 tier-1 medians agree within 3% each. (Same bar as the doc's 3% reference drift.)
- V3 stability: in each state, sample spread (max - min) / median is at most 5% for the scored cases, `membw` validation passes, the config record shows the same page backing in all three states, frequency equal, temperature within 10 C.
- V4 health: no uncorrectable ECC or machine-check line in the dmesg filter in any state; correctable counts are recorded and reported, not used to decide.

Decision (tier-1 read at 120 threads with the original settings is the scored case):

- **kill** ECC-off as a speed policy if any gate fails, or read G is below 5%, or the owner finds it unacceptable. A kill is a finished result, not a failure.
- **go, as a documented option** if read G is 5% or more and no scored case is more than 2% slower with ECC off. 10% or more is "clear"; 5-10% is "small, say so".
- **above 15%** exceeds the doc's 0-15% prediction: do not publish a number until a second off/on cycle on a fresh boot reproduces it (owner decision, new window).
- **Interaction with P2.** Let R_state = (P2 winner) / (original settings) for read120 and triad60. If |R_B - mean(R_A1, R_A2)| is 5 percentage points or more, report an ECC/mapping interaction: the P2 winner is then specific to the ECC state and any release note gives it per state. If P2's own ON gain is under 5%, P2 is killed by its own rule and the P2 cases here are reported only. If P2 stages nothing in time, run the original settings only (saves about 4 minutes).
- A loss of error protection is never counted as a free software gain; there is no compiler or runtime default that changes ECC.

## Switch off

The lead runs, as Administrator, with the card idle and the window confirmed:

1. `micctrl -s` (online).
2. `micctrl -r` then `micctrl -w` (expect `ready`).
3. `MicSmc.exe --ecc disable`, or MicSmc GUI Advanced > Settings > ECC off (the GUI does the maintenance mode and restart itself, so skip step 5 for it).
4. `MicSmc.exe --ecc status` (expect disabled; it may only change at the next boot, E).
5. `micctrl -b` then `micctrl -w` (expect `online`); if `-b` is refused use `micctrl --start` (MPSS 3.8 README 2.2.4).
6. `micinfo -group Board` (expect `ECC Mode : Disabled`) and `GDDR Size`.
7. Reapply the owner's OS state recorded in A0 (governor, `nr_overcommit_hugepages`, `/mnt/huge`) exactly as the owner did on 2026-11-11, then run `ecc_probe.sh` and a hello job.
8. Run the matched jobs below with label `B`.

Stop rule: if any step fails or takes more than its share, go straight to "Restore to on" and escalate. No `micflash`, no host reboot, no guessed registers.

## Restore to on

1. `micctrl -r` then `micctrl -w` (expect `ready`).
2. `MicSmc.exe --ecc enable` (or the GUI), then `MicSmc.exe --ecc status` (expect enabled).
3. `micctrl -b` then `micctrl -w` (expect `online`; `micctrl --start` as above).
4. Reapply the owner's OS state, as in Switch off step 7.

## Restore check

All must match the A0 record, else the card is not restored and the lead escalates before any other project resumes:

- `micinfo -group Board` shows `ECC Mode : Enabled`.
- `GDDR Size` and `MemTotal` equal the A0 values; the kernel string is unchanged.
- `ecc_probe.sh` shows governor, `nr_overcommit_hugepages` 4096, `/mnt/huge`, huge page count and cmdline as in A0, and no new ECC or machine-check lines.
- Hello job passes; tier-1 jobs (A2) agree with A1 within 3% (gate V2).

## Matched card jobs

Same binary, same arguments, same order in each state; only the ECC state differs. Staged in
`.work/_shared/S15-34/` by the engineer (reused binary `.work/_shared/S11-05/membw.mic`, nothing built):

- `ecc_probe.sh`: read-only snapshot described above.
- `ecc_jobs.sh`: `sh ecc_jobs.sh LABEL TIERS BUDGET_S [P2 flags]`. Settings are the sweep.sh third-sweep references (2 GiB per array, 32 passes, 5 repeats).

Lead command lines (from a worktree under `.work`, as in the membw README; `<P2>` is the S15-30 winner's options, or empty):

```text
A1: python tools/card_run --benchmark --threads 240 --timeout 600 --file ../_shared/S11-05/membw.mic --file ../_shared/S15-34/ecc_probe.sh ../_shared/S15-34/ecc_jobs.sh A1 12 420 <P2>
B : python tools/card_run --benchmark --threads 240 --timeout 600 --file ../_shared/S11-05/membw.mic --file ../_shared/S15-34/ecc_probe.sh ../_shared/S15-34/ecc_jobs.sh B 12 420 <P2>
A2: python tools/card_run --benchmark --threads 240 --timeout 300 --file ../_shared/S11-05/membw.mic --file ../_shared/S15-34/ecc_probe.sh ../_shared/S15-34/ecc_jobs.sh A2 1 0 <P2>
```

(`card_run` passes `ecc_jobs.sh` as the program; if the card has no executable bit on it, the lead's usual form `... ecc_jobs.sh` with `sh` as in the S11-05 commands applies.)

| Tier | Cases (per state) | States |
| --- | --- | --- |
| 1 | read 120 threads small pages; triad 60 threads huge pages; the same two with the P2 flags | A1, B, A2 |
| 2 | triad 120 threads (original, P2); write 60; copy 60; GEMV fp32 at 120 threads and int8 at 240 threads, shape columns 4096 | A1, B |

Tier-2 cases are skipped after the budget (420 s) passes, so a slow state loses breadth, not tier 1.
Per-case cost is capped by membw's own 90 s alarm. Save the three outputs next to the ticket results
(`.work/_state/s15-34-card/`), and record the after-boot state of each.

## Card minutes

| Step | Minutes |
| --- | --- |
| A1 measurement, ON | 8 |
| Switch off, boot, OS state, probe, hello | 12 |
| B measurement, OFF | 8 |
| Restore to on, boot, OS state, probe, hello | 12 |
| A2 measurement, ON control | 4 |
| Slack | 1 |

Total: 45 minutes card window (20 measurement + 25 transitions), exclusive, matching the doc.
The read-only checks above are about 3 minutes more, in an earlier window. Hard cap 60 minutes: if
over cap, restore and stop. A non-boot after either transition is the main risk and takes the window beyond the cap; the owner is told at once.

## What a win would mean for the S15 release

Most likely: a documented, owner-chosen platform option, not a default. In the S15 release notes
and owner guide: how to check the ECC state (`micinfo`), how to switch it with the vendor tool and
restore it, the measured gain per workload with its exact configuration (MPSS 3.8.6, this 7120P),
the gain in usable memory (measured, about 0.5 GB expected), and the cost: no detection or
correction of memory bit errors. Results from this card do not carry to other cards or boards.
Nothing in GCC-KNC, `-mphinix` or the libgomp runtime changes ECC; at most a diagnostic prints
the ECC state next to a bandwidth result so a number is labelled with the state it was measured in.
A phase 2 ticket would be documentation only (and a read-only line in a bandwidth diagnostic), with
x86 unchanged. A kill needs no release change beyond a one-line note that ECC off was measured and rejected.
An ECC-off P2 interaction would be written into the P2 release option's documentation per ECC state.

## Result (2026-11-20): NO-GO as a speed policy

What was run: the owner switched ECC off at about 15:03 EST on 2026-11-20 and kept Turbo on. There was no
return-to-on (owner's decision: he could not run an on/off comparison, so the card stays off). The lead ran
the matched jobs after the one reboot: the `membw` set `B` (`.work/_state/s15-34-card/B.out`, 142 s, same
boot before and after, exit 0) and the S15-68 probes `map` and `fixed` (`.work/_state/s15-68-card/map-eccoff.out`,
`fixed-eccoff.out`). The read-only state (`probe-off-early.out`) shows `mem=16384M` and `MemTotal`
15886504 kB; the dmesg ECC/MCE filter printed no line.

**Cross-boot caveat.** The ECC-on side is not a control from this window: A1/A2 were never run. The ON
numbers come from earlier boots (S15-33 B, ECC on, Turbo on; S15-68 `map` 07:33 and `fixed` 11:20 EST,
boot 7947cfd6). Differences of about 1-2% are inside boot-to-boot and run-to-run spread (S15-33's own
A2/A1 drift was up to -0.5% on read and +1.1% on write, and one GEMV case moved -10.9%), so a 1-2% gap in either direction is
not a finding. Nothing here measures ECC alone with the plan's three-state control; gates V1 (A2 state) and
V2 (A2/A1 agreement) cannot be evaluated, so the result is a cross-boot comparison only.

Numbers recomputed from the files (median of each case's 5 samples, decimal GB/s):

| Case | ECC on | ECC off | Change |
| --- | ---: | ---: | ---: |
| membw read 120 threads, small pages (S15-33 B vs B.out) | 191.79 | 193.06 | +0.7% |
| membw NGO write 60 threads (S15-33 B vs B.out) | 175.85 | 178.07 | +1.3% |
| map `block`, full-card read, 120 threads | 203.49 / 202.95 (two rows) | 199.61 / 199.78 | -1.9% / -1.6% |
| fixed-work `block` at 120 threads (3 rows) | 203.12, 203.01, 202.97 | 199.71, 199.88, 199.99 | -1.5% (median 203.01 to 199.88) |
| map `wblock@60`, full-card write | 171.98 | 175.89 | +2.3% |
| map `conc1@16`, one channel read | 13.5 | 16.06 | +19% |
| map `conc1@32` / `conc1@60` | 13.47 / 13.19 | 16.52 / 16.59 | +23% / +26% |
| map `wconc1@16`, one channel write | 11.59 | 14.81 | +28% |
| map `comb@60`, combined read | 200.22 | 185.99 | -7.1% |

The `membw` set was also run for triad, copy and GEMV with ECC off only (triad 60 huge 185.67, write 60 178.07, copy 60
178.70, GEMV fp32 120 105.36, GEMV int8 240 71.20); S15-33 has no matched ECC-on row for triad, copy or fp32 at
these settings on this boot, so they carry no verdict. Triad 120 threads (74.92) is a known
oversubscribed case, not a gain or loss.

**Decision rule applied.** The scored case is tier-1 read at 120 threads. Read G is +0.7% by `membw` and
-1.5% to -1.9% by the block probes, all below the 5% bar, and some full-card read rows are slower. By the
rule written before the run: **kill ECC-off as a speed policy.** The prediction was 0-15%; the result is
at or below its floor, and the historical 8.47% (R09) is not reproduced on this card. The P2 interaction test
does not apply: P2 (S15-30) was a no-go and ran no flags here. No error line in dmesg; nothing unacceptable
to report beyond the owner's own note that the card runs unprotected while off.

**Correction to S15-68.** S15-68's model took the 16 channels as the binding server and bounded ECC off at
about 4-12% read from R09. The measurement says otherwise. ECC off raises what one channel serves (read
+19 to +26%, write +28% in the `conc1`/`wconc1` cases) but not the full-card rate (-1.5 to -1.9% read, +2.3% write).
So per-channel service is not what limits the full-card read; something else upstream (the ring, tag
directories or core-side occupancy) binds first. The "channels are the binding server" verdict in S15-68 should
be withdrawn, and its ECC-off bound replaced by this measurement. Counting an unprotected card as a gain would
also be wrong in any case.

**Release effect.** One line in the release notes: ECC off was measured on this 7120P and rejected (no full-card gain).
No compiler, runtime or `-mphinix` change. Recommend the owner re-enable ECC (`--ecc enable`, see Restore to on and Restore
check) at the next host visit; the card currently runs with ECC off.
