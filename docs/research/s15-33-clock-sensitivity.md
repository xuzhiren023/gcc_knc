# S15-33: core clock versus memory clock sensitivity on the 7120P (bandwidth P5)

2026-11-19. Plan written before any run; the card result is in "Result" below (window 19:19-19:39
EST, Turbo changed and restored by the owner). The lead runs every change, restore and card job, in a window agreed with knc-boinc and
PhiWeather (owner approval for P5: ticket note, 2026-11-19 10:43 EST).

**Result of the source review.** The 7120P under MPSS 3.8.6 has exactly one documented, reversible
clock setting a host administrator can change at run time: **Turbo mode on/off**. It moves the core
clock between the base 1.238 GHz and opportunistic turbo bins up to 1.333 GHz (at most +7.67%) and
needs no card restart. **No documented interface sets the memory clock**: GDDR speed is read-only
in every inspected interface and the SKU has a single documented speed, 5.5 GT/s. So P5 can measure
core-clock sensitivity directly (two documented operating points, fixed memory rate), but its
"two memory points" half is closed: memory-side sensitivity is only inferred by elimination, and
the memory-side interventions are P6 (ECC, S15-34) and P13 (controller policy, S15-41).

Labels: **V** read in the cited original during this ticket; **R** reported or project measurement;
**E** inference. Vendor facts are paraphrased (ADR-0013).

## Documented clock controls

| Control | Interface | Who can write | Documented effect and range | Restart | Use here |
| --- | --- | --- | --- | --- | --- |
| Turbo mode | `MicSmc.exe --turbo status/enable/disable mic0` [PCP p.46]; GUI Advanced Settings [PCP pp.17-22]; `mic_set_turbo_mode` [LMM] | Administrator (root) only; others read-only [PCP pp.18-19; LMM] | Lets the card pick turbo P-states above P1; the bin depends on active cores, current, power and temperature, with no guarantee of any turbo bin [C5 pp.57-58]. 7120P: base 1.238 GHz, turbo 1.333 GHz [R12 p.9 V; R19 printed p.10]. May be unavailable in some power-state settings [PCP pp.18,22]. Turbo exists only on 7120 SKUs [C5 pp.13,58] | No [PCP pp.19,22] | **The one change** |
| P-state management and idle states (`cpufreq`, `corec6`, `pc3`, `pc6`) | `--pwrenable`, `--pwrstatus` [PCP p.46]; `micctrl --pm` / `PowerManagement` [C2 p.135] | Administrator | `--pwrenable` disables every feature not listed [PCP p.46]; vendor recommends the defaults unless Intel directs otherwise [C2 p.135] | Card restart [PCP pp.19,22] | No: restart, foot-gun, not a clock operating point. Read `--pwrstatus` only |
| Power limits PL1/PL0 and windows | `mic_set_power_limit0/1` [LMM]; SMC IPMB commands [C5 pp.71-72] | Administrator / BMC | Throttle triggers: PL1 (default 105% of TDP) drops about 100 MHz, PL0 (default 125%) drops to about 600 MHz [C5 pp.65-66]; three limits shown by the control panel [PCP p.40] | Not stated | No: a throttle trigger gives an oscillating clock, not a fixed point; no CLI |
| Forced / external throttle | SMC OEM IPMB commands [C5 pp.73-75] | Out-of-band BMC | Drops to the lowest frequency | - | No: no host path on this workstation (E), not a stable point |
| Core ratio hardware | Clock generator; core domain 600 MHz to part maximum in 25 MHz steps [R01 p.17 V] | Coprocessor OS PM software, demand-based [R01 pp.35,66-69 V] | Architectural capability, not a user procedure | - | No: no documented user control; MMIO excluded |
| Card Linux cpufreq sysfs | `/sys/devices/system/cpu/cpuN/cpufreq/` on the card | Card root (generic Linux) | Not described in any inspected KNC/MPSS vendor document | - | No: read-only discovery only |
| Memory (GDDR) clock | Set by flash bootstrap at card init before training [R01 p.40 V]; read by `MicInfo.exe`, `mic_get_memory_speed/_frequency` (get-only) [LMM] | Nobody, through a documented interface | 7120P: 5.5 GT/s only [R12 p.9 V]; 2.8 GT/s-to-maximum is an architectural range [R01 p.17], not a supported setting | - | **Branch closed** |

