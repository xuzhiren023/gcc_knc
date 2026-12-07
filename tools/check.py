#!/usr/bin/env python3
"""Run t0 (regressions), t1 (code generation), t2 (link ABI).

Usage: python tools/check t0 t1 t2 --compiler donor
Use --record tests/baseline/donor-gcc5.txt to record a measured baseline.
gcc16 uses the build tree's xgcc driver. Native IMCI T2 uses tools/card_run.
"""
import argparse
import importlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import time

import storage

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
FUNCTIONS = ('affine_f32', 'affine_f64', 'recurrence_f32')
PACKED = re.compile(r'\bv(?:addn?|subr?|mul|div|max|min|sqrt|rcp(?:23)?|rsqrt(?:23)?|fmadd\w*|fmsub\w*|fnmadd\w*|fnmsub\w*)(?:ps|pd)\b.*%zmm\d+\b')

# Each entry supplies its CLI help and handlers for the tiers it selects.
# Imports stay lazy so T0 and source-only selections need no probe modules.
SELECTIONS = {
    'imci_intrinsics': ('IMCI header, instruction and native checks; --stage-to exports binaries', {
        't1': lambda runner: runner.t1_imci_intrinsics(),
        't2': lambda runner: runner.t2_imci_intrinsics()}),
    'option_compat': ('S16-81 ADR-0023 GCC option compatibility matrix', {
        't1': lambda runner: importlib.import_module('option_compat').t1(runner)}),
    'mask_branch': ('S16-78 K1OM assembler scatter retry displacement', {
        't1': lambda runner: runner.t1_mask_branch()}),
    'indirect_lookahead': ('S16-49 bounded prefetch through an index or a hash of it', {
        't1': lambda runner: importlib.import_module('s16_49_indirect').t1(runner),
        't2': lambda runner: importlib.import_module('s16_49_indirect').t2(runner)}),
    'colwalk': ('S15-117 column-walk nests tiled or interchanged behind a range check, 80-bit strip', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-colwalk.c'])}),
    'range_version': ('S16-289 range-proved exit versioning and alias-point split in C, C++ and Fortran', {
        't1': lambda runner: (runner.t1_sources([runner.source_dir / 'knc-range-version.c']),
                              runner.t1_range_version())}),
    'parloops_alias': ('S15-93 parloops parallelizes behind a run-time overlap check, serial loop kept', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-parloops-alias-guard.c'])}),
    'parloops_reads': ('S15-96 row loops whose unanalyzable accesses are only reads are parallelized; indexed writes, unproven outputs and carried x87 values stay serial', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-parloops-*.c'))}),
    'autopar_nesting': ('S16-12 autopar takes the serial loop inside an active team', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-autopar-nesting.c'])}),
    'autopar_work': ('S16-68 serial fallback and profitable fork by estimated work', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-autopar-work-guard.c'])}),
    'autopar_runtime': ('S16-143 adaptive dispatch and lazy runtime linkage', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / ('knc-autopar-' + name + '.c')
                                               for name in ('runtime', 'workers', 'cost-serial', 'work-guard', 'work-estimates', 'admission')]),
        't2': lambda runner: runner.t2_autopar_runtime()}),
    'autopar_first_fork': ('S16-226 measured serial work and bounded first-visit sampling', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-autopar-first-fork.c']),
        't2': lambda runner: runner.t2_autopar_first_fork()}),
    'autopar_decline': ('S16-239 throughput and chooser calls on serial visits', {
        't2': lambda runner: runner.t2_autopar_decline()}),
    'autopar_clipped': ('S16-247 object code for a clipped, below-floor loop', {
        't1': lambda runner: runner.t1_autopar_clipped()}),
    'autopar_periodic': ('S16-235 known-work sampling with periodic inputs', {
        't2': lambda runner: runner.t2_autopar_periodic()}),
    'bitcount': ('S15-06 scalar popcnt, lzcnt and tzcnt for -march=knc', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-bitcount.c'])}),
    'x86_intrin_helpers': ('S16-120 x86 headers and scalar helpers on KNC', {
        't1': lambda runner: runner.t1_x86_intrin_helpers()}),
    'x64_build_line': ('S16-119 x64 flags and CPU dispatch fall back to KNC', {
        't1': lambda runner: runner.t1_x64_build_line()}),
    'graphite': ('S15-15 graphite: -floop-nest-optimize compiles a dense nest (needs the isl slot)', {
        't1': lambda runner: runner.t1_graphite()}),
    'sparse_indirect': ('S12-30 strict sparse reductions and bounds-safe indirect prefetch', {
        't1': lambda runner: importlib.import_module('s12_30_precision').t1(runner)}),
    'declare_simd': ('S15-05 OpenMP declare simd: KNC clone family in C and Fortran, cross-file link', {
        't1': lambda runner: importlib.import_module('s15_05_checks').t1(runner),
        't2': lambda runner: importlib.import_module('s15_05_checks').t2(runner)}),
    'copy_expand': ('S17C-05 library, front-end and memcpy array copies take the vector loop on KNC', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-copy-expand.cc',
                                               runner.source_dir / 'knc-copy-expand.f90',
                                               runner.source_dir / 'knc-ldist-copy-loop.c'])}),
    'ldist_copy': ('S15-66 copy loops stay vector loops instead of memcpy calls on KNC', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-ldist-copy-loop.c'])}),
    'masked_tail': ('S15-72 leftover iterations below the threshold run the scalar loop, the rest the masked epilogue', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-masked-tail-threshold.c'])}),
    'ldist_move': ('S15-69 tiny copy and rotate loops stay loops instead of memcpy/memmove calls on KNC', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-ldist-move-loop.c'])}),
    'lto_fp_contract': ('S15-16 LTO inlining keeps -ffp-contract=off code uncontracted', {
        't1': lambda runner: runner.t1_lto_fp_contract()}),
    'vec16_32': ('S14-01 16- and 32-byte generic vectors: zmm kernels and by-value ABI', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-vec16-32-*.c'))}),
    'scalar_mask_cost': ('S14-16 scalar byte values stay out of mask registers', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-scalar-mask-cost.c'])}),
    'slp_pr123221': ('S12-38 SLP reduction compile regression', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-slp-pr123221.c'])}),
    'neg_induction': ('S12-24 sign-alternating induction with a vector epilogue', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-vec-neg-induction.c'])}),
    'imul_cost': ('S12-21 scalar constant multiply strength reduction', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-imul-cost.c'])}),
    'complex_broadcast_align': ('S12-29 complex-float broadcast memory alignment', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-complex-broadcast-align.c'])}),
    'stencil_reload': ('S11-27 Fortran stencil reload scratch bounds', {
        't1': lambda runner: importlib.import_module('s11_27_reduce').t1(runner)}),
    'rrtm_constants': ('S11-23 immediate floating constant stores', {
        't1': lambda runner: importlib.import_module('s11_23_checks').t1_constants(runner)}),
    'rrtm': ('S11-23 Fortran reload regression and scalar SLP fallback', {
        't1': lambda runner: importlib.import_module('s11_23_checks').t1(runner)}),
    'cbrtl': ('S10-13 safe scalar cbrtl calls and KNC diagnostics', {
        't1': lambda runner: importlib.import_module('s10_13_checks').t1(runner)}),
    'divsqrt_f64': ('S10-09 correctly rounded FP64 division and square root', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-divsqrt-f64.c',
                                                runner.source_dir / 'knc-sqrt-f64-errno.c'])}),
    'vmath': ('S10-03 loops call libknc_vmath (-mveclibabi=knc) and link it with no flag (ADR-0014)', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-vmath-*.c')),
        't2': lambda runner: importlib.import_module('knc_vmath').t2(runner)}),
    'vector_abi': ('S10-01 64-byte vector arguments and results in zmm (ADR-0014)', {
        't1': lambda runner: (runner.t1_sources([runner.source_dir / 'knc-vecarg.c']),
                              importlib.import_module('scalar_abi').t1_vector_diagnostics(runner)),
        't2': lambda runner: importlib.import_module('scalar_abi').t2_vector(runner)}),
    'knc_card': ('S9-13 -mknc-card=MODEL values and -mknc-card=native detection', {
        't1': lambda runner: importlib.import_module('knc_card').t1(runner)}),
    'phinix': ('S8-16 -mphinix expansion, banner and progress bar', {
        't1': lambda runner: importlib.import_module('phinix').t1(runner)}),
    'phinix_nest': ('S8-22 -mphinix keeps the -O2 vector forms of a short loop nest and a short call', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-phinix-nest.c'])}),
    'o2_vect': ('S8-09 -march=knc -O2 vectorizer cost model and stride versioning', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-o2-vect*.c'))}),
    'tune_align': ('S8-08 -mtune=knc aligns functions to 64 bytes', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-tune-align*.c'))}),
    'vec_shift_logic': ('S15-118 IMCI vector shifts, NOT and AND-NOT, and loops using them', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-vec-shift-logic.c'])}),
    'tune_prefix': ('S8-08 -mtune=knc avoids 0x66-prefixed forms', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-tune-prefix.c'])}),
    'tune_tight_loops': ('S8-19 -mtune=knc drops the unbounded tight-loop alignment', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-tune-tight-loops*.c'))}),
    'prefetch': ('S8-03/S8-21 -O2 -march=knc loop prefetching, including masked rows', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-prefetch-*.c'))}),
    'unroll_small': ('S8-15/S8-20 -O2 -march=knc unrolls small vector loops by thread density', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-unroll-small.c',
                                                runner.source_dir / 'knc-unroll-density1.c'])}),
    'storent': ('S8-13 no-read streaming stores for write-only loops beyond L2', {
        't1': lambda runner: importlib.import_module('storent').t1(runner),
        't2': lambda runner: importlib.import_module('storent').t2(runner)}),
    'align_data': ('S8-14 64-byte data alignment and KNC cache parameters', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-align-*.c'))}),
    'line_pad': ('S8-10 64-byte lines for OpenMP shared blocks and per-thread arrays', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-pad-*.c'))}),
    'int_madd': ('S8-07 V16SI multiply-add as vpmadd231d', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-vec-imadd.c'])}),
    'knc_scheduler': ('S6-06 vector/scalar pairing and address separation; S12-31 compare with its jump', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-scheduler*.c'))}),
    'knc_costs': ('S6-05 measured KNC vectorizer cost decisions', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-cost-*.c'))}),
    'loop_reports': ('S6-04 KNC per-loop optimization reports', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-loop-report-*.c'))}),
    'short_vector_abi': ('S5-21 V16HI stack argument and hidden result pointer', {
        't1': lambda runner: importlib.import_module('scalar_abi').t1_short_vector(runner),
        't2': lambda runner: importlib.import_module('scalar_abi').t2_short_vector(runner)}),
    'byte_word': ('S5-16 byte/word converting loads, stores and alignment', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-convert-byte-*.c'))}),
    'fp_minmax': ('S5-15 FP min/max and reductions', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-fp-minmax-*.c'))}),
    'gather_scatter': ('S5-13 signed 16-lane indexed loads and stores', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-gather16-*.c'))}),
    'division': ('S5-11 correctly rounded FP32 division and masked tail', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-div-f32.c'])}),
    'sqrt': ('S5-10 correctly rounded FP32 square root', {
        't1': lambda runner: (runner.t1_sources([runner.source_dir / 'knc-vec-autovec.c']),
                              importlib.import_module('s5_10_checks').t1(runner))}),
    'conversions': ('S5-08 same-width signed and unsigned conversions', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-convert-same.c'])}),
    'reductions': ('S5-07 reduction trees and strict FP ordering', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-reduce-*.c'))}),
    'xi_copy': ('S3-20 XI memory copies and byte element updates at O0, O1 and O2', {
        't1': lambda runner: runner.t1_sources(runner.source_dir.glob('knc-xi-copy-O*.c'))}),
    'native_tls': ('S3-14 native TLS sequences versus the donor at O2, PIC and O0', {
        't1': lambda runner: importlib.import_module('native_tls').t1(runner)}),
    'affine_fortran': ('S3-08 Fortran affine acceptance rows (GCC 16)', {
        't1': lambda runner: importlib.import_module('affine_fortran').t1(runner),
        't2': lambda runner: importlib.import_module('affine_fortran').t2(runner)}),
    'fast_math': ('S2-15 fast-math startup links and MXCSR disassembly', {
        't2': lambda runner: importlib.import_module('fast_math').t2(runner)}),
    'x87_precision': ('S16-213 link the default and 53-bit x87 startup probes', {
        't1': lambda runner: runner.t1_x87_precision()}),
    'libgcc_link': ('S2-07 fork helper link only', {
        't2': lambda runner: importlib.import_module('libgcc').link(runner, 'gcc16')}),
    'libgcc': ('S2-07 static runtime archive lint and helper links', {
        't2': lambda runner: importlib.import_module('libgcc').t2(runner)}),
    'atomics': ('S2-06 atomic widths, libatomic fallbacks and spin hint', {
        't1': lambda runner: importlib.import_module('atomics').t1(runner),
        't2': lambda runner: importlib.import_module('atomics').t2(runner)}),
    'x87_spill': ('S2-05 x87 forms, donor truth tables and XI spill alignment', {
        't1': lambda runner: importlib.import_module('x87_spill').t1(runner)}),
    'secondary_reload': ('S2-04 Fortran address-loss reproducer and mixed GPR/zmm pressure', {
        't1': lambda runner: importlib.import_module('secondary_reload').t1(runner),
        't2': lambda runner: importlib.import_module('secondary_reload').t2(runner)}),
    'varargs_abi': ('S2-03 AL, register save area and varargs cross-links only', {
        't1': lambda runner: importlib.import_module('varargs_abi').t1(runner),
        't2': lambda runner: importlib.import_module('varargs_abi').t2(runner)}),
    'scalar_abi': ('S2-02 donor ABI probes and bidirectional cross-links only', {
        't1': lambda runner: importlib.import_module('scalar_abi').t1(runner),
        't2': lambda runner: importlib.import_module('scalar_abi').t2(runner)}),
    'abi_gaps': ('S3-15 packed varargs and ms_abi diagnostics', {
        't1': lambda runner: importlib.import_module('scalar_abi').t1_abi_gaps(runner)}),
    'link_defaults': ('S1-06 T1 ABI macros and T2 integer link with fork-built runtime', {
        't1': lambda runner: runner.t1_sources([runner.source_dir / 'knc-link-defaults.c']),
        't2': lambda runner: runner.t2_link_defaults()}),
    'vector': ('S3 vector code generation probes (knc-vec-*.c)', {
        't1': lambda runner: importlib.import_module('knc_vector').t1(runner)}),
    'vector_unaligned': ('S3-05 unaligned packed moves only', {
        't1': lambda runner: importlib.import_module('knc_vector').t1_unaligned(runner)}),
    'vector_byte_aligned': ('S3-21 byte-aligned packed accesses at O2 and O3', {
        't1': lambda runner: importlib.import_module('knc_vector').t1_byte_aligned(runner)}),
    'vector_fp': ('S3-06 packed FP arithmetic, broadcasts and generic expressions', {
        't1': lambda runner: importlib.import_module('knc_vector').t1_fp(runner)}),
}


def loop_lines(source):
    """Map each affine function to its loop's source line, for opt-info scans."""
    result = {}
    function = None
    for number, line in enumerate(source.splitlines(), 1):
        for name in FUNCTIONS[:2]:
            if re.match(r'\s*' + name + r'\s*\(', line):
                function = name
        if function and re.search(r'\bfor\s*\(', line):
            result[function] = number
            function = None
    return result


def function_body(assembly, name):
    # Local labels and other functions must never donate instructions to a scan.
    name = re.escape(name)
    match = re.search(r'^' + name + r':\s*\n(.*?)^\s*\.size\s+' + name + r'\s*,',
                      assembly, re.M | re.S)
    return match[1] if match else None


def work_guarded_fork(dump, function, arguments):
    """Follow the profitable successor and check its actual worker operand."""
    for body in re.split(r'^;; Function ', dump, flags=re.M):
        if body.startswith(function + ' ('):
            break
    else:
        return False
    query = re.search(r'^\s+(\w+) = __knc_autopar_choose_v4 \('
                      + arguments, body, re.M)
    if not query:
        return False
    count = re.search(r'^\s+(\w+) = \(unsigned int\) ' + re.escape(query[1]) + ';', body, re.M)
    if not count:
        return False
    worker = re.escape(count[1])
    branch = re.search(r'if \(' + worker + r' (>|<=) 1\)\s+'
                       r'goto <bb (\d+)>[^\n]*\s+else\s+goto <bb (\d+)>', body)
    if not branch:
        return False
    parallel, serial = (branch[2], branch[3]) if branch[1] == '>' else (branch[3], branch[2])
    blocks = re.split(r'^  <bb (\d+)>[^\n]*\n', body, flags=re.M)
    code = dict(zip(blocks[1::2], blocks[2::2]))
    fallthrough = dict(zip(blocks[1::2], blocks[3::2]))
    pending, visited = [serial], set()
    while pending:
        node = pending.pop()
        if node in visited:
            continue
        visited.add(node)
        if node not in code or 'GOMP_parallel (' in code[node]:
            return False
        successors = re.findall(r'goto <bb (\d+)>', code[node])
        if not successors and not re.search(r'^\s*return\b', code[node], re.M):
            if node not in fallthrough:
                return False
            successors.append(fallthrough[node])
        pending.extend(successors)
    target = code.get(parallel, '')
    return re.search(r'__knc_GOMP_parallel \(' + re.escape(function)
                     + r'\._loopfn\.\d+, [^,]+, ' + worker + r', \w+\);', target) is not None


def asm_branches(body):
    lines = [line.split('#', 1)[0] for line in body.splitlines()]
    labels = {}
    starts = {0, len(lines)}
    jumps = {}
    for i, line in enumerate(lines):
        label = re.match(r'\s*([\w.$]+):', line)
        if label:
            labels[label[1]] = i
            starts.add(i)
        # Accept either operand order for KNC mask branches.
        branch = re.match(r'\s*(j\w+|ret\w*)\b(.*)', line)
        if branch:
            target = re.fullmatch(r'\s*(?:%k[0-7]\s*,\s*)?([\w.$]+)'
                                  r'(?:\s*,\s*%k[0-7])?\s*',
                                  branch[2])
            jumps[i] = (branch[1], target[1] if target else None)
            starts.add(i + 1)
    return lines, labels, jumps, starts


def autopar_nesting_guard(body):
    lines, labels, jumps, _ = asm_branches(body or '')
    queries = [i for i, line in enumerate(lines)
               if re.fullmatch(r'\s*callq?\s+omp_in_parallel(?:@PLT)?\s*', line)]
    if len(queries) != 1:
        return False
    # The query returns an int in %eax.  Find the two successors of its zero test.
    # Moves keep the flags: reloads of values spilled around the query may sit between the
    # test and its branch (S16-232 puts the query in its own block).
    following = [i for i in range(queries[0] + 1, len(lines))
                 if lines[i].strip() and not lines[i].lstrip().startswith('.')
                 and not re.match(r'\s*mov\w*\s', lines[i])]
    if len(following) < 2 or not re.fullmatch(
            r'\s*(?:testl?\s+%eax,\s*%eax|cmpl?\s+\$0,\s*%eax)\s*', lines[following[0]]):
        return False
    # A mov between the call and the test must not overwrite the answer in %eax.
    if any(re.match(r'\s*mov\w*\s.*,\s*%(?:[re]?ax|al)\s*$', lines[i])
           for i in range(queries[0] + 1, following[0])):
        return False
    branch = following[1]
    opcode, target = jumps.get(branch, ('', None))
    if opcode not in ('je', 'jz', 'jne', 'jnz') or target not in labels:
        return False
    active, inactive = labels[target], branch + 1
    if opcode in ('je', 'jz'):
        active, inactive = inactive, active

    def reaches_fork(start):
        pending = [start]
        seen = set()
        while pending:
            i = pending.pop()
            if i in seen or i >= len(lines):
                continue
            seen.add(i)
            if re.fullmatch(r'\s*(?:callq?|jmpq?)\s+GOMP_parallel(?:@PLT)?\s*', lines[i]):
                return True
            opcode, target = jumps.get(i, ('', None))
            if target in labels:
                pending.append(labels[target])
            elif opcode.startswith('j'):
                return None  # An unresolved edge cannot prove the fork is unreachable.
            if not opcode.startswith(('jmp', 'ret')):
                pending.append(i + 1)
        return False

    return reaches_fork(active) is False and reaches_fork(inactive) is True


def loops(body):
    """Find CFG cycles closed by layout-backward jumps, including cold blocks."""
    lines, labels, jumps, starts = asm_branches(body)

    boundaries = sorted(starts)
    blocks = list(zip(boundaries, boundaries[1:]))
    block_at = {start: b for b, (start, end) in enumerate(blocks)}
    edges = [set() for block in blocks]
    backedges = []
    for b, (start, end) in enumerate(blocks):
        opcode, target = jumps.get(end - 1, ('', None))
        if target in labels:
            header = block_at[labels[target]]
            edges[b].add(header)
            if labels[target] < end - 1:
                backedges.append((b, header))
        if not opcode.startswith(('jmp', 'ret')) and b + 1 < len(blocks):
            edges[b].add(b + 1)
    predecessors = [set() for block in blocks]
    for b, successors in enumerate(edges):
        for successor in successors:
            predecessors[successor].add(b)

    def reachable(seed, graph, header):
        # Never cross the header again: it closes this cycle.
        seen = {seed}
        pending = [seed]
        while pending:
            for successor in graph[pending.pop()]:
                if successor != header and successor not in seen:
                    seen.add(successor)
                    pending.append(successor)
        return seen

    for latch, header in backedges:
        forward = reachable(header, edges, header)
        if latch not in forward:
            continue  # A backward jump alone does not establish a loop.
        backward = reachable(latch, predecessors, header) if latch != header else set()
        members = (forward & backward) | {header}
        yield '\n'.join(line for b in sorted(members)
                        for line in lines[blocks[b][0]:blocks[b][1]])


def autopar_admission_guard(body, cutoff):
    """Follow the unsigned trip comparison to the serial stores and the selector."""
    lines, labels, jumps, _ = asm_branches(body or '')

    def reachable(start, stop=None):
        pending, seen = [start], set()
        while pending:
            i = pending.pop()
            if i == stop or i in seen or i >= len(lines):
                continue
            seen.add(i)
            opcode, target = jumps.get(i, ('', None))
            if target in labels:
                pending.append(labels[target])
            if not opcode.startswith(('jmp', 'ret')):
                pending.append(i + 1)
        return '\n'.join(lines[i] for i in sorted(seen))

    call = r'^\s*(?:callq?\b|jmpq?\s+(?!\.L)\S+)'
    compare = re.compile(r'^\s*cmp[lq]\s+\$(?:' + cutoff + r'),\s*%\w+\s*$')
    for i, (op, target) in jumps.items():
        if op not in ('jb', 'jbe', 'ja', 'jae') or target not in labels:
            continue
        # Moves preserve the compare flags.
        previous = next((line for line in reversed(lines[:i]) if line.strip()
                         and (line.strip().endswith(':') or not line.lstrip().startswith('.'))
                         and not re.match(r'^[ \t]*mov\w*[ \t]', line)), '')
        if not compare.match(previous):
            continue
        small, large = labels[target], i + 1
        if op in ('ja', 'jae'):
            small, large = large, small
        serial = reachable(small)
        admitted = reachable(large)
        if (not re.search(call, reachable(0, stop=i), re.M)
                and not re.search(call, serial, re.M)
                and re.search(r'^\s*movq\s+%\w+,\s*[^%\n]*\(', serial, re.M)
                and re.search(r'^\s*callq?\s+__knc_autopar_choose_v4\b', admitted, re.M)
                and re.search(r'\b__knc_GOMP_parallel\b', admitted)):
            return True
    return False


def scan_t1(assembly, report, source, fast=False):
    failures = []
    locations = loop_lines(source)
    for name in FUNCTIONS:
        body = function_body(assembly, name)
        if body is None:
            failures.append(name + ': missing function boundary')
            continue
        body = '\n'.join(line.split('#', 1)[0] for line in body.splitlines())
        if name == 'recurrence_f32':
            if PACKED.search(body):
                failures.append(name + ': packed zmm FP arithmetic in scalar recurrence')
            continue
        suffix = 'ps' if name.endswith('f32') else 'pd'
        patterns = ([r'vfmadd\w*' + suffix] if fast else ['vmul' + suffix, 'vadd' + suffix])
        # Exclude the retry of a single indexed memory instruction.
        def retry_only(loop):
            lines = [line for line in loop.splitlines()
                     if line.strip() and not re.match(r'\s*[\w.$]+:', line)]
            ops = [line.strip().split()[0] for line in lines]
            return (len(ops) >= 2 and re.fullmatch(r'vp?(?:gather|scatter)\w+', ops[0])
                    and (ops[1:] == ['jknzd'] or ops[1:] in (['kortest', 'jne'], ['kortest', 'jnz'])))
        candidates = [loop for loop in loops(body) if not retry_only(loop)]
        scalar_loops = [loop for loop in candidates if not PACKED.search(loop)]
        # S8-02 (ADR-0009 amendment 1 point 9): GCC 16's remainder is a masked
        # gather/scatter epilogue and no x87 loop remains; the donor keeps the
        # x87 remainder loop.
        masked_tail = re.search(r'\bv(?:gather|scatter)d' + suffix + r'\s[^\n]*\{%k[1-7]\}', body)
        if masked_tail:
            if scalar_loops:
                failures.append(name + ': x87 loop remains beside the masked tail')
        elif not scalar_loops or any('%zmm' in loop for loop in scalar_loops):
            failures.append(name + ': missing scalar tail or packed access in scalar loop')
        elif not all(re.search(r'\bfmul\w*\b', loop)
                     and re.search(r'\bfadd\w*\b', loop) for loop in scalar_loops):
            failures.append(name + ': peel/remainder arithmetic is not x87')
        if not any(PACKED.search(loop) for loop in candidates):
            failures.append(name + ': no packed `zmm` arithmetic')
        elif not any(all(re.search(r'\b' + p + r'\b[^\n]*%zmm\d+\b', loop)
                         for p in patterns) for loop in candidates):
            failures.append(name + ': main loop lacks ' + ' and '.join(patterns))
        if not fast and re.search(r'\bv(?:f[mn]|fnm)\w*(?:ps|pd)\b', body):
            failures.append(name + ': fused arithmetic with contraction off')
        line = locations.get(name)
        if line is None or not re.search(r'(?:^|[/\\\s])loops\.c:' + str(line) +
                                         r'(?::\d+)?:[^\n]*\b(?:LOOP VECTORIZED|loop vectorized|vectorized loop)\b', report):
            failures.append(name + ': no -fopt-info-vec report for this loop')
    return failures


def scan_elf(data):
    try:
        if data[:6] != b'\x7fELF\x02\x01':
            return ['not a little-endian ELF64 file']
        failures = []
        if struct.unpack_from('<H', data, 18)[0] != 181:
            failures.append('ELF machine is not 181 (EM_K1OM)')
        offset = struct.unpack_from('<Q', data, 32)[0]
        size, count = struct.unpack_from('<HH', data, 54)
        interpreters = []
        for i in range(count):
            entry = offset + i * size
            if struct.unpack_from('<I', data, entry)[0] == 3:
                start = struct.unpack_from('<Q', data, entry + 8)[0]
                length = struct.unpack_from('<Q', data, entry + 32)[0]
                interpreters.append(data[start:start + length])
        if interpreters != [b'/lib64/ld-linux-k1om.so.2\0']:
            failures.append('wrong or missing KNC interpreter')
        return failures
    except (struct.error, IndexError):
        return ['truncated ELF headers']


def versioned_symbols(text, undefined):
    result = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 8 or not fields[0].endswith(':'):
            continue
        if (fields[6] == 'UND') != undefined:
            continue
        name = fields[7].replace('@@', '@')
        if '@' in name:
            result.add(name)
    return result


class Runner:
    function_body = staticmethod(function_body)
    root = ROOT

    def __init__(self, args):
        self.args = args
        manifest = json.loads((ROOT / 'toolchain/manifest.json').read_text())
        self.tc = PROJECT / manifest['root']
        self.sysroot = self.tc / manifest['sysroot']
        self.gcc_build = Path(storage.gcc_build_dir(PROJECT))
        build = self.gcc_build / 'gcc'
        self.cc = Path(args.cc) if args.cc else (build / 'xgcc' if args.compiler == 'gcc16' else self.tool('gcc'))
        self.cc_flags = ['-B' + str(build) + '/'] if args.compiler == 'gcc16' and not args.cc else []
        self.env = os.environ.copy()
        tool_paths = ['cross/bin'] + (['cygwin/bin'] if sys.platform == 'cygwin' or os.name == 'nt' else [])
        self.env['PATH'] = os.pathsep.join(str(self.tc / p) for p in tool_paths) + os.pathsep + self.env.get('PATH', '')
        output_root = (ROOT / '.scratch' if getattr(args, 'option_compat', False)
                       or getattr(args, 'x86_intrin_helpers', False) or getattr(args, 'autopar_runtime', False)
                       or getattr(args, 'x64_build_line', False) or os.environ.get('KNC_GCC_BUILD')
                       else PROJECT / '.work/_shared/check')
        output_root.mkdir(parents=True, exist_ok=True)
        self._output = tempfile.TemporaryDirectory(dir=output_root,
                                                  prefix=args.compiler + '-',
                                                  ignore_cleanup_errors=True)
        self.out = Path(self._output.name)
        self.lines = []
        self.failed = False
        self.fixture = ROOT / 'tests/acceptance/m1_affine'
        self.source_dir = ROOT / 'tests/t1'
        self.flags = ['-O2', '-ftree-vectorize', '--sysroot=' + str(self.sysroot)]
        self.off_object = None

    def tool(self, name):
        suffix = '.exe' if os.name == 'nt' or sys.platform == 'cygwin' else ''
        return self.tc / ('cross/bin/k1om-mpss-linux-' + name + suffix)

    def say(self, text):
        print(text, flush=True)
        self.lines.append(text)

    def result(self, label, failures):
        self.failed |= bool(failures)
        self.say(('FAIL ' if failures else 'PASS ') + label + (': ' + '; '.join(failures) if failures else ''))

    def command(self, *args, check=True, timeout=60, cwd=ROOT):
        result = subprocess.run([str(a) for a in args], env=self.env, cwd=cwd,
                                text=True, errors='replace', stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=timeout)
        if not check:
            return result
        if result.returncode:
            raise RuntimeError('command %s exited %d: %s' %
                               (' '.join(str(a) for a in args), result.returncode, result.stdout[-2500:]))
        return result.stdout

    def t0(self):
        # Compiler regressions only; pm/git/dispatch suites have separate runners.
        for directory, pattern in (('tests/regress', 'test_*.py'),
                                   ('tests/tools', 'test_doctor.py'),
                                   ('tests/tools', 'test_corpus.py'),
                                   ('tests/tools', 'test_corpus_v2.py'),
                                   ('tests/tools', 'test_portability.py'),
                                   ('tests/tools', 'test_knc_lint.py'),
                                   ('tests/tools', 'test_status_fast.py')):
            label = directory + '/' + pattern
            try:
                # 1800 s: the regress suite takes about 380 s alone and over 900 s while the
                # other GCC lane builds or runs torture (S8-18, two trees; 2026-11-09).
                output = self.command(sys.executable, '-m', 'unittest', 'discover', '-s', directory, '-p', pattern, timeout=1800)
                self.say('PASS t0 ' + label + ': ' + ' '.join(output.strip().splitlines()[-3:]))
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                self.result('t0 ' + label, [str(error)])

    def run_selections(self, tier):
        selected = False
        args = getattr(self, 'args', None)
        for name, (help_text, handlers) in SELECTIONS.items():
            if not getattr(args, name, False) or tier not in handlers:
                continue
            selected = True
            try:
                handlers[tier](self)
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                self.result(tier + ' ' + name.replace('_', '-') + ' infrastructure', [str(error)])
        return selected

    def t1_mask_branch(self):
        result = self.command(sys.executable, self.source_dir / 'knc-mask-branch.py',
                              self.tool('as'), self.tool('objdump'), self.cc, *self.cc_flags, check=False)
        self.result('t1 mask branch displacement', [result.stdout.strip()] if result.returncode else [])

    def t1_advisor(self):
        # S16-269: JSON records match the text; records never change object code.
        result = self.command(sys.executable, self.source_dir / 'knc-parloops-advisor.py', self.tool('as'),
                              self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot), check=False, timeout=600)
        self.result('t1 parloops advisor records', [result.stdout.strip()] if result.returncode else [])

    def t1_range_version(self):
        result = self.command(sys.executable, self.source_dir / 'knc-range-version.py', self.out,
                              self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot), check=False, timeout=600)
        self.result('t1 range version C++ and Fortran', [result.stdout.strip()] if result.returncode else [])

    def t1_stored_fn_spec(self):
        # S16-290: stored-function speculation sees const, typedef and C++ const-member loads.
        result = self.command(sys.executable, self.source_dir / 'knc-stored-fn-spec.py', self.cc, *self.cc_flags,
                              '--sysroot=' + str(self.sysroot), check=False, timeout=600)
        self.result('t1 stored function speculation', [result.stdout.strip()] if result.returncode else [])

    def t1_parloops_preheader(self):
        # S16-291: autopar leaves every loop with a preheader for the ranger's scalar-evolution query.
        result = self.command(sys.executable, self.source_dir / 'knc-parloops-preheader.py', self.cc, *self.cc_flags,
                              '--sysroot=' + str(self.sysroot), check=False, timeout=600)
        self.result('t1 parloops preheader', [result.stdout.strip()] if result.returncode else [])

    def t1(self):
        if self.run_selections('t1'):
            return
        if getattr(getattr(self, 'args', None), 'compiler', None) == 'gcc16':
            self.t1_mask_branch()
            self.t1_advisor()
            self.t1_range_version()
            self.t1_stored_fn_spec()
            self.t1_parloops_preheader()
            self.t1_autopar_clipped()
            self.t1_x87_precision()
            import scalar_abi
            scalar_abi.t1(self)
            import secondary_reload
            secondary_reload.t1(self)
            self.t1_sources()
            import s5_10_checks
            s5_10_checks.t1(self)
            import knc_vector
            knc_vector.t1_byte_aligned(self)
            import native_tls
            native_tls.t1(self)
            import s10_13_checks
            s10_13_checks.t1(self)
            import s12_30_precision
            s12_30_precision.t1(self)
            import s15_05_checks
            s15_05_checks.t1(self, sources=False)
            self.t1_x64_build_line()
        source = (self.fixture / 'loops.c').read_text()
        # S15-72: -march=knc runs short leftovers in a scalar copy; these scans
        # check the masked tail itself (ADR-0009 amendment 1 point 9), so they
        # turn that threshold off.
        tail = (['--param=vect-masked-epilogue-min-niters=0']
                if getattr(getattr(self, 'args', None), 'compiler', None) == 'gcc16' else [])
        for mode in ('off', 'fast'):
            asm = self.out / ('loops-' + mode + '.s')
            obj = self.out / ('loops-' + mode + '.o')
            report = self.command(self.cc, *self.cc_flags, *self.flags, *tail, '-ffp-contract=' + mode,
                                  '-fopt-info-vec-all', '-S', self.fixture / 'loops.c', '-o', asm)
            (self.out / ('loops-' + mode + '.vec')).write_text(report)
            self.command(self.tool('as'), '--march=k1om', asm, '-o', obj)
            self.result('t1 ' + mode + ' assembly --march=k1om', [])
            self.command(sys.executable, ROOT / 'tools/knc_lint', asm, obj)
            self.result('t1 ' + mode + ' knc_lint', [])
            self.result('t1 ' + mode + ' function scans', scan_t1(asm.read_text(), report, source, mode == 'fast'))
            if mode == 'off':
                self.off_object = obj
        if getattr(getattr(self, 'args', None), 'compiler', None) == 'gcc16':
            import affine_fortran
            affine_fortran.t1(self)

    def t1_autopar_clipped(self):
        source = self.source_dir / 's16-247/clipped.c'
        sections = ('.text.clipped', '.text.dependent', '.text.clipped_big')
        images = []
        for arm, options in [('serial', ['-fno-tree-parallelize-loops']), ('adaptive', [])]:
            asm = self.out / (arm + '.s')
            obj = self.out / (arm + '.o')
            raws = {}
            self.command(self.cc, *self.cc_flags, '-O3', '-mphinix', *options,
                         '-ffunction-sections', '-S', source, '-o', asm)
            self.command(self.tool('as'), '--march=k1om', asm, '-o', obj)
            for section in sections:
                raw = self.out / (arm + section[1:] + '.bin')
                self.command(self.tool('objcopy'), '-j', section, '-O', 'binary', obj, raw)
                raws[section] = raw.read_bytes()
            images.append(raws)
        serial, adaptive = images
        text = (self.out / 'adaptive.s').read_text()
        failures = []
        for section in sections[:2]:
            name = section[6:]
            if not serial[section] or not adaptive[section]:
                failures.append('empty ' + section)
            elif serial[section] != adaptive[section]:
                failures.append(f'{section} differs with autopar (serial {len(serial[section])} bytes, '
                                f'adaptive {len(adaptive[section])} bytes)')
            if name + '._loopfn.' in text or name + '.knc_parallel' in text:
                failures.append('outlined a worker for ' + name)
        if 'clipped_big._loopfn.' not in text and 'clipped_big.knc_parallel' not in text:
            failures.append('above-floor clipped_big got no worker')
        self.result('t1 clipped tile object code', failures)

    def t1_sources(self, sources=None, options_set=None):
        selected = (s for s in self.source_dir.glob('*.c')
                    if not s.name.startswith('knc-abi-')
                    and s.name not in ('knc-vec-byte-aligned.c', 'knc-tls.c',
                                       'knc-short-vector.c', 'knc-option-compat.c',
                                       'knc-x64-build-line.c', 'knc-reject-avx.c'))
        if sources is None:
            # S16-271: C++ and Fortran sources that carry T1 directives.
            patterns = ('*.cc', '*.f90') if self.args.compiler == 'gcc16' or self.args.cc else ()
            selected = [*selected, *(s for pattern in patterns
                                     for s in self.source_dir.glob(pattern)
                                     if re.search(r'(?m)^\s*(?://|!)\s*options:', s.read_text()))]
        for source in sorted(selected if sources is None else sources):
            label = 't1 ' + source.name + (' ' + ' '.join(options_set) if options_set else '')
            try:
                directives = []
                option_sets = []
                for line in source.read_text().splitlines():
                    match = re.match(r'^\s*(?://|!)\s*(options|asm-same|scan-asm|scan-asm-not|scan-output|scan-output-not|scan-debug-info|scan-broadcast-alignment|error)(?:@([^:\s]*))?:\s*(.*)$', line)
                    function = re.match(r'^\s*(?://|!)\s*(scan-asm-func|scan-asm-loop-not|scan-asm-loop-accumulators|scan-asm-autopar-guard|scan-asm-admission|scan-work-guard)(?:@([^:\s]*))?\s+(\S+):\s*(.*)$', line)
                    if match:
                        kind, sets, pattern = match.groups()
                        if kind == 'options':
                            option_sets.append(shlex.split(pattern))
                        else:
                            directives.append((kind, None, pattern, sets))
                    elif function:
                        kind, sets, name, pattern = function.groups()
                        directives.append((kind, name, pattern, sets))
                    elif re.match(r'^\s*(?://|!)\s*[a-z-]+@', line):
                        raise RuntimeError('malformed directive scope: ' + line.strip())
                # S15-69: several options lines run every directive once per line.
                if options_set is None and len(option_sets) > 1:
                    for each in option_sets:
                        self.t1_sources([source], each)
                    continue
                options = options_set or (option_sets or [['-O2']])[-1]
                # S16-295: NAME@1,3 keeps a directive to those options lines (1-based).
                here = str(option_sets.index(options) + 1) if options in option_sets else '1'
                directives = [d[:3] for d in directives
                              if d[3] is None or int(here) in directive_scope(d[3], len(option_sets))]
                errors = [directive for directive in directives if directive[0] == 'error']
                # knc-short-row.c, .cc and .f90 keep apart.
                stem = source.stem + ('' if source.suffix == '.c' else '-' + source.suffix[1:])
                asm = self.out / (stem + '.s')
                obj = self.out / (stem + '.o')
                compiler, language = self.cc, []
                if source.suffix == '.cc':
                    headers = (self.tc.parent / 'gcc-knc-16.2.0'
                               / 'k1om-mpss-linux/include/c++/16.2.0')
                    language = ['-nostdinc++']
                    for path in (headers, headers / 'k1om-mpss-linux', headers / 'backward'):
                        language += ['-isystem', str(path)]
                elif source.suffix == '.f90':
                    compiler = self.cc.with_name(self.cc.name.replace('xgcc', 'gfortran').replace('gcc', 'gfortran'))
                compiled = self.command(compiler, *self.cc_flags, *language, *options,
                                        '--sysroot=' + str(self.sysroot), '-S', source, '-o', asm,
                                        check=False)
                failures = []
                if errors:
                    for kind, name, pattern in errors:
                        if compiled.returncode == 0 or not re.search(pattern, compiled.stdout, re.M):
                            failures.append('error: ' + pattern)
                            break
                else:
                    if compiled.returncode:
                        raise RuntimeError('compile exited %d: %s' %
                                           (compiled.returncode, compiled.stdout[-2500:]))
                    # --help=target reports defaults without producing assembly.
                    output_only = bool(directives) and all(
                        kind == 'scan-output' for kind, name, pattern in directives)
                    assembly = '' if output_only else asm.read_text()
                    debug_info = ''
                    if any(kind == 'scan-debug-info' for kind, name, pattern in directives):
                        self.command(self.tool('as'), '--march=k1om', asm, '-o', obj)
                        debug_info = self.command(self.tool('readelf'), '--debug-dump=info', obj)
                    for kind, name, pattern in directives:
                        if kind == 'asm-same':
                            # S16-295: the same source with more options gives the same assembly.
                            other = self.out / (stem + '-same.s')
                            again = self.command(compiler, *self.cc_flags, *language, *options, *shlex.split(pattern),
                                                 '--sysroot=' + str(self.sysroot), '-S', source, '-o', other,
                                                 check=False)
                            if again.returncode or other.read_text() != assembly:
                                failures.append('asm differs with ' + pattern)
                                break
                            continue
                        if kind == 'scan-work-guard':
                            if not work_guarded_fork(compiled.stdout, name, pattern):
                                failures.append(name + ': expected selected worker count to guard and supply fork')
                            continue
                        body = (compiled.stdout if kind in ('scan-output', 'scan-output-not') else
                                debug_info if kind == 'scan-debug-info' else
                                function_body(assembly, name) if name else assembly)
                        if kind == 'scan-broadcast-alignment':
                            from s12_29_checks import broadcast_alignment
                            failures.extend(broadcast_alignment(assembly))
                            if failures:
                                break
                            continue
                        elif kind == 'scan-asm-loop-accumulators':
                            # Count distinct self-updating vector sums within
                            # one backward loop, never the horizontal epilogue.
                            counts = []
                            for loop in loops(body or ''):
                                accumulators = set()
                                for line in loop.splitlines():
                                    add = re.match(r'\s*vaddpd\s+(.+),\s*(%zmm\d+)(?:\{%k\d+\})?\s*$', line)
                                    if add and add[2] in re.findall(r'%zmm\d+\b', add[1]):
                                        accumulators.add(add[2])
                                counts.append(len(accumulators))
                            count = max(counts, default=0)
                            expected = int(pattern.rstrip('+'))
                            failed = (count < expected if pattern.endswith('+')
                                      else count != expected)
                            if failed:
                                failures.append('vector accumulators: got %d, expected %s'
                                                % (count, pattern))
                        elif kind == 'scan-asm-loop-not':
                            # Permit scalar-result transport after a reduction,
                            # but reject stack accumulators in a backward loop.
                            candidates = list(loops(body)) if body is not None else []
                            failed = not candidates or any(re.search(pattern, loop, re.M)
                                                           for loop in candidates)
                        elif kind == 'scan-asm-admission':
                            if not autopar_admission_guard(body, pattern):
                                failures.append(f'{name}: small trips must reach serial stores without a call; '
                                                'admitted trips must reach the selector and fork')
                                break
                            continue
                        elif kind == 'scan-asm-autopar-guard':
                            if not autopar_nesting_guard(body):
                                failures.append(f'{name}: active callers must bypass GOMP_parallel'
                                                ' and inactive callers must be able to reach it')
                                break
                            continue
                        else:
                            found = body is not None and re.search(pattern, body, re.M) is not None
                            failed = found if kind in ('scan-asm-not', 'scan-output-not') else not found
                        if failed:
                            failures.append(kind + (' ' + name if name else '') + ': ' + pattern)
                            break
                    if not output_only:
                        if not debug_info:
                            self.command(self.tool('as'), '--march=k1om', asm, '-o', obj)
                        self.command(sys.executable, ROOT / 'tools/knc_lint', asm, obj)
                self.result(label, failures)
            except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError, re.error) as error:
                self.failed = True
                self.say('ERROR ' + label + ': ' + str(error))

    def t1_imci_intrinsics(self):
        self.t1_sources(self.source_dir.glob('knc-imci-*.c'))
        # The source directives check the unfused expression at default flags.
        source = self.source_dir / 'knc-imci-fp.c'
        asm = self.out / 'imci-contract.s'
        for option in ('-ffast-math', '-ffp-contract=fast'):
            label = 't1 IMCI contraction ' + option
            compiled = self.command(self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot),
                                    '-O2', '-march=knc', option, '-S', source, '-o', asm,
                                    check=False)
            if compiled.returncode:
                errors = [line for line in compiled.stdout.splitlines() if 'error:' in line]
                self.result(label, errors[:1] or [f'compiler exited {compiled.returncode}'])
                continue
            assembly = asm.read_text()
            failures = []
            for suffix in ('ps', 'pd'):
                name = 'contract_' + suffix
                body = function_body(assembly, name) or ''
                if not re.search(r'\bvfmadd(?:132|213|231)' + suffix + r'\s', body):
                    failures.append(name + ' has no fused multiply-add')
            if option == '-ffast-math':
                body = function_body(assembly, 'strict_caller') or ''
                ops = re.findall(r'\bv(?:mul|add|fn?m(?:add|sub)\d+)ps\b', body)
                if ops != ['vmulps', 'vaddps']:
                    failures.append('strict_caller expected vmulps then vaddps, got ' + str(ops))
            self.result(label, failures)
        source = self.out / 'imci-header.cc'
        source.write_text('#include <zmmintrin.h>\n')
        self.command(self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot),
                     '-march=knc', '-std=c++17', '-pedantic', '-fsyntax-only', source)
        self.result('t1 <zmmintrin.h> in C++17', [])

    def t1_x86_intrin_helpers(self):
        source = self.source_dir / 'knc-x86-intrin-helpers.c'
        self.t1_sources([source])
        for language in ('c', 'c++'):
            diagnostic = self.command(
                self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot),
                '-march=knc', '-fsyntax-only', '-DTEST_UNSUPPORTED',
                '-x', language, source, check=False)
            errors = re.findall(r'^.*: error: (.*)$', diagnostic.stdout, re.M)
            expected = (diagnostic.returncode != 0 and len(errors) == 1
                        and '_mm_setcsr' in errors[0] and 'KNC' in errors[0])
            self.result('t1 unsupported x86 intrinsic in ' + language,
                        [] if expected else diagnostic.stdout.strip().splitlines()[-8:]
                        or ['expected one KNC error for _mm_setcsr'])

    def t1_x64_build_line(self):
        source = self.source_dir / 'knc-x64-build-line.c'
        asm = self.out / (source.stem + '.s')
        obj = asm.with_suffix('.o')
        isa_flags = ['-msse2', '-mssse3', '-msse4.2', '-mavx2', '-mavx512f',
                     '-mfma', '-mbmi', '-mbmi2', '-mmovbe', '-mmmx']
        cases = [
            ('native', ['-march=native', '-mtune=native'], ['-march=native', '-mtune=native'], ''),
            ('AMD tuning', ['-march=znver4', '-mtune=znver4', '-mtune-ctrl=use_ffreep', '-DPROBE_TUNE'],
             ['-march=znver4', '-mtune=znver4', 'tune=znver3'], ''),
            ('ISA switches', isa_flags + ['-Wp,-mf16c', '-Xpreprocessor', '-maes'],
             isa_flags + ['-mf16c', '-maes'], ''),
            ('target attribute', ['-DPROBE_TARGET'], ['avx2', 'arch=haswell'], ''),
            ('target pragma', ['-DPROBE_PRAGMA'], ['avx512f'], ''),
            ('target_clones', ['-DPROBE_CLONES'], ['target_clones'],
             r'\bprobe\.(?:default|avx2|arch|resolver)|\bgnu_indirect_function\b'),
            ('C++ target versions', ['-DPROBE_VERSIONS', '-x', 'c++'], ['non-default versions'],
             r'\.(?:popcnt|ifunc|resolver)\b|\bgnu_indirect_function\b|\$29\b'),
            ('C++ constructor', ['-DPROBE_CTOR', '-x', 'c++', '-O0'], ['avx2', 'non-default versions'],
             r'\.(?:avx2|ifunc|resolver)\b'),
            ('CPU supports', ['-DPROBE_CPU', '-O0', '-march=knc', '-mpopcnt', '-mlzcnt'],
             [], r'\b__cpu_(?:model|features2)\b'),
        ]
        for name, options, expected, forbidden in cases:
            result = self.command(self.cc, *self.cc_flags, *self.flags,
                                  '-fno-diagnostics-show-caret', *options,
                                  '-S', source, '-o', asm, check=False)
            failures = []
            if result.returncode:
                failures.append(result.stdout.strip())
            else:
                warnings = re.findall(r'^.*\bwarning: (.*)$', result.stdout, re.M)
                if len(warnings) != len(expected):
                    failures.append('unexpected warning count: ' + repr(warnings))
                for option in expected:
                    pattern = r'(?<![\w.-])' + re.escape(option) + r'(?![\w.-])'
                    if sum(bool(re.search(pattern, warning)) for warning in warnings) != 1:
                        failures.append('expected one warning naming ' + option)
                assembly = asm.read_text()
                if name == 'ISA switches' and not re.search(r'\bvaddps\b', assembly):
                    failures.append('missing packed float addition')
                if not name.startswith('C++') and not re.search(r'^probe:', assembly, re.M):
                    failures.append('missing definition of probe')
                if forbidden and re.search(forbidden, assembly):
                    failures.append('unexpected assembly matching ' + forbidden)
                if name == 'C++ target versions' and not re.search(r'\$17\b', assembly):
                    failures.append('missing default version result')
                if name == 'CPU supports' and not re.search(
                        r'\b(?:movl\s+\$0,\s*%eax|xorl\s+%eax,\s*%eax)\b', assembly):
                    failures.append('expected CPU feature queries to return zero')
                try:
                    self.command(self.tool('as'), '--march=k1om', asm, '-o', obj)
                    self.command(sys.executable, ROOT / 'tools/knc_lint', asm, obj)
                except RuntimeError as error:
                    failures.append(str(error))
            self.result('t1 x64 build line ' + name, failures)

    def t1_graphite(self):
        # S15-15: the driver must not refuse -floop-nest-optimize, and graphite must transform the nest.
        source = self.source_dir / 's15-15/graphite-nest.c'
        asm = self.out / 'graphite-nest.s'
        result = self.command(self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot), '-O3', '-march=knc',
                              '-floop-nest-optimize', '-fopt-info-optimized', '-S', source, '-o', asm,
                              check=False, timeout=180)
        failures = []
        if result.returncode:
            failures.append('compile exited %d: %s' % (result.returncode, result.stdout[-300:].strip()))
        elif 'loop nest optimized' not in result.stdout:
            failures.append('no "loop nest optimized" in the opt-info: ' + result.stdout[-300:].strip())
        self.result('t1 graphite loop nest', failures)

    def t1_x87_precision(self):
        source = self.root / 'tests/t2/knc-x87-precision.c'
        for name, options, bits in [('default', [], 64), ('pc64', ['-mpc64'], 53)]:
            elf = self.out / ('x87-' + name + '.mic')
            label = 't1 x87 precision ' + name
            link = self.command(self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot),
                                '-O2', *options, '-DEXPECTED_BITS=' + str(bits), source,
                                '-o', elf, check=False)
            if link.returncode:
                self.result(label, [link.stdout.strip()])
                continue
            symbols = self.command(self.tool('nm'), '--defined-only', elf)
            has_ctor = re.search(r'\bt set_precision$', symbols, re.M) is not None
            failures = []
            if has_ctor != bool(options):
                failures.append(f'set_precision present={has_ctor}, expected={bool(options)}')
            self.result(label, failures)
            self.command(sys.executable, ROOT / 'tools/knc_lint', elf)

    def t1_lto_fp_contract(self):
        # S15-16: one source built as a -ffp-contract=off unit and a default unit,
        # LTO-linked to a relocatable object so the inliner can cross the files.
        source = self.source_dir / 's15-16/lto-fp-contract.c'
        base = [self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot), '-O2', '-march=knc', '-flto']
        strict, default, linked = (self.out / name for name in
                                   ('lto-strict.o', 'lto-default.o', 'lto-linked.o'))
        self.command(*base, '-ffp-contract=off', '-DSTRICT_UNIT', '-c', source, '-o', strict)
        self.command(*base, '-c', source, '-o', default)
        self.command(*base, '-nostdlib', '-r', '-flinker-output=nolto-rel',
                     strict, default, '-o', linked, timeout=180)
        self.command(sys.executable, ROOT / 'tools/knc_lint', linked)
        listing = self.command(self.tool('objdump'), '-d', '--no-show-raw-insn', linked)
        failures = []
        for name, contracted in (('strict_into_fp_caller', False),
                                 ('strict_into_plain_caller', False),
                                 ('default_into_caller', True)):
            body = re.search(r'^[0-9a-f]+ <' + name + r'>:\n(.*?)(?:\n\n|\Z)', listing, re.M | re.S)
            if body is None:
                failures.append(name + ' missing from the LTO object')
            elif bool(re.search(r'\bvfn?m(?:add|sub)\w*pd\b', body[1])) != contracted:
                failures.append(name + (' has no' if contracted else ' has an') + ' FMA')
        self.result('t1 lto fp-contract', failures)

    def t2(self):
        if self.run_selections('t2'):
            return
        if getattr(getattr(self, 'args', None), 'compiler', None) == 'gcc16':
            import scalar_abi
            scalar_abi.t2(self)
            import s15_05_checks
            s15_05_checks.t2(self)
            self.t2_autopar_runtime()
        elf, trace = self.t2_affine_link()
        self.t2_abi(elf, trace)
        if getattr(getattr(self, 'args', None), 'compiler', None) == 'gcc16':
            import affine_fortran
            affine_fortran.check_link(self, elf, trace)
        if getattr(getattr(self, 'args', None), 'compiler', None) == 'gcc16':
            self.say('T2 affine ABI cross-check: donor-built driver, GCC 16 loops')
            elf, trace = self.t2_affine_link(donor_driver=True)
            self.t2_abi(elf, trace)

    def t2_imci_intrinsics(self):
        native_dir = self.source_dir.with_name('t2')
        codegen = {path.name: path for path in self.source_dir.glob('knc-imci-*.c')}
        native = {path.name: path for path in native_dir.glob('knc-imci-*.c')}
        missing = [f'{name} is missing from {"T2" if name in codegen else "T1"}'
                   for name in sorted(codegen.keys() ^ native.keys())]
        if missing or not codegen:
            self.result('t2 IMCI source pairs', missing or ['no IMCI sources'])
            return

        for name, source in sorted(codegen.items()):
            elf = self.out / source.with_suffix('.mic').name
            self.command(self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot),
                         '-O2', '-march=knc', '-fno-tree-vectorize',
                         source, native[name], '-o', elf)
            self.command(sys.executable, ROOT / 'tools/knc_lint', elf)
            self.result('t2 IMCI link and lint ' + name, [])
            if not getattr(self.args, 'stage_to', None):
                result = self.command(sys.executable, ROOT / 'tools/card_run',
                                      '--threads', '1', elf, check=False, timeout=600,
                                      cwd=PROJECT)
                self.say(result.stdout.strip())
                self.result('t2 IMCI native ' + name,
                            [f'card_run exited {result.returncode}'] if result.returncode else [])

    def t2_autopar_first_fork(self):
        source = self.source_dir / 'knc-autopar-first-fork.c'
        driver = self.source_dir.with_name('t2') / source.name
        shared = Path(storage.shared_area(PROJECT))
        old = shared / 'gcc-knc-16.2.0-bd2f2d7d6f9/bin/k1om-mpss-linux-gcc.exe'
        gomp = self.gcc_build / 'k1om-mpss-linux/libgomp'
        search = [] if getattr(self.args, 'cc', None) else ['-B' + str(gomp) + '/', '-L' + str(gomp / '.libs')]
        flags = ['--sysroot=' + str(self.sysroot), '-O2', '-march=knc']
        compilers = {'current': [self.cc, *self.cc_flags]}
        cases = [('current', 'current', 'first-fork', ('measured', 'bounded', 'amortized', 'selector-cost'))]
        # On the red baseline both sides are already the pinned compiler/runtime.
        if not (Path(self.cc).exists() and old.exists() and Path(self.cc).samefile(old)):
            compilers['baseline'] = [old]
            cases.extend([('baseline', 'current', 'old-caller', ('abi', 'legacy-compute')),
                          ('current', 'baseline', 'new-caller', ('abi',))])

        objects, runtimes = {}, {}
        reference = self.out / 'serial-sum.o'
        self.command(*compilers['current'], *flags, '-DSERIAL_REFERENCE', '-c', source, '-o', reference)
        for version, cc in compilers.items():
            objects[version] = self.out / (version + '.o')
            self.command(*cc, *flags, '-ftree-parallelize-loops', '-mknc-adaptive-autopar',
                         '-c', source, '-o', objects[version])
            lib = (gomp / '.libs/libgomp.so.1' if version == 'current' and search else
                   Path(self.command(*cc, '-print-file-name=libgomp.so.1').strip()).absolute())
            self.command(sys.executable, ROOT / 'tools/knc_lint', lib)
            runtimes[version] = lib

        for caller, runtime, name, probes in cases:
            directory = Path('baseline-runtime') if runtime == 'baseline' else Path()
            elf = self.out / directory / (name + '.mic')
            elf.parent.mkdir(exist_ok=True)
            includes = Path(storage.gcc_tree(PROJECT)) / 'include'
            library = runtimes[runtime]
            self.command(*compilers[runtime], *(search if runtime == 'current' else []),
                         *flags, '-I' + str(includes), driver, objects[caller], reference, '-lm',
                         '-Wl,--wrap=__knc_GOMP_parallel', '-Wl,-rpath,$ORIGIN', '-o', elf)
            self.command(sys.executable, ROOT / 'tools/knc_lint', elf)
            self.result('t2 link and lint ' + name, [])
            if getattr(self.args, 'stage_to', None):
                destination = Path(getattr(self.args, 'stage_to')) / directory
                destination.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(library, destination / 'libgomp.so.1')
                continue
            for probe in probes:
                result = self.command(sys.executable, ROOT / 'tools/card_run', '--threads', '60',
                                      '--transfer', 'ssh', '--file', library, elf, probe,
                                      check=False, cwd=PROJECT, timeout=600)
                self.say(result.stdout.strip())
                self.result('t2 ' + name + ' ' + probe,
                            [f'card_run exited {result.returncode}'] if result.returncode else [])

    def t2_autopar_decline(self):
        source = self.source_dir.with_name('t2') / 'knc-autopar-decline.c'
        cc = [self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot), '-mphinix']
        adaptive = ['-ftree-parallelize-loops', '-mknc-adaptive-autopar']
        off = ['-fno-tree-parallelize-loops']
        objects = []
        for name, flags in [('serial', off), ('adaptive', adaptive)]:
            obj = self.out / (name + '.o')
            self.command(*cc, *flags, '-DKERNEL=' + name, '-c', source, '-o', obj)
            objects.append(obj)
        driver = self.out / 'driver.o'
        includes = Path(storage.gcc_tree(PROJECT)) / 'include'
        self.command(*cc, *off, '-I' + str(includes), '-c', source, '-o', driver)
        gomp = self.gcc_build / 'k1om-mpss-linux/libgomp'
        search = [] if getattr(self.args, 'cc', None) else ['-B' + str(gomp) + '/', '-L' + str(gomp / '.libs')]
        elf = self.out / 'autopar-decline.mic'
        self.command(*cc, *adaptive, *search, driver, *objects, '-Wl,--wrap=__knc_autopar_choose_v4',
                     '-Wl,--wrap=__knc_GOMP_parallel', '-Wl,-rpath,$ORIGIN', '-o', elf)
        self.command(sys.executable, ROOT / 'tools/knc_lint', elf)
        lib = (gomp / '.libs/libgomp.so.1' if search else
               Path(self.command(self.cc, '-print-file-name=libgomp.so.1').splitlines()[-1]))
        self.result('t2 link and lint autopar-decline', [])
        if getattr(self.args, 'stage_to', None):
            destination = Path(self.args.stage_to)
            destination.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(lib, destination / 'libgomp.so.1')
            return
        result = self.command(sys.executable, ROOT / 'tools/card_run', '--benchmark', '--threads', '240',
                              '--file', lib, elf, cwd=PROJECT, check=False, timeout=600)
        self.say(result.stdout.strip())
        self.result('t2 native autopar-decline', [f'card_run exited {result.returncode}'] if result.returncode else [])
    def t2_autopar_periodic(self):
        source = self.source_dir.with_name('t2') / 'knc-autopar-periodic.c'
        cc = [self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot), '-O2', '-march=knc']
        gomp = self.gcc_build / 'k1om-mpss-linux/libgomp'
        if getattr(self.args, "cc", None):
            library = Path(self.command(*cc, '-print-file-name=libgomp.so.1').strip()).absolute()
            search = []
        else:
            library = gomp / '.libs/libgomp.so.1'
            search = ['-B' + str(gomp) + '/', '-L' + str(library.parent)]
        obj, elf = self.out / 'periodic.o', self.out / 'periodic.mic'
        self.command(*cc, '-ftree-parallelize-loops', '-mknc-adaptive-autopar',
                     '-DPROBE_LOOP', '-c', source, '-o', obj)
        self.command(*cc, *search, source, obj, '-Wl,--wrap=__knc_GOMP_parallel',
                     '-Wl,-rpath,$ORIGIN', '-o', elf)
        self.command(sys.executable, ROOT / 'tools/knc_lint', library)
        self.command(sys.executable, ROOT / 'tools/knc_lint', elf)
        self.result('t2 periodic link and lint', [])
        if getattr(self.args, "stage_to", None):
            destination = Path(getattr(self.args, "stage_to"))
            destination.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(library, destination / library.name)
            return
        result = self.command(sys.executable, ROOT / 'tools/card_run', '--threads', '240',
                              '--transfer', 'ssh', '--file', library, elf,
                              check=False, cwd=PROJECT, timeout=600)
        self.say(result.stdout.strip())
        self.result('t2 periodic first fork',
                    [f'card_run exited {result.returncode}'] if result.returncode else [])

    def t2_autopar_runtime(self):
        source = self.source_dir / 'knc-autopar-runtime.c'
        cc = [self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot)]
        adaptive = ['-ftree-parallelize-loops', '-mknc-adaptive-autopar', '-mknc-phinix-region-report']
        loops, driver, elf = (self.out / name for name in ('adaptive.o', 'serial-driver.o', 'adaptive.mic'))
        self.command(*cc, '-O2', '-march=knc', '-fno-tree-vectorize', *adaptive, '-c', source, '-o', loops)
        self.command(*cc, '-O2', '-c', ROOT / 'tests/t2/knc-link-defaults.c', '-o', driver)
        search = []
        if not getattr(self.args, 'cc', None):
            gomp = self.gcc_build / 'k1om-mpss-linux/libgomp'
            search = ['-B' + str(gomp) + '/', '-L' + str(gomp / '.libs')]
        self.command(*cc, *search, *adaptive, driver, loops,
                     '-Wl,-rpath-link,' + str(self.sysroot / 'lib64'), '-o', elf)
        plain = self.out / 'plain-io.mic'
        self.command(*cc, *search, driver, '-o', plain)
        dynamic = self.command(self.tool('readelf'), '-Wd', plain, elf)
        needed = re.findall(r'\(NEEDED\)[^\n]*\[([^\]]+)\]', dynamic)
        self.say('Plain and adaptive-only I/O DT_NEEDED: ' + ', '.join(needed))
        self.result('t2 adaptive-only lazy linkage', [name for name in needed
                    if re.match(r'lib(?:gomp|pthread)\.so(?:\.|$)', name)])

        explicit = self.out / 'openmp.o'
        includes = ['-I' + str(gomp)] if search else []
        self.command(*cc, *includes, '-O2', '-fPIC', '-fopenmp', '-DTEST_EXPLICIT', '-c', source, '-o', explicit)
        # Let guard.ld find libgomp's transitive dependencies in the sysroot.
        self.command(*cc, *search, driver, explicit, loops, '-o', elf)
        needed = self.command(self.tool('readelf'), '-Wd', elf)
        self.result('t2 plain link of OpenMP and adaptive objects',
                    [] if re.search(r'\(NEEDED\).*\[libgomp\.so\.1\]', needed)
                    else ['missing libgomp.so.1'])
        cases = [(['-ftree-parallelize-loops=1'], [loops]),
                 (['-fno-tree-parallelize-loops'], [loops]),
                 (['-nodefaultlibs'], [loops]),
                 (['-nodefaultlibs', *adaptive[:2]], [loops]),
                 (['-nodefaultlibs', '-fopenmp'], [explicit, loops])]
        for flags, objects in cases:
            libs = ['-lgcc', '-ldl', '-lc'] if '-nodefaultlibs' in flags else []
            link = self.command(*cc, *search, *flags, driver, *objects, *libs, '-o', elf, check=False)
            self.result('t2 adaptive object with ' + ' '.join(flags),
                        [link.stdout.strip()] if link.returncode else [])

        shared = self.out / 'openmp.so'
        self.command(*cc, *search, '-fopenmp', '-shared', explicit, '-o', shared)
        exports = self.command(self.tool('readelf'), '-W', '--dyn-syms', shared)
        self.result('t2 OpenMP shared library keeps the runtime guard local',
                    ['__knc_check_libgomp is exported'] if '__knc_check_libgomp' in exports else [])

        provider = self.out / 'provider.c'
        symbols = re.findall(r'\bU ((?:GOMP|omp)_\w+)', self.command(self.tool('nm'), '-u', explicit))
        provider.write_text(''.join(f'void {symbol}(void) {{}}\n' for symbol in symbols))
        other = self.out / 'libgomp.so'
        self.command(*cc, '-shared', '-nostdlib', '-fPIC', provider, '-o', other)
        link = self.command(*cc, *search, driver, '-Wl,--no-as-needed', other, '-o', elf, check=False)
        self.result('t2 plain link with alternate GOMP_parallel provider',
                    [link.stdout.strip()] if link.returncode else [])
        link = self.command(*cc, '-L' + str(self.out), *search, '-fopenmp',
                            driver, explicit, '-o', elf, check=False)
        self.result('t2 explicit OpenMP rejects an old libgomp',
                    [] if link.returncode and 'the libgomp found first is older' in link.stdout
                    else ['missing old-libgomp rejection'])

    def t2_link_defaults(self):
        elf = self.out / 'knc-link-defaults.mic'
        # libgcc's all target installs its results into the GCC build dir.
        runtime = self.gcc_build / 'gcc'
        if getattr(self.args, 'cc', None):
            runtime = Path(self.command(self.cc, '-print-file-name=libgcc.a').strip()).parent
        linked = self.command(self.cc, *self.cc_flags,
                              '-v', '-Wl,--trace', ROOT / 'tests/t2/knc-link-defaults.c',
                              '-o', elf, check=False)
        trace = linked.stdout
        self.say(trace)
        failures = []
        if not re.search(r'^ [^\n]*\bas(?:\.exe)?\s+[^\n]*--march=k1om(?:\s|$)', trace, re.M):
            failures.append('verbose assembler command lacks --march=k1om')
        if not re.search(r'^ [^\n]*\s-m\s+elf_k1om(?:\s|$)', trace, re.M):
            failures.append('verbose linker command lacks -m elf_k1om')
        for name in ('crtbegin.o', 'crtend.o', 'libgcc.a'):
            if str(runtime / name) not in trace:
                failures.append('link did not use fork-built ' + name)
        if str(self.tc / 'cross/lib/gcc') in trace:
            failures.append('link used donor runtime path')
        if linked.returncode:
            failures.append('integer link exited ' + str(linked.returncode))
        self.result('t2 K1OM driver defaults and fork-built runtime', failures)
        if linked.returncode:
            return
        self.t2_abi(elf, trace, link_defaults=True)
        dynamic = self.command(self.tool('readelf'), '--dynamic', '--wide', elf)
        needed = re.findall(r'\(NEEDED\)[^\n]*\[([^\]]+)\]', dynamic)
        self.say('T2 DT_NEEDED: ' + ', '.join(needed))
        self.result('t2 integer main needs no libgcc_s or libatomic',
                    ['unexpected DT_NEEDED ' + name for name in needed
                     if re.match(r'lib(?:gcc_s|atomic)\.so(?:\.|$)', name)])

    def t2_affine_link(self, donor_driver=False):
        loops_obj = self.off_object or self.out / 'loops-off.o'
        if not self.off_object:
            self.command(self.cc, *self.cc_flags, *self.flags, '-ffp-contract=off', '-c', self.fixture / 'loops.c', '-o', loops_obj)
            self.off_object = loops_obj
        driver = self.out / 'driver.o'
        elf = self.out / 'm1_affine.mic'
        driver_cc = [self.tool('gcc')] if donor_driver else [self.cc, *self.cc_flags]
        objects = [loops_obj]
        driver_flags = []
        if getattr(getattr(self, 'args', None), 'compiler', None) == 'gcc16':
            import affine_fortran
            objects.append(affine_fortran.compile_object(self))
            driver_flags.append('-DKNC_WITH_FORTRAN')
        self.command(*driver_cc, *self.flags, *driver_flags, '-ffp-contract=off', '-c', self.fixture / 'driver.c', '-o', driver)
        trace = self.command(self.cc, *self.cc_flags, '--sysroot=' + str(self.sysroot), driver, *objects,
                             '-Wl,--trace', '-o', elf)
        return elf, trace

    def t2_abi(self, elf, trace, link_defaults=False):
        self.command(sys.executable, ROOT / 'tools/check_kbranch.py', elf)
        self.result('t2 ' + elf.name + ' mask branch targets', [])
        for library in ('libc.so.6', 'ld-linux-k1om.so.2'):
            paths = []
            for line in trace.splitlines():
                resolved = re.search(r'\(([^()]+)\)\s*$', line)
                path = resolved[1] if resolved else line.strip()
                if path.endswith('/' + library):
                    paths.append(path)
            try:
                for path in paths:
                    Path(path).resolve().relative_to(self.sysroot.resolve())
            except ValueError:
                raise RuntimeError('link trace outside shared sysroot for ' + library + ': ' + repr(paths))
            if not paths:
                raise RuntimeError('link trace outside shared sysroot or missing ' + library + ': ' + repr(paths))
            self.say('T2 link trace: ' + '; '.join(paths))
        self.result('t2 ELF machine and interpreter', scan_elf(elf.read_bytes()))
        symbols = self.command(self.tool('readelf'), '--dyn-syms', '--wide', elf)
        required = versioned_symbols(symbols, True)
        symbol_versions = dict(re.findall(r'\b(\S+@\S+)\s+\((\d+)\)\s*$', symbols, re.M))
        # Resolve version requirements against each named library in the card sysroot,
        # never against host libraries or just a numeric maximum GLIBC version.
        versions = self.command(self.tool('readelf'), '--version-info', '--wide', elf)
        failures = [] if required else ['no versioned symbol requirements found']
        if link_defaults:
            for symbol in sorted(required):
                version = symbol.split('@', 1)[1]
                if version.startswith('GLIBC_'):
                    numbers = version[6:].split('.')
                    if not all(part.isdigit() for part in numbers) or tuple(map(int, numbers)) > (2, 21):
                        failures.append('symbol version exceeds glibc 2.21: ' + symbol)
        for library, section in re.findall(r'File:\s+(\S+)(.*?)(?=\n\s*0x[0-9a-f]+:\s+Version:|\Z)', versions, re.S):
            # libc and libm can both name GLIBC_2.14; the ELF version index
            # identifies which library must provide each imported symbol.
            indices = set(re.findall(r'Name:\s+\S+\s+Flags:[^\n]*Version:\s+(\d+)', section))
            needed = {symbol for symbol in required if symbol_versions.get(symbol) in indices}
            provider = next((self.sysroot / d / library for d in ('lib64', 'usr/lib64')
                             if (self.sysroot / d / library).is_file()), None)
            if provider is None:
                failures.append('missing card sysroot library ' + library)
            else:
                exports = versioned_symbols(self.command(self.tool('readelf'), '--dyn-syms', '--wide', provider), False)
                failures.extend(library + ' lacks ' + symbol for symbol in sorted(needed - exports))
            required -= needed
        failures.extend('unresolved version requirement ' + symbol for symbol in sorted(required))
        self.result('t2 symbol versions against card sysroot', failures)

    def run(self):
        with self._output:
            status = self._run()
            if not status and getattr(self.args, 'stage_to', None):
                self.stage_card_inputs(Path(self.args.stage_to))
            return status

    def stage_card_inputs(self, destination):
        """Explicit lead-only export before the temporary run is cleaned up."""
        if destination.resolve() == self.out.resolve() or self.out.resolve() in destination.resolve().parents:
            raise ValueError('card staging destination must survive run cleanup')
        binaries = sorted(self.out.rglob('*.mic'))
        if not binaries:
            raise RuntimeError('no card binaries produced by this run')
        for source in binaries:
            target = destination / source.relative_to(self.out)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            self.say('Lead card input: ' + str(target))

    def _run(self):
        start = time.monotonic()
        self.say('Compiler: ' + self.command(self.cc, *self.cc_flags, '--version').splitlines()[0])
        for program in ('ld', 'as'):
            self.say('Compiler ' + program + ': ' + self.command(self.cc, *self.cc_flags, '-print-prog-name=' + program).strip())
        self.say('Flags: -O2 -ftree-vectorize -ffp-contract=off / fast; separate driver translation unit')
        self.say('T2 ABI reference: ' + str(self.sysroot))
        if self.args.compiler == 'donor':
            self.say('Development files: crt1.o, crti.o, crtn.o, libc.so, libc_nonshared.a from PhiWeather/.tools/knc-bootstrap/sysroot/usr/lib64; origin differs from card runtime. Runtime libraries and loader retained from card; T3 on card is the final proof.')
        for tier in self.args.tiers:
            try:
                getattr(self, tier)()
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                self.result(tier + ' infrastructure', [str(error)])
        self.say('Elapsed: %.2f seconds' % (time.monotonic() - start))
        if self.args.record:
            path = Path(self.args.record)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('\n'.join(self.lines) + '\n')
        return int(self.failed)


def directive_scope(spec, count):
    """The options lines (1-based) a NAME@1,3 directive applies to; a bad scope is an error, not a skip."""
    if not re.fullmatch(r'[1-9][0-9]*(,[1-9][0-9]*)*', spec):
        raise RuntimeError('malformed directive scope @' + spec)
    lines = [int(n) for n in spec.split(',')]
    if max(lines) > count:
        raise RuntimeError('directive scope @%s is beyond the %d options lines' % (spec, count))
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tiers', nargs='*', metavar='{t0,t1,t2}')
    parser.add_argument('--compiler', choices=('donor', 'gcc16'), default='donor')
    parser.add_argument('--cc', help='override compiler path')
    for name, (help_text, handlers) in SELECTIONS.items():
        parser.add_argument('--' + name.replace('_', '-'), action='store_true', help=help_text)
    parser.add_argument('--varargs-case', action='append', default=[],
                        choices=[tag + '-' + role + '-' + level
                                 for tag in ('donor', 'gcc16')
                                 for role in ('caller', 'callee') for level in ('O0', 'O2')],
                        help='limit varargs T1 to TAG-ROLE-O0 or TAG-ROLE-O2')
    parser.add_argument('--record', help='small baseline result file')
    parser.add_argument('--stage-to', help='lead only: copy successful run card binaries to this ticket card folder')
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if any(tier not in ('t0', 't1', 't2') for tier in args.tiers):
        parser.error('tiers must be t0, t1 or t2')
    if not args.tiers:
        if not args.option_compat:
            parser.error('specify at least one tier')
        args.tiers = ['t1']
    if args.option_compat:
        args.compiler = 'gcc16'
    if os.name == 'nt' and 't0' in args.tiers and (ROOT / 'tests/tools/test_card_sidecar_attach.py').exists():
        # card_sidecar_attach refuses Cygwin Python (msvcrt queue lock), so T0 runs its test here,
        # under the Windows Python, before the Cygwin re-exec (S16-227; it skips itself under Cygwin).
        label = 'tests/tools/test_card_sidecar_attach.py (Windows Python)'
        done = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests/tools',
                               '-p', 'test_card_sidecar_attach.py'], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors='replace', timeout=600)
        tail = ' '.join(done.stdout.strip().splitlines()[-3:])
        print(('PASS t0 %s: %s' if done.returncode == 0 else 'FAIL t0 %s: %s') % (label, tail), flush=True)
        if done.returncode:
            print(done.stdout[-2500:])
            return 1
    if os.name == 'nt':
        # Cygwin git emits POSIX paths; GCC/ld also need a POSIX sysroot.
        # Keep the complete run (including run.py and regressions) in that runtime.
        manifest = json.loads((ROOT / 'toolchain/manifest.json').read_text())
        tc = PROJECT / manifest['root']
        env = os.environ.copy()
        env['PATH'] = os.pathsep.join(str(tc / p) for p in ('cross/bin', 'cygwin/bin')) + os.pathsep + env.get('PATH', '')
        script = subprocess.check_output([str(tc / 'cygwin/bin/cygpath.exe'), '-u',
                                          str(Path(__file__).resolve())], env=env, text=True).strip()
        arguments = list(sys.argv[1:])
        for flag in ('--cc', '--record', '--stage-to'):
            if flag in arguments:
                index = arguments.index(flag) + 1
                arguments[index] = subprocess.check_output(
                    [str(tc / 'cygwin/bin/cygpath.exe'), '-u', arguments[index]], env=env, text=True).strip()
        return subprocess.call([str(tc / 'cygwin/bin/python3.12.exe'), script, *arguments], env=env)
    if args.worker:
        return Runner(args).run()
    command = [sys.executable, str(ROOT / 'tools/run.py'), '--name',
               'check-' + args.compiler + '-' + '-'.join(args.tiers)]
    # External compiler and sysroot changes are not tracked by project inputs.
    if args.tiers == ['t0']:
        command += ['--inputs', 'tools', 'tests/acceptance', 'tests/regress', 'tests/tools', 'toolchain']
    command += ['--', sys.executable, str(Path(__file__).resolve()), *sys.argv[1:], '--worker']
    return subprocess.call(command)


if __name__ == '__main__':
    raise SystemExit(main())
