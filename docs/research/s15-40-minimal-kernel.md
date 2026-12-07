# S15-40: a minimal diagnostic kernel for the card (bandwidth proposal P12)

2026-11-19. A staged plan, and its stage 0 result (no-go, see "Stage 0 result and decision").
Only the read-only stage 0 has run on the card, by the lead; the engineer did not touch the
card, ssh, MPSS or any system setting. The lead and owner run every card step, in a window
agreed with knc-boinc and PhiWeather.

**Recommendation: do not build a new kernel in S15.** Most of what P12 wants from a minimal
kernel is probably already available on the stock MPSS 3.8.6 kernel, and a five-minute
read-only card job (stage 0) can show it. The plan is three stages, each stopping the next
if it fails its gate: stage 0 measures how much time the OS takes from a pinned worker and
whether stock Linux already gives physical page numbers and counters (no change, no boot);
stage 1 steers interrupts off the worker cores at run time (root, no boot); stage 2 boots the
stock kernel with one extra kernel parameter (`isolcpus`) and returns to stock. A kernel we
build ourselves (stage 3) is scoped here but needs downloads and a Linux build host, and is
only worth it if stage 0 to 2 show a gain that stock Linux cannot keep.

Labels as in the moonshot note: **V** read in the cited source for this ticket, **R**
reported by an earlier project note, **E** inference. Vendor facts are in my own words
(ADR-0013). R-numbers are from `docs/research/knc-references.md`; [C2] and [O2]/[O4] are the
playbook's sources (`docs/research/system-tuning-playbook.md`). "Installed" means files under
`C:\Program Files\Intel\MPSS` on the Z840, read without running any MPSS program.

## 1. What MPSS 3.8.6 on this Windows host allows