Thermal and timing facts that constrain the plan: throttle at Tthrottle 104 C, fans ramp near
Tcontrol about 82 C [C5 p.18]; on throttle the card steps down about 100 MHz per step to Pn [C5
p.19]; one clock source for all active cores [C5 p.57]. The TSC tracks the current core frequency
and is a wall clock only at P1 [R01 p.26 V], and the installed card configuration selects
`clocksource tsc` (read-only look at `C:\Program Files\Intel\MPSS\global.xml`, 2026-11-19; it also
lists `cpufreq`, `corec6`, `pc3`, `pc6` all on; the live state is unverified). Card-timed rates at a
turbo point may therefore be wrong; the plan checks the card clock against host time (rule step 1).

**R, project:** C12 (card 2026-11-08) saw 1,238,094 kHz in every phase, FMA at 162 W and stream at
192 W, die 56-72 C, governor `performance` (knc-characterization.md C12, S6-03). So either Turbo is
disabled now or no turbo bin was granted at 60 active cores; the read-only facts decide which.

## Measurement plan

ABA at fixed memory rate: block A1 at the recorded Turbo mode T0, block B at the other mode T1,
block A2 back at T0. Each block is one exclusive `card_run` (about 5-7 min): read (third-sweep case
2, 120 threads), NGO write (case 40, 60 threads), GEMV int8 (GEMV case 18, 240 threads) and fp32
(case 14, 120 threads), then C12 at 60x4 (FMA, the issue-bound control whose rate is the effective
core clock; plus its stream phase and rail power). A 1 s card sampler logs cpufreq kHz, micras
temperature and power per phase. Card occupancy about 18 min, cap 22 min; transitions about 2 min.
A1 alone is the "log clocks, temperature and throttle under read, NGO write and GEMV" step.

Gates before booking the window: MicSmc `--help` lists `--turbo`, `--pthrottle`, `--tthrottle`; the
Turbo status is supported (if unsupported, run A1 only and close the core branch); the facts job
shows readable cpufreq files. Stop rules: a MicSmc call hangs over 60 s (the management path wedged
on 2026-11-09; do not kill a process stuck in the driver), a throttle state goes active, die
temperature reaches 95 C, or the card boot id changes: restore T0, stop, escalate.

### Read-only facts

Lead, elevated PowerShell at the repository root. Output files are overwritten per label.

```powershell
$M = 'C:\Program Files\Intel\MPSS\bin\MicSmc.exe'; $O = '.work\_shared\S15-33\out'
function Snap($l) { & $M --turbo status mic0; & $M -f mic0; & $M -t mic0; & $M --pthrottle mic0; & $M --tthrottle mic0 }
& $M --version | Out-File -Encoding utf8 "$O\host-facts.txt"
& $M --help | Out-File -Encoding utf8 -Append "$O\host-facts.txt"
& 'C:\Program Files\Intel\MPSS\bin\micctrl.exe' -s | Out-File -Encoding utf8 -Append "$O\host-facts.txt"
& 'C:\Program Files\Intel\MPSS\bin\MicInfo.exe' | Out-File -Encoding utf8 -Append "$O\host-facts.txt"
& $M -i mic0 | Out-File -Encoding utf8 -Append "$O\host-facts.txt"
& $M --pwrstatus mic0 | Out-File -Encoding utf8 -Append "$O\host-facts.txt"
Snap pre | Out-File -Encoding utf8 "$O\host-pre.txt"    # T0 = the --turbo status shown here
```

Record T0, the idle core frequency, GDDR speed and frequency (MicInfo), stepping, flash/SMC and
uOS versions. After each block: `Snap A1 | Out-File -Encoding utf8 "$O\host-A1.txt"` (B, A2 alike).

### Change

After A1, set the mode that is not T0, then confirm it:

```powershell
$M = 'C:\Program Files\Intel\MPSS\bin\MicSmc.exe'
& $M --turbo enable mic0      # if T0 is disabled; if T0 is enabled use: & $M --turbo disable mic0
& $M --turbo status mic0
```

