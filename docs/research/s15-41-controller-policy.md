# S15-41: is there a documented memory-controller policy knob? (P13 source review)

2026-11-19. Source review only. Nothing was run on the card, no MMIO or register was read or
written, nothing was downloaded, and no MPSS tool was executed. Labels follow
[the bandwidth note](knc-bandwidth-moonshot.md): **V** read in the cited original here, **R**
reported second-hand, **E** inference. Vendor facts are paraphrased with page references only
(ADR-0013); no register table or field layout is copied.

**Verdict: no documented, writable controller-policy knob exists in any source on this host.**
The local sources describe the controller's duties (scheduling, refresh, address hashing) as
fixed hardware or firmware behaviour, and the installed MPSS 3.8.6 management interface exposes
only ECC (P6), Turbo and power limit (P5) as memory-adjacent settings. Two sources that could
change this answer are missing: the x100 register manual 330991-001 and the MPSS 3.8.6 card-side
source package. No plan is staged; nothing in `.work/_shared/S15-41/`.

## Knobs P13 names

| Knob | Verdict | Evidence |
| --- | --- | --- |
| Row scheduling | not documented | V: R01 §2.1.8.2 p.27 says the MBOX request scheduler orders ring requests by GDDR timing and organisation to maximise bandwidth, and guarantees bounded latency and 2 GB/s to the SBOX; it describes no software control. R01 p.16 splits the controller into FBOX, MBOX (two independent CMCs) and PBOX. |
| Channel interleaving | not documented | V: datasheet 328209-004EN p.12 says physical addresses are hashed across the memory controllers; R01 p.16 says each tag directory owns an equal share of the address space. Neither names a selectable map. V: R01 p.40, GDDR training and uncore initialisation are done by flash firmware (fboot1) before the OS. |
| Prefetch trigger | source missing | R only: knc-microarch.md cites `TUNE_PREFQ` (MSR 0x337, 330991 pp.17-18) as the core L2 hardware-prefetcher enable/trigger control. That is a core MSR, not a controller policy, and its source is absent. V: R01 and R10 (searched for prefetch control MSRs) document only software prefetch hints (R01 pp.164-165), no hardware-prefetcher control. |
| Refresh | not documented | V: R01 p.27 says the MBOX issues all GDDR refresh commands; no rate or mode control is described. R01 p.35 lists GDDR self-refresh (M2) only as an idle memory power state. P13 forbids disabling refresh in any case. |

Other controller-side interfaces that are documented, and why none is a P13 knob:

- V: R01 Tables 3-15 to 3-17, pp.106-108: GBOX machine-check and error-logging registers (CRC
  retry, training failure, ECC). Health protection; must not be changed.
- V: R01 p.182 (SBOX register list): memory-frequency, memory-voltage and GBOX power-management
  control registers, with memory overclocking protected by a fuse. R01 p.17: GDDR rate from
  2.8 GT/s to the part maximum in 50 MT/s steps, changeable without reset. These are clock
  settings, which belong to P5 (S15-33), not controller policy.
- V: R01 p.40: a non-maintenance (third-party, i.e. our Linux uOS) boot locks out sensitive
  registers. E: even a documented controller register might not be writable from the stock uOS.
- V: R12 CD37 p.27: GBOX MMIO writes can fail under heavy memory write traffic; the workaround is
  write, read back, retry. Any future GBOX write plan must verify by readback.
- V: installed `libmicmgmt.html` (MPSS 3.8.6): the only setters are maintenance mode, ECC mode,
  power limit, Turbo mode, LED alert and SMC persistence; memory calls (vendor, revision,
  density, size, speed, frequency, type, voltage, ECC mode) are getters.
- V: R01 p.51 lists card sysfs nodes `gddr`, `gfreq`, `gvolt` as device information (read-only
  description).
- E: the installed card kernel symbol table has `__mic_setup_gboxes` among the package-C-state
  idle functions, so the uOS touches GBOX registers on the idle path. Its behaviour is
  undocumented without the card source; idle states do not engage during a streaming run.

## Source inventory

| Source | Status | Locator and what it settles | Where from |
| --- | --- | --- | --- |
| R01, SSDG 328207-001EN, Nov 2012 | read | pp.16-17, 27, 35, 40, 51, 106-108, 182 as above | local `.work/_shared/knc-refs/ssdg-2012.pdf` |
| Datasheet 328209-004EN, Apr 2015 (H4/C5) | read | p.12 address hashing; no controller setting | local `.work/_shared/host-phi-refs/intel-knc-datasheet.pdf` |
| R12, specification update 328205-016 | read | CD37 p.27 GBOX write erratum | local `.work/_shared/knc-refs/errata-328205.pdf` |
| R10, PMU 327357-001 | read | no prefetcher or controller control; GBOX events out of scope | local `.work/_shared/knc-refs/pmu-327357-001.pdf` |
| Intel 330991-001, x100 Registers, Dec 2014 | missing | would settle `TUNE_PREFQ` (reported pp.17-18), GBOX p.39, and whether any MBOX scheduling/refresh field is documented and writable | Intel document library; S12-10 found no recoverable URL. knc-microarch.md says the owner's 2026-11-05 link resolved to it, so the owner may hold a copy |
| MPSS 3.8.6 installed, `libmicmgmt.html` | read | management setters listed above | local `C:\Program Files\Intel\MPSS\docs\micmgmt\` |
| MPSS 3.8.6 `MPSS_Users_Guide-windows.pdf` (61 PDF pages) and `readme-windows.pdf` | read | micctrl pp.18-20, micsmc and miccheck p.26; no memory-controller setting | local owner download `%USERPROFILE%\Downloads\mpss-3.8.6-windows\` |
| MPSS 3.8.6 card kernel `System.map` | partial | symbol names only (`__mic_setup_gboxes`, `gboxBaseAddress`) | local `C:\Program Files\Intel\MPSS\filesystem\` |
| mpss-src-3.8.6 (card kernel patches, card PM and RAS sources) | missing | would show what the uOS writes to GBOX at boot and idle, and whether any policy write exists | Intel MPSS 3.8.6 Linux release (`mpss-src-3.8.6.tar`, Intel site retired); the community mirror in `host-phi-refs/mpss-centos8.txt` carries only the host `mpss-modules` src.rpm, not card sources |
| MPSS 3.8 Linux guide (M1) and Performance Guide 3.1 (C1) | partial | web extracts only; no controller setting | local `host-phi-refs/mpss-3.8-linux-guide-extract.txt`, `mpss-tuning-web-extract.txt` |
| Datasheet 488073 (cited by R01 p.35 for power states) | missing | memory power-state detail only; not needed for P13 | Intel document library |

## Plan

None. No knob has the verdict "documented", so there is no check/change/restore sequence and no
card job. P13's own stop rule applies ("stop this branch if no such supported interface
exists"). P13 was also conditional on P1 showing idle service capacity, which this ticket did
not test.

Closed as research under that stop rule (lead, 2026-11-19). The owner may reopen it if a copy of
330991-001 turns up.