| Question | Answer | Source and status |
| --- | --- | --- |
| How does the card get its OS? | The card's two bootstrap stages live in ROM and flash. They initialize cores and memory, then wait for the host driver to download an OS image into card memory at every boot. Nothing about the OS is stored on the card. | V: R01 pp.40-41 (early guide, not stepping-qualified). |
| May the image be our own? | Yes. Only the vendor maintenance image is signed; every other image, the vendor's Linux included, is treated as an unsigned third-party OS and started through the Linux boot protocol's 32-bit entry, with a boot-parameter block and an MP or SFI table for the cores. | V: R01 pp.40-41. |
| Which files does the Windows host boot? | Kernel `filesystem\bzImage-knightscorner.bin`; root file system `filesystem\mic0.image`, generated from `filesystem\initramfs-knightscorner.cpio.gz` plus the lists `common.filelist` and `mic0.filelist` and the trees `filesystem\common`, `filesystem\mic0`; `filesystem\System.map` is used to find the kernel log buffer. The names are fixed in the tool's library; there is no option naming another kernel. | V: installed file listing; fixed names read from text in `bin\MpssLib.dll` 3.8.6.6348 (not documented behaviour: E for "these are the only names used"). |
| Which `micctrl` commands exist here? | `-s` status, `-r` reset, `-b` boot, `-w` wait until not resetting or booting, `-g` regenerate the card file system, `-l` print the card kernel log (card booting or online), `--start`, `--stop`, `--shutdown`, `--addssh`, `--addcifs`, `--removecifs`, `--resetdefaults` (returns the XML files and file lists to the installed state and destroys local changes), `--version`, `--help`. No `--osimage`, `--rootdev` or `--pm` as on Linux hosts. | V: usage text inside installed `bin\micctrl.exe` 3.8.6.6348; `-s -r -w -b --start` also in the Windows README 328510-001US, sections 2.2.3-2.2.4, pp.7-8 (`host-phi-refs/mpss-3.8-windows-readme.pdf`). |
| How is the kernel command line set? | From `<CommandLine>` in `global.xml`, with a per-card override in `mic0.xml`. The installed `global.xml` has `clocksource=tsc`, `highres=off`, `mce=on`, `quiet`, `cgroup_disable=memory`; power options go in `<PowerManagement>` and become one `micpm=` parameter. `mic0.xml` has no `<CommandLine>` today. | V: installed `global.xml` (its own header comment describes the per-card override) and `mic0.xml`. **Not known:** whether a child element the tool does not list (for example `isolcpus`) is passed through. Stage 0 compares `/proc/cmdline` with the XML; stage 2 is the test. |
| What does the Linux-host guide document instead? | `OSimage` (kernel and map file, `micctrl --osimage`), `ExtraCommandLine`, `RootDevice` with `Ramfs`/`StaticRamfs`/NFS, `Base`, overlays. | V: [C2] MPSS User's Guide 3.8, appendix A.2.1-A.3.1 and A.4, pp.134-136, partial extract `host-phi-refs/mpss-transfer-power-web-extract.txt`. Applies to Linux hosts; **not** available in the Windows tool. |
| How to return to stock? | Put the saved XML back and reset and boot again. The stock kernel and base file system are never modified in stages 0-2. After a host power cycle the card boots with the last configuration. | V: README section 2.2.4 p.8; E for the procedure, which is the restore block below. |
| What the installed kernel is | `2.6.38.8+mpss3.8.6`, SMP, built with GCC 5.1.1. An unstripped `vmlinux` of it is installed at `k1om-mpss-linux\boot\`. It contains the parameters `isolcpus`, `nohz`, `maxcpus`, `nr_cpus`, `memmap`, `mem`, `hugepages`, `hugepagesz`, `clocksource`, `highres`; the KNC core PMU driver (`knc_pmu_init`), `perf_event_open`, `/proc/<pid>/pagemap` (`pagemap_read`), `/dev/mem`, interrupt affinity files. No kernel configuration is embedded, and there are no kernel headers or sources on this host. | V: text and symbol names in the installed `vmlinux` (names only; no vendor code read). Presence of a symbol is not proof the interface works for our user: stage 0 checks each. |

Consequences for P12:

- A wrong OS image cannot damage the card: the image is in RAM and is replaced by the next
  reset and boot (E from R01 pp.40-41). Flash is touched only by `micflash`, which this plan
  never runs.
- On this host the only way to boot a different kernel is to replace the fixed-name file
  `bzImage-knightscorner.bin`. That is a file substitution the vendor does not document for
  Windows, so it does not meet the lead's "documented settings only" condition and is kept out
  of stages 0-2.
- A changed command line is the one documented lever, and only its listed keys are certain.

## 2. The smallest image that gives P3 and P13 what they need

| Need (P12 text) | Stock kernel, no change | Stock kernel, run-time root setting or one boot parameter | Needs a kernel we build |
| --- | --- | --- | --- |
| Deterministic physical allocation | E: allocate the boot-time 2 MiB pool (1024 pages, R: S15-11) with `MAP_HUGETLB`, read each page's frame number from `/proc/self/pagemap`, sort and choose by physical address. In upstream 2.6.38 that file needs no privilege (E: not read in a local source; stage 0 reads one entry). This already gives P3 its "physical page identities". | A larger or fixed pool: `hugepages=N` at boot; a fixed physical range kept out of Linux with `memmap=` and mapped through `/dev/mem` (4 KiB mappings only, so not comparable with 2 MiB runs). | Choosing every physical page, including those the kernel keeps for itself; 1 GiB or identity mappings. |
| Deterministic worker placement | V: `pthread_setaffinity_np`, already used by `membw.c:489` and `claude-pin`. | Keep other tasks off worker CPUs: `isolcpus=1-240` (cores 0-59; core 60 = CPUs 0 and 241-243 is the service core, R: CURRENT_STATE, [C2] tuning extract). | Nothing further. |
| Minimal interrupts | Device interrupts can be steered with `/proc/irq/*/smp_affinity` (V: files exist per the image; documented in [O4], which is Linux 3.10, not this kernel). | Stage 1 does exactly that. The periodic timer tick on a busy CPU stays: 2.6.38 has idle-only `nohz`; full tick removal arrived in 3.10 ([O2]). | Removing the tick on busy workers, kernel threads and RCU work: this is the only "noise" item that needs a different kernel. |
| Verified counters | Core PMU: two counters per thread (V: R10 pp.5-7); the kernel has the KNC driver, `sweep.sh probe` (S11-05) already prints whether `perf_event_open` works. | - | Memory-channel (GBOX) counters need the register document 330991-001, which we do not have (R: reference index, "missing"). No kernel, minimal or not, makes an undocumented register "verified". A kernel module or `/dev/mem` could read documented registers under stock Linux once the document exists. |

So the smallest useful "diagnostic image" is **the stock image with one more kernel
parameter**, not a new kernel. What a kernel of our own would add that Linux cannot: no timer
tick on busy workers, and control of every physical page. Whether either matters is exactly
what stage 0 measures.

### What stage 3 would take (not proposed for S15)

Two forms, both blocked on downloads the lead must decide (none was made):

1. **Rebuilt MPSS kernel or a kernel module** (lower tick rate, counters module). Have: donor
   cross GCC 5.1.1 and binutils 2.22 (`.work/_shared/toolchain/cross`, the compiler version
   named in the installed kernel's banner), the unstripped `vmlinux`, `System.map`, the stock
   `bzImage` and base `initramfs`. Need: **D1** the MPSS 3.8.6 source bundle (kernel
   2.6.38.8+mpss3.8.6 with its configuration; GPL). A Linux kernel tree does not build on
   Cygwin or a case-insensitive Windows folder, and our cross GCC is Windows-hosted, so this
   also needs a Linux build environment with a k1om GCC 5.1.1 (WSL is installed on the Z840;
   using it is an owner decision). GCC-KNC 16 is not expected to compile a 2.6.38 tree
   unmodified (E). Booting the result means replacing `bzImage-knightscorner.bin`, see
   section 1.
2. **A bare-metal diagnostic kernel** (no Linux): entered through the 32-bit Linux boot
   protocol (V: R01 p.41), it must parse the boot parameters, start 243 other hardware
   threads from the MP/SFI table, build page tables, handle machine checks, and report
   results. With no network or SCIF the only result channel I can see is the kernel log
   buffer that `micctrl -l` reads through `System.map` (E). The card would never report
   "online", health reporting to the host (the card-side agent, R01 pp.38, 45, 96) would be
   absent, and fan and thermal protection would rest on the SMC alone (E: R01's block diagram
   p.38 puts fan and temperature under the SMC; not verified as sufficient). Need: D1 as the
   reference for card bring-up, **D3** the register document 330991-001, and weeks of work.
   This is PhiNix-sized, and PhiNix's own triage says to keep the KNC Linux kernel until a
   measured limit demands otherwise (`docs/research/gpt-pro-2026-11-15-triage.md`, P1).

Other downloads that would turn inference into documentation: **D2** the MPSS 3.8 User's
Guide for Windows hosts and the complete Linux-host guide (ours is a partial extract; the
full mirror returned 403 for S12-16).

## 3. Model before the card

Region: `membw` read at 120 threads, fixed work `W = 2^31 * 32` bytes per sample, and NGO
write at 60 threads (the moonshot note's references: 185.1 and 171.0 GB/s, R). Whole-program
share is not claimed.

| Term | Formula | Value |
| --- | --- | --- |
| Observed read time | `W / 185e9` | 0.371 s (R, moonshot note) |
| OS CPU time on a worker | `f = ticks_per_s * cost_per_tick + other interruptions` | **unknown**; stage 0 measures it as `lost_pct` and `gaps_per_s`. E prior: 100-1000 ticks/s at 5-50 us gives 0.05-5%. |
| Gain from removing it | at most `f / (1 - f)` for a stream that is short of CPU; less when the memory path is the limit, because other threads fill the gap | E upper bound |
| P12's prediction | OS removal alone | 0-10%, low confidence (moonshot note) |
| What would explain 185 to 264 | `f >= 29.9%` | falsified if the mean `lost_pct` is below 29.9%, which any tick rate above implies |
| Second-order effect | cache and TLB lines displaced by the tick and by other tasks | not modelled; stages 1 and 2 measure it as bandwidth |

The noise probe measures lost CPU time only. It cannot see cache damage, and a probe that
never touches memory may be interrupted differently from a streaming worker; that is why the
bandwidth cases run beside it with interrupt counts before and after. No knc-twin run: the
twin models one core's loop, not OS interference (its skill says so), so its status is N/A.

## 4. Boot plan

Staged in `.work/_shared/S15-40/`: `s15-40-noise.mic` (built with the donor GCC 5.1.1, lint
clean, host smoke run passed; source `tests/bench/s15-40/noise.c`), `s15-40-card.sh`
(`tests/bench/s15-40/card.sh`) and a copy of this note. `membw.mic` is the existing S11-05
binary. All card commands are for the lead, from a worktree under `.work`.

### Stage 0: read-only checks (no approval needed beyond a card turn)

```powershell
# S15-40 readonly-host
# Any PowerShell on the Z840. Shows the configuration that the switch would change.
$mpss = 'C:\Program Files\Intel\MPSS'
micctrl -s
Get-Content "$mpss\mic0.xml"
Get-Content "$mpss\global.xml"
Get-ChildItem "$mpss\filesystem" | Select-Object Name, Length, LastWriteTime
```

```powershell
# S15-40 readonly-card
# Card turn, about 5 minutes. The first two jobs can share the card; the third is exclusive.
python tools/card_run --threads 1 --timeout 120 ../_shared/claude-hello.mic
python tools/card_run --threads 1 --timeout 120 ../_shared/S15-40/s15-40-card.sh facts
python tools/card_run --benchmark --threads 240 --timeout 600 --file ../_shared/S11-05/membw.mic --file ../_shared/S15-40/s15-40-noise.mic ../_shared/S15-40/s15-40-card.sh measure
```

What to read in the output:

| Output | Answers |
| --- | --- |
| `FILE /proc/cmdline` | How each `<CommandLine>` child of `global.xml` is rendered, and where `huge_page=1` comes from. If the children appear as `name=value` in file order, the stage 2 edit follows the same pattern. |
| `PAGEMAP_BYTES 8` | An ordinary process can read page frame numbers: P3 can start on stock Linux. Anything else: P3 needs root or another route. |
| `/sys/bus/event_source/devices`, `perf_event_paranoid`, and `sweep.sh probe` from S11-05 | Whether core counters are usable. |
| `IRQ_MASKS`, `/proc/interrupts` in `COUNTS` | Which interrupts land on worker CPUs during a run, and the tick rate (the `LOC` row). |
| `SUMMARY ... mean_lost_pct ... worst_lost_pct ... gaps_per_cpu_s` | The OS's share of a pinned worker's time on all 240 worker CPUs for 20 s. |
| `CASE read120`, `CASE write60` | The stock reference for stages 1 and 2 (five samples each). |

### Stage 1: steer interrupts at run time (root on the card, no boot)

A card system setting, so it is covered by the owner's approval of 2026-11-19 and the lead's
conditions: the files are standard Linux, the old masks are saved first, and `quiet-off` or
any reboot restores them. Order stock, quiet, stock; about 12 minutes, exclusive.

```powershell
# S15-40 stage 1 (not a boot)
$m = '--benchmark','--threads','240','--timeout','600','--file','../_shared/S11-05/membw.mic','--file','../_shared/S15-40/s15-40-noise.mic','../_shared/S15-40/s15-40-card.sh','measure'
python tools/card_run @m
python tools/card_run --threads 1 --timeout 60 ../_shared/S15-40/s15-40-card.sh quiet-on
python tools/card_run @m
python tools/card_run --threads 1 --timeout 60 ../_shared/S15-40/s15-40-card.sh quiet-off
python tools/card_run @m
```

`quiet-on` prints `NOT_STEERABLE n` for interrupts the kernel will not move (per-CPU timers);
that is expected. If ssh stops answering after `quiet-on`, run the restore block below
without its `Copy-Item` line: a reboot clears the masks.

### Stage 2: stock kernel with `isolcpus`, then back to stock

Only if stage 0's command line shows the `name=value` pattern and the lead, owner and both
other projects have agreed the window. Preconditions: empty card ledger, no SCIF or DMA
transfer and no `MicSmc`/control-panel session running on the host (R: PhiWeather's host
crash during a DMA teardown, `docs/research/host-card-transfer.md`), nothing the other
projects need in the card's RAM file system.

```powershell
# S15-40 switch
# Administrator PowerShell on the Z840, current directory a worktree under .work.
$mpss = 'C:\Program Files\Intel\MPSS'
$save = 'C:\Users\user\Documents\gcc_knc\.work\_state\s15-40-save'
if (Test-Path "$save\mic0.xml") { throw 'a saved configuration exists: run the restore block first' }
New-Item -ItemType Directory -Force $save | Out-Null
Copy-Item "$mpss\mic0.xml" "$save\mic0.xml"
Copy-Item "$mpss\global.xml" "$save\global.xml"
python tools/card_run --threads 1 --timeout 120 ../_shared/S15-40/s15-40-card.sh identity | Select-String '^ID ' | ForEach-Object Line | Set-Content "$save\identity-before.txt"
if (-not (Get-Content "$save\identity-before.txt")) { throw 'no identity lines saved: do not continue' }
# Add <CommandLine><isolcpus>1-240</isolcpus></CommandLine> to this card's file only.
$x = New-Object System.Xml.XmlDocument
$x.PreserveWhitespace = $true
$x.Load("$mpss\mic0.xml")
$c = $x.CreateElement('CommandLine')
$i = $x.CreateElement('isolcpus')
$i.InnerText = '1-240'
$c.AppendChild($i) | Out-Null
$x.DocumentElement.AppendChild($c) | Out-Null
$x.Save("$mpss\mic0.xml")
micctrl -r
micctrl -w
micctrl -b
micctrl -w
micctrl -s
# The card's ssh host key changes at every boot: verify the new fingerprint with the owner and
# rewrite .work/_state/card/known_hosts (CURRENT_STATE procedure) before the next card_run.
python tools/card_run --threads 1 --timeout 120 ../_shared/S15-40/s15-40-card.sh identity
```

Go on only if `micctrl -s` says online and the `ID cmdline` line now contains
`isolcpus=1-240`. If the card does not boot, or the parameter is absent, go straight to the
restore block: the Windows tool does not pass unknown parameters and stage 2 is closed
(recorded as "not available through documented configuration"). If it is present, run the
same `measure` job as stage 0 twice (about 6 minutes), then restore.

```powershell
# S15-40 restore
# Administrator PowerShell on the Z840. Puts the saved file back, then reset, wait, boot, wait.
$mpss = 'C:\Program Files\Intel\MPSS'
$save = 'C:\Users\user\Documents\gcc_knc\.work\_state\s15-40-save'
Copy-Item "$save\mic0.xml" "$mpss\mic0.xml"
micctrl -r
micctrl -w
micctrl -b
micctrl -w
micctrl -s
# Verify the new ssh host key with the owner and rewrite known_hosts, then run the restore check.
```

```powershell
# S15-40 restore-check
# The card is back when: micctrl reports online, the XML equals the saved copy, and the kernel
# release (uname -r), /proc/cmdline, huge-page pool and default interrupt mask equal the lines
# saved before the switch. Both Compare-Object calls must print nothing.
$mpss = 'C:\Program Files\Intel\MPSS'
$save = 'C:\Users\user\Documents\gcc_knc\.work\_state\s15-40-save'
micctrl -s
Compare-Object (Get-Content "$save\mic0.xml") (Get-Content "$mpss\mic0.xml")
$after = python tools/card_run --threads 1 --timeout 120 ../_shared/S15-40/s15-40-card.sh identity | Select-String '^ID ' | ForEach-Object Line
Compare-Object (Get-Content "$save\identity-before.txt") $after
python tools/card_run --threads 1 --timeout 120 ../_shared/claude-hello.mic
```

After the check passes: run `measure` once more (the closing stock reference), delete the
folder `.work\_state\s15-40-save`, and tell knc-boinc and PhiWeather the new host key
fingerprint and that the card is back on the stock configuration.

If the restore boot fails, in this order: repeat `micctrl -r`, `-w`, `-b`, `-w`; then
`micctrl --stop` and `micctrl --start`; then `micctrl -l mic0` for the card's boot log while
it is booting; then a host reboot (the card boots with the last configuration, README
p.8); then the owner's MPSS 3.8.6 reinstall, which is how the card was imaged on 2026-11-18.
`micctrl --resetdefaults` is an owner-only last resort before a reinstall: it also removes
the project's root ssh key entry, which would then need `--addssh` again.

### Risk

| Risk | To whom | Size and handling |
| --- | --- | --- |
| Card does not boot with the extra parameter | all three projects | Low: the kernel, file system and flash are untouched; one XML file is restored and the card rebooted. Budgeted in the 30-minute boot allowance. |
| A reboot (two in stage 2) | knc-boinc, PhiWeather | Certain: every card process dies, the RAM file system (`/tmp`, staged binaries, helper state) is emptied, the boot ID and the ssh host key change, SCIF endpoints drop. Each project must re-verify the host key before its next job. Needs their agreement to the window; none during their runs. |
| `isolcpus` left in place | knc-boinc, PhiWeather | High if forgotten: a program that does not pin every thread itself would have all its threads placed on the service core. The restore block is mandatory in the same window; never hand the card back in the stage 2 state. Our `membw` and the noise probe pin every thread. |
| Interrupts steered to the service core (stage 1) | card services | Low: ssh, the virtual network and SCIF interrupts share one core for about 5 minutes; undone by `quiet-off` or a reboot. |
| Host instability from a reset while the driver is busy | host, all projects | Unknown, low: PhiWeather saw a host crash around a DMA teardown and a wedged `MicSmc` query on 2026-11-09 (R). Hence the "no transfer, no control panel" precondition. |
| Thermal or memory | card | None added: clock, ECC, fan and power settings are not touched, and the workloads are the existing bandwidth cases. |
| Unknown XML child corrupts the configuration | host MPSS | Low: the file is restored byte for byte from the saved copy. |

### Card time

| Stage | Exclusive card time | Boots |
| --- | --- | --- |
| 0 read-only | 5 min (hello and `facts` can share; `measure` about 3 min exclusive) | 0 |
| 1 run-time steering | 12 min | 0 |
| 2 `isolcpus` | 30 min measurement and checks, plus 30 min reserved for two boots, host-key checks and recovery (P12's caps) | 2 |

## Decision rule

Compare medians of the five samples per case; a stage's stock references before and after
must agree within 3%, otherwise the stage is void and is not rerun in the same window.

1. **After stage 0.** If the mean `lost_pct` is below 1% and the worst CPU is below 5%, the
   OS cannot be taking 5% of worker time: P12 as a *bandwidth* project is a **no-go** unless
   stage 1 contradicts it, and stage 2 is skipped (no boot). If `PAGEMAP_BYTES` is 8 and
   core counters open, the observability P3 needs exists on stock Linux, so P12 is not
   needed for that either; P3 proceeds on stock. If `lost_pct` is 5% or more on the mean,
   run stages 1 and 2.
   If the mean is between 1% and 5%, or the mean is below 1% but the worst CPU is at 5% or
   more (lead, 2026-11-19): stage 1 runs, stage 2 does not. Stage 1 then decides: a matched
   read and write gain of 5% or more is a go for the run-time recipe, under 5% is a no-go
   for P12 as a bandwidth project. Stage 2 is opened from this band only if stage 1 gains 5%
   or more and the probe under `quiet-on` still shows 1% or more lost time, because the
   loss that remains is then not device interrupts. When only a few CPUs are at 5% or more,
   the report names them and their interrupt rows: that is a placement matter (avoid those
   CPUs), not a reason to boot.
2. **After stage 1.** A read and write gain of 5% or more over both stock references is a
   **go** for a run-time "quiet" recipe (phase 2 below). Under 5%: no-go for interrupt
   steering.
3. **After stage 2.** A matched read and write gain of 5% or more with `isolcpus` over both
   stock references is a **go** for an owner-selected boot profile. Under 5%, or the parameter
   could not be set: **no-go**, as P12 states ("kill a minimal-OS bandwidth project if matched
   read/write gains stay below 5% and no needed observability is unlocked").
4. **Stage 3 (our own kernel)** is opened only if stage 2 gains 5% or more *and* the probe
   still shows the remaining loss is the timer tick, or if P3/P13 name an observation that
   stage 0 proved stock Linux cannot give and a documented register exists for it. Otherwise
   it stays with PhiNix.

## Stage 0 result and decision (card, lead, 2026-11-19 14:06 EST)

The lead ran `hello`, `facts` and `measure`; all exit 0, boot ID unchanged, no foreign
process. Outputs: `.work/_state/s15-40-card/{hello,facts,measure}.out`. One launch each.

| Measured | Value | Reading |
| --- | --- | --- |
| Time the OS takes from a pinned worker, 240 CPUs, 20 s | mean **0.263%**, median 0.231%, worst CPU **0.917%** | Both under the 1% and 5% limits of rule 1. Removing the OS entirely could add at most `f/(1-f)` = 0.26% (0.93% on the worst CPU) of CPU time. P12 asked for 29.9% to explain 185 to 264 GB/s; the prior was 0.05-5%. |
| Interruptions | 100.3 per CPU per second; 98% of them last 13-53 us | A 100 Hz timer tick costing roughly 13-26 us each. 4,248 gaps of 0.2-0.4 ms and 67 longer ones (longest about 14-27 ms, twice in 4,800 CPU-seconds) add little. |
| Stock read, 120 threads | median 191.2 GB/s (188.8-193.8) | Reference under MPSS 3.8.6; the moonshot note's 185.1 was under 3.7.1. |
| Stock NGO write, 60 threads | median 168.8 GB/s (168.5-169.2) | 171.0 in the moonshot note. |
| Page frame numbers | `PAGEMAP_BYTES 8`; the file is mode 0400, owned by the process's user | Readable by the process that owns the pages (the job ran as root; an unprivileged run is not shown, E that it behaves the same). P3 can start on stock Linux. |
| Core counters | event source `cpu` is registered, `perf_event_paranoid` is 1 | The KNC PMU driver is loaded; S11-05's `sweep.sh probe` gives the exact open result. |
| Command line | `... root=initramfs clocksource=tsc highres=off mce=on quiet cgroup_disable=memory micpm=...`, preceded by driver parameters (`mem=16384M`, `huge_page=1`, SCIF addresses) | The `<CommandLine>` children are rendered as `name=value` in file order. `huge_page=1` comes from the host driver, not from the XML. Pass-through of an unlisted child stays untested. |
| Interrupt masks | default mask is all CPUs; service-core mask `000e0000,...,00000001` | As assumed by `quiet-on`; not used. |

**Decision by rule 1: no-go for P12 as a bandwidth project.** Mean lost time is below 1% and
the worst CPU below 5%, so stage 2 is skipped and the card is not rebooted. Stage 1 is not
run either: its best case is bounded by the same 0.26% of CPU time, and the cache damage of a
13-26 us tick 100 times a second cannot plausibly reach 5% (E; the band rule above would
have sent a 1-5% result to stage 1). Nothing on the card or the host was changed, so there is
nothing to restore. No phase 2 ticket: there is no method to merge.

What P12 leaves for the other tickets: P3 (S15-31) can read physical page numbers on the
stock kernel through `/proc/self/pagemap` with the 2 MiB pool; P1 (S15-29) has core counters
to try; P13 (S15-41) still needs register document 330991-001 for any memory-controller
counter; and "remove Linux" is retired as an explanation of the bandwidth plateau.
`s15-40-noise.mic` stays staged as a 20-second OS-noise check for any later image.

## 5. What a win would mean for the S15 release

- Nothing changes in the compiler, so x86 output is unchanged and there is no code-generation
  gate to pass. Held-out programs are not involved.
- A stage 1 go becomes a phase 2 ticket: ship `card.sh`'s `quiet-on`/`quiet-off` as an opt-in
  platform recipe in `docs/research/system-tuning-playbook.md` and the release notes, with the
  measured gain and the rule that it is a root, per-boot, owner-chosen setting. It is opt-in
  by nature: it needs root and changes the card for every user.
- A stage 2 go becomes an owner decision, not a default: an `isolcpus` boot profile makes every
  program that does not pin its threads slower, so it could ship only as a documented
  optional card profile, together with a check that libgomp pins each thread under it (a
  separate ticket; the default image must stay stock for the other projects).
- A no-go still pays: stage 0's facts tell P3 (S15-31) whether it can read physical
  page numbers today, tell P1/P13 which counters exist, and retire "remove Linux" as an
  explanation of the 185 to 264 GB/s gap with a measured number instead of a prior.
- In no case does S15 ship a kernel. A kernel image is not a GCC-KNC deliverable.

## Not known, in one place

1. Whether the Windows tool passes an unlisted `<CommandLine>` child to the kernel (stage 0
   narrows it, stage 2 decides it).
2. Whether `/proc/self/pagemap` and `perf_event_open` work for our user on this image (stage 0).
3. The card kernel's tick rate and what one tick costs a streaming worker (stage 0).
4. Whether any documented, readable memory-controller counter exists (needs D3; not solved by
   any kernel).
5. Whether the SMC alone protects the card when no card OS agent runs (matters only for a
   bare-metal kernel; not needed for stages 0-2).