Wait 30 s (no settle time is documented; no restart is needed), then run block B.

### Restore

After B, return to T0, then confirm it:

```powershell
$M = 'C:\Program Files\Intel\MPSS\bin\MicSmc.exe'
& $M --turbo disable mic0     # if T0 is disabled; if T0 is enabled use: & $M --turbo enable mic0
& $M --turbo status mic0
```

### Restore check

Before and after A2:

```powershell
$M = 'C:\Program Files\Intel\MPSS\bin\MicSmc.exe'
& $M --turbo status mic0      # must equal T0 in host-pre.txt
& $M -f mic0                  # idle core frequency as in host-pre.txt
& $M --pthrottle mic0; & $M --tthrottle mic0   # inactive, counts as in host-pre.txt
```

Then A2 must reproduce A1 under the rule's drift limits, and its card snapshot must show the same
governor and available frequencies as A1. If the status is T0 but A2 drifts, record it and escalate
to the owner; try no other setting. The card ends at its recorded configuration.

### Card jobs

Stage once with `python tools/s15_33_clock.py stage` (copies the block script, `membw.mic` from
S11-05 and `knc-char.mic` from S14-54 to `.work/_shared/S15-33/`). From the repository root:

```text
python tools/card_run --threads 1 --timeout 60 .work/_shared/S15-33/clockblock.sh facts
python tools/card_run --benchmark --threads 240 --timeout 600 --receipt .work/_shared/S15-33/out/A1.json --file .work/_shared/S15-33/membw.mic --file .work/_shared/S15-33/knc-char.mic .work/_shared/S15-33/clockblock.sh A1 | Tee-Object .work/_shared/S15-33/out/A1.out
python tools/card_run --benchmark --threads 240 --timeout 600 --receipt .work/_shared/S15-33/out/B.json --file .work/_shared/S15-33/membw.mic --file .work/_shared/S15-33/knc-char.mic .work/_shared/S15-33/clockblock.sh B | Tee-Object .work/_shared/S15-33/out/B.out
python tools/card_run --benchmark --threads 240 --timeout 600 --receipt .work/_shared/S15-33/out/A2.json --file .work/_shared/S15-33/membw.mic --file .work/_shared/S15-33/knc-char.mic .work/_shared/S15-33/clockblock.sh A2 | Tee-Object .work/_shared/S15-33/out/A2.out
python tools/s15_33_clock.py decide    # add --throttle-seen if any Snap showed throttling
```

If A1 takes over 8 min, stop after A1 (no change) and re-plan rather than change B's cases.
`membw.mic` (built 2026-11-12 from the S11-09 source) has not run on this card under MPSS 3.8.6;
A1 is its baseline, and only A/B ratios are used.

## Decision rule

Written before any run; `tools/s15_33_clock.py decide` applies it. Rates are medians of five samples;
FMA is the mean of C12's two FMA phases. A = mean of A1 and A2.

1. Timing. r = host elapsed (receipt `card_minutes`) / card elapsed (block `CLOCK` lines). If
   r(A2)/r(A1) differs from 1 by more than `TIMING_MAX` = 0.01: no verdict. If r(B)/r(A) does, the
   card clock changed rate with the mode: divide every B/A ratio by r(B)/r(A) and say so.
2. Operating points. df = FMA(B)/FMA(A) - 1. If |df| < `DF_MIN` = 0.04, there are no two distinct
   documented operating points under load: the core branch closes as "no reachable difference".
3. Stability. A workload with |A2/A1 - 1| > `DRIFT_MAX` = 0.02 gets no verdict.
4. Elasticity e = (B/A - 1)/df_w, where df_w is the workload's own reported cpufreq change when the
   reported frequency tracks df within 2 points (a workload whose clock did not change gets
   "clock-unchanged"), otherwise df. e <= `KILL_E` = 0.25: the core-clock explanation is **killed**
   for that workload (for read, this is P5's kill test; it covers the ring only if the ring shares the
   core clock, which no inspected source states). e >= `BOUND_E` = 0.6: **core-clock bound**.
   Between: partial.
5. Throttle. Killed as an explanation if no Snap shows an active or changed power/thermal throttle and
   no cpufreq sample in a membw phase (first two of each phase skipped) is over 50 MHz below that
   phase's modal value; otherwise "seen" or "possible", and no GO.
