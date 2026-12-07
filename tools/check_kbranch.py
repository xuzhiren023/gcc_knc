#!/usr/bin/env python3
"""Audit K1OM mask-branch targets. Exit 0 for clean, 1 for findings, 2 for errors.

From a checkout, run `python3 tools/check_kbranch.py BINARY [...]` in Cygwin.
In Git Bash use `MSYS2_ARG_CONV_EXCL='*' python tools/check_kbranch.py BINARY [...]`.
Either Windows Python or the toolchain's cygwin/bin/python3.12.exe can run it.
Relative, drive-letter, /c/... and /cygdrive/c/... paths work.
KNC_TOOLCHAIN selects a toolchain with cross/bin and cygwin/bin. The default
is the checkout's toolchain/manifest.json. A standalone copy also works with
k1om-mpss-linux-objdump and its runtime libraries on PATH.

The JSON report counts decoded jk* branches and zero/nonzero branches directly
after a same-mask kortest. It skips unresolved relocations.
A site is a branch to its own end or a nonzero branch that misses an identifiable
gather/scatter retry target. Stripped images can lack the information needed
to verify other symbolic targets. Reported sites include section and address.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryFile

INSTRUCTION = re.compile(rb'^\s*([0-9a-f]+):\t([0-9a-f ]+)\t\s*(\S+)\s*([^\t\r\n]*)')
SYMBOL = re.compile(rb'^([0-9a-f]+) <(.*)>:$')
MASK = re.compile(rb'%k[0-7]\b')
RETRY_LABEL = re.compile(rb'\.Lknc_(?:gather|scatter)\d+$')
MEMORY = re.compile(rb'v(?:p)?(?:gather|scatter)')
RELOCATION = re.compile(rb'\t([0-9a-f]+):\s+R_\w+')
FUNCTION_SYMBOL = re.compile(rb'^([0-9a-f]+)\s+.*?\bF\s+(\S+)\s+([0-9a-f]+)\s+(.+)$')


def decoded(line):
    match = INSTRUCTION.match(line)
    if match is None:
        raise ValueError(f'unreadable instruction: {line!r}')
    address, raw, op, args = match.groups()
    return int(address, 16), bytes.fromhex(raw.decode()), op, args


def check_branch(row, line, previous, retry_label, section, function, member, mask_test=None):
    address, data, op, args = decoded(line)
    test_address = address
    mask = MASK.findall(args)
    if mask_test is not None:
        test_address, test_data, test_op, test_args = decoded(mask_test)
        masks = MASK.findall(test_args)
        if (op not in (b'je', b'jne', b'jz', b'jnz') or test_op != b'kortest'
                or test_address + len(test_data) != address
                or len(masks) != 2 or masks[0] != masks[1]):
            return
        mask = masks[:1]
        row['kortest_branches'] += 1
    elif not op.startswith(b'jk'):
        return
    row['branches'] += 1
    end = address + len(data)
    # -w puts static relocations after the operands. Only a relocation
    # belonging to this branch can make its disassembled target provisional.
    if any(address <= int(m[1], 16) < end for m in RELOCATION.finditer(line)):
        row['relocated'] += 1
        return
    operand = re.match(rb'(?:0x)?([0-9a-f]+)\b', args)
    if not operand:
        raise ValueError(f'unreadable mask target: {line!r}')
    target = int(operand[1], 16)
    expected = None
    if previous and op in (b'jknzd', b'jne', b'jnz'):
        prior_address, prior_data, prior_op, prior_args = decoded(previous)
        if (prior_address + len(prior_data) == test_address and MEMORY.match(prior_op)
                and mask and mask == MASK.findall(prior_args)):
            expected = prior_address
        elif retry_label is not None:
            expected = retry_label
    if expected is not None:
        row['retries'] += 1
    if target == end or (expected is not None and target != expected):
        row['sites'].append({
            'member': member, 'objdump_symbol': function, 'function': None, 'section': section,
            'address': hex(address), 'target': hex(target),
            'expected': hex(expected) if expected is not None else None,
            'encoding': data.hex(' '), 'op': op.decode(),
        })


def scan(paths, objdump='k1om-mpss-linux-objdump', env=None):
    """Read GNU objdump output as a stream, including member and section headers."""
    paths = list(map(str, paths))
    results = {p: dict(branches=0, kortest_branches=0, relocated=0, retries=0, sites=[], formats=0)
               for p in paths}
    archive = None
    path = None
    section = member = function = ''
    retry_label = None
    previous = b''
    before_test = b''
    target_format = False
    with TemporaryFile() as errors, subprocess.Popen(
        [objdump, '-drw', '--', *paths], env=env, stdout=subprocess.PIPE, stderr=errors
    ) as proc:
        for line in proc.stdout:
            if line.startswith(b'In archive '):
                archive = os.fsdecode(line[11:].rstrip()[:-1])
            elif b'file format ' in line and b': ' in line:
                name, fmt = line.rstrip().rsplit(b': ', 1)
                name = os.fsdecode(name)
                if name in results:
                    path, archive, member = name, None, ''
                else:
                    path, member = archive, name
                if path not in results:
                    raise ValueError(f'unexpected object or archive member {name}')
                target_format = fmt.strip() == b'file format elf64-k1om'
                if target_format:
                    results[path]['formats'] += 1
                previous = b''
                retry_label = None
                function = section = ''
            elif not target_format:
                continue
            elif line.startswith(b'Disassembly of section '):
                section = os.fsdecode(line.rstrip()[23:-1])
                function = ''
                previous = b''
                retry_label = None
            elif line.rstrip().endswith(b'>:'):
                match = SYMBOL.match(line.rstrip())
                if match:
                    name = match[2]
                    retry_label = int(match[1], 16) if RETRY_LABEL.fullmatch(name) else None
                    if not name.startswith(b'.L'):
                        function = os.fsdecode(name)
                        previous = b''
            elif b':\t' in line:
                if b'\tjk' in line:
                    check_branch(results[path], line, previous, retry_label, section, function, member)
                    retry_label = None
                elif b'\tkortest' in line:
                    before_test = previous
                elif b'\tj' in line and b'\tkortest' in previous:
                    check_branch(results[path], line, before_test, retry_label, section, function,
                                 member, mask_test=previous)
                    retry_label = None
                elif retry_label is not None and re.search(rb'\t(?:j\w+|ret\w*|call\w*)\s', line):
                    retry_label = None
                previous = line
        proc.wait()
        errors.seek(0)
        diagnostic = errors.read().decode(errors='replace').strip()
    if proc.returncode or diagnostic:
        raise RuntimeError(diagnostic or f'objdump exit {proc.returncode}')
    for p in paths:
        if not results[p]['formats']:
            with Path(p).open('rb') as f:
                empty_archive = f.read(9) == b'!<arch>\n'
            if not empty_archive:
                raise RuntimeError(f'no K1OM object headers for {p}')
        if results[p]['sites']:
            identify_functions(p, results[p]['sites'], objdump, env)
    return results


def identify_functions(path, sites, objdump, env):
    """A disassembly label can be a distant export in a stripped ELF."""
    wanted = {}
    for site in sites:
        wanted.setdefault((site['member'], site['section']), []).append(site)
    output = subprocess.check_output([objdump, '-tw', '--', path], env=env)
    member = ''
    for line in output.splitlines():
        if b': ' in line and b'file format ' in line:
            name = os.fsdecode(line.rsplit(b': ', 1)[0])
            member = '' if name == path else name
            continue
        match = FUNCTION_SYMBOL.match(line)
        if match:
            start, section, length, name = match.groups()
            low = int(start, 16)
            high = low + int(length, 16)
            for site in wanted.get((member, os.fsdecode(section)), ()):
                if low <= int(site['address'], 16) < high:
                    site['function'] = os.fsdecode(name)


def tool_path(name):
    """Use one spelling of drive paths for Python and Cygwin objdump."""
    if os.name == 'nt' or sys.platform == 'cygwin':
        drive = re.match(r'^/(?:cygdrive/)?([A-Za-z])(?:/(.*)|$)', name)
        if drive:
            prefix = drive[1] + ':' if os.name == 'nt' else '/cygdrive/' + drive[1].lower()
            return prefix + '/' + (drive[2] or '')
        return name.replace('\\', '/')
    return name


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('binary', nargs='+', help='ELF object, executable, shared library or archive')
    names = parser.parse_args().binary
    checkout = Path(__file__).resolve().parents[1]
    manifest = checkout / 'toolchain/manifest.json'
    toolchain = os.environ.get('KNC_TOOLCHAIN')
    if toolchain:
        root = Path(tool_path(toolchain))
    elif manifest.is_file():
        project = checkout.parent.parent if checkout.parent.name == '.work' else checkout
        root = project / json.loads(manifest.read_text())['root']
    else:
        root = None
    env = dict(os.environ, LC_ALL='C')
    objdump = 'k1om-mpss-linux-objdump'
    if root is not None:
        bindir = root / 'cross/bin'
        env['PATH'] = os.pathsep.join((str(bindir), str(root / 'cygwin/bin'), env.get('PATH', '')))
        objdump = str(bindir / objdump)
        if os.name == 'nt' or sys.platform == 'cygwin':
            objdump += '.exe'
    paths = [tool_path(name) for name in names]
    rows = scan(dict.fromkeys(paths), objdump, env)
    result = {name: rows[path] for name, path in zip(names, paths)}
    print(json.dumps(result, indent=2))
    return int(any(r['sites'] for r in result.values()))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError) as e:
        print(e, file=sys.stderr)
        sys.exit(2)