6. GO for a recommended setting (B's mode): no unstable workload, no throttle, at least one of GEMV
   int8, GEMV fp32 or FMA at least `GO_GAIN` = 0.05 faster, and no workload more than
   `SLOWER_MAX` = 0.02 slower. If B is "Turbo disabled", a no-go means keep T0.

## Prediction

Model (E), memory fixed at 5.5 GT/s, ECC on. Upper bound for a wholly core-clock-bound term:
1.333/1.238 - 1 = **+7.67%**; the granted bin at 60 active cores may be lower (C5 p.58).

| Workload | Dominant term (moonshot note, S11-09) | Predicted e | Predicted B/A at df = +7.67% |
| --- | --- | ---: | ---: |
| FMA (C12) | issue, register resident | 1 by construction | +7.7% (2286 to about 2460 GFLOP/s) |
| Read 120 | occupancy x loaded latency, mostly not core-clocked | 0-0.3 | 0 to +2.3% |
| NGO write 60 | draining / controller | 0-0.3 | 0 to +2.3% |
| GEMV int8 240 | instruction issue (199 instructions / 256 weights) | 0.4-1.0 | +3 to +7.7% |
| GEMV fp32 120 | mixed memory/issue | 0.1-0.6 | +1 to +4.6% |

So P5 should give **0% toward the read bandwidth plateau** (the read verdict is expected to be
"killed") and at most a few percent on issue-heavy kernels, and only if Turbo is off now and the card
grants a bin under load. Power at B stays far below the 300 W TDP (C12 192 W), so no throttling is
expected. A "supported" read verdict would contradict the moonshot note's latency/occupancy model and
reorder P1-P4.

## Result (card window 2026-11-19 19:19-19:39 EST)

R, this ticket. The lead ran facts, A1, the change, B, the restore and A2; all four card jobs rc 0.
Outputs and receipts are in `.work/_shared/S15-33/out/`. `python tools/s15_33_clock.py decide` (no
`--throttle-seen`; every Snap showed both throttles inactive with zero events) returned **go = false**.

**Operating points.** T0 = Turbo disabled (host-pre). A1 and A2: 1,238,094 kHz in every card sample
(114 and 113 samples); B: Turbo enabled, 1,333,332 kHz in every sample (108). So the card granted
the top bin at 60 active cores for the whole block. df (FMA) = **+7.71%**, equal to the +7.67% clock
step. Memory rate fixed (single documented speed).

**Timing.** r = host/card elapsed: A1 142.3/138.4 = 1.028, B 136.2/133.5 = 1.020, A2 142.6/139.3 =
1.024. r(A2)/r(A1) = 0.996 and r(B)/r(A) = 0.994, both within 0.01: timing valid, no correction.
The TSC-clocksource risk did not show at the turbo point.

| Workload | A1 | B | A2 | B/A | A2/A1 | e | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Read 120 (GB/s) | 187.50 | 191.79 | 186.50 | +3.2% | -0.5% | 0.41 | partial |
| NGO write 60 (GB/s) | 170.05 | 175.85 | 171.97 | +3.4% | +1.1% | 0.45 | partial |
| GEMV int8 240 (GB/s) | 70.30 | 74.01 | 70.06 | +6.1% | -0.3% | 0.79 | core-clock bound |
| GEMV fp32 120 (GB/s) | 127.14 | 121.34 | 113.27 | (+1.5%) | **-10.9%** | - | unstable, no verdict |
| C12 stream 60x4 (GB/s) | 157.90 | 157.70 | 157.44 | +0.6% | -0.3% | 0.08 | killed |
| C12 FMA 60x4 (GFLOP/s) | 2289.72 | 2452.11 | 2290.36 | +7.7% | +0.0% | 1.00 | core-clock bound |

**What Turbo bought.** Issue-bound work scales with the clock: FMA +7.7% (e = 1.0), GEMV int8
+6.1% (e = 0.79, inside the predicted 0.4-1.0). **Bandwidth moved a little**: read +3.2% and NGO
write +3.4% (e about 0.4-0.45, above the predicted 0-0.3), while C12's stream phase did not move
(+0.6%, killed). So the read plateau is partly core/ring-clocked (or the ring shares the core
clock, which no inspected source states), but a +7.7% clock buys at most about +3% bandwidth; P5
does not lift the plateau. GEMV fp32 is no verdict: its A1 and A2 medians differ by 10.9% at the
same 1.238 GHz clock (A1 samples 119-128, A2 112-121, first sample fastest in each block), so that
case is unstable on its own, not a clock effect.

**Temperature and throttle.** Die maximum 76 C (A1), **82 C (B)**, 73 C (A2); card power maximum
217, 240, 215 W (micras samples), all below the 104 C throttle point and the 315 W low power limit.
Power and thermal throttle inactive, zero events, in every Snap (pre, A1, B, A2); no cpufreq sample
below its phase mode. Throttle explanation killed.

**Restore confirmed.** After B the owner ran `--turbo disable`; host-A2 shows "Turbo mode is
disabled", core frequency 1.24 GHz, throttles inactive with zero counts, as in host-pre. A2 ran at
1,238,094 kHz throughout with the same governor (`performance`) and frequency list as A1, and
reproduced A1 within 1.1% on every workload except GEMV fp32. The card ended at its recorded
configuration (Turbo disabled).

**Decision.** go = false. The only failing GO condition is rule 6 "no unstable workload" (GEMV fp32);
the others hold (no throttle; FMA +7.7% and GEMV int8 +6.1% clear the 5% gain; no workload slower).
No setting is recommended by the rule, and the card stays at T0. Per "Merge", items (2) and (3) of
the phase 2 text go ahead; item (1) is replaced by the factual note below. Whether to leave Turbo on
for the shared card is the owner's decision.

**Release-note sentence (draft).** On the Xeon Phi 7120P, enabling Turbo (`MicSmc.exe --turbo
enable mic0`, administrator, no restart) raised the loaded core clock from 1.238 to 1.333 GHz with
no throttling (die at most 82 C) and gave +7.7% on register-resident FMA, +6.1% on int8 GEMV and
about +3% on streaming read and write in one ABA run; the card is left at Turbo disabled unless the
owner decides otherwise, and other SKUs have no Turbo.

## Merge into the S15 release

No compiler change; x86 is unaffected. On **GO** (Turbo-enabled is B and wins), phase 2 ticket text:

> S15-33b. Record the measured Turbo result as a documented card setting and keep benchmarks
> comparable. (1) system-tuning-playbook step 7 and the release notes: on 7120-class cards Turbo
> (`MicSmc.exe --turbo enable mic0`, administrator, no restart) gave <measured %> on <workloads>,
> nothing on streaming read/write; other SKUs have no Turbo; whether the shared card keeps it is the
> owner's decision. (2) `card_run --benchmark` records the card's Turbo mode (host MicSmc status) and
> the cpufreq kHz it reads in the receipt, and comparisons across differing clock policy are flagged.
> (3) knc-machine.yaml gains the measured elasticities (evidence R). Tests: receipt field present;
> flag raised on a mismatched pair.

On **NO-GO** only items (2) and (3) go ahead (the receipt check stays useful whatever the outcome,
because the TSC clocksource makes cross-policy timings suspect), and P5 closes for the plateau.

## Sources

[PCP] Intel, Xeon Phi Coprocessor Platform Control Panel User Guide, rev. 1.6, 2015-08-18, installed
with MPSS 3.8.6 at `C:\Program Files\Intel\MPSS\docs\micmgmt\en_US\` (V). [LMM] libmicmgmt manual,
same folder, `libmicmgmt.html`, unpaginated (V). [C5] Intel datasheet 328209-004EN, April 2015,
`host-phi-refs/intel-knc-datasheet.pdf` (V; production family). [C2] MPSS User's Guide 3.8, April
2017, Appendix A.3.3 p.135, partial extract `host-phi-refs/mpss-transfer-power-web-extract.txt`.
R01 SSDG 328207-001EN (early guide), R12 specification update 328205-016 Table 2-1 p.9 (production
C0 7120P), R19 Colfax second edition: see knc-references.md. PCP, LMM, C5 and C2 are not yet in
knc-references.md (asked on the ticket).
