"""Verify GCC's KNC mask-branch targets across the MPSS GAS fragment boundary."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def compile_fixture(driver, filename, *options):
    source = Path(__file__).with_name(filename)
    return subprocess.check_output([*driver, '-S', '-march=knc', *options, source, '-o', '-'],
                                   text=True)


def check_target(assembler, objdump, obj, padding, body, label, opcode):
    # GAS allocates these literals immediately. A deferred .fill changes the trigger.
    words, tail = divmod(padding, 4)
    source = f'.dcb.s {words}, 0\n' + '.byte 0x90\n' * tail + body + '\nnop\n'
    subprocess.run([assembler, '-march=k1om', '-L', '-o', obj, '-'],
                   input=source, text=True, check=True)
    listing = subprocess.check_output([objdump, '-dw', '--no-show-raw-insn',
                                       f'--start-address={padding}', obj], text=True)
    symbol = re.search(r'^([0-9a-f]+) <' + re.escape(label) + r'>:', listing, re.M)
    branch = re.search(r'^\s*([0-9a-f]+):\s+' + opcode + r'\s+([0-9a-f]+)\b', listing, re.M)
    if not symbol or not branch:
        raise SystemExit(f'FAIL at padding {padding}: missing {label} or {opcode} in object')
    if int(symbol[1], 16) != int(branch[2], 16):
        raise SystemExit(f'FAIL at padding {padding}: branch at {branch[1]} targets '
                         f'{branch[2]}, expected {label} at {symbol[1]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assembler')
    parser.add_argument('objdump')
    parser.add_argument('driver', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    scatter = compile_fixture(args.driver, 'knc-scatter8-f64.c', '-O3',
                              '-fvect-cost-model=unlimited', '-fno-unroll-loops')
    retry = re.search(r'^[ \t]*(?P<label>\.Lknc_scatter\d+):\n[ \t]*vscatterdpd[^\n]*'
                      r'\{(?P<mask>%k[1-7])\}[ \t]*\n[ \t]*'
                      r'(?:kortest[ \t]+(?P=mask),[ \t]*(?P=mask)\n[ \t]*'
                      r'jn(?:e|z)[ \t]+(?P=label)|'
                      r'jknzd[ \t]+(?P=label),[ \t]*(?P=mask))$', scatter, re.M)
    if not retry:
        raise SystemExit('FAIL: no vscatterdpd retry with the consumed mask and its own label')
    legacy = 'jknzd' in retry[0]
    pads = [3925, *[p for p in range(3912, 3945) if p != 3925]]
    with TemporaryDirectory() as directory:
        obj = Path(directory) / 'branch.o'
        for pad in pads:
            check_target(args.assembler, args.objdump, obj, pad, retry[0],
                         retry['label'], 'jknzd' if legacy else 'jne')
        if legacy:
            raise SystemExit('FAIL: GCC still uses the affected jknzd encoding')

        guards = compile_fixture(args.driver, 'knc-mask-cond-O2.c', '-O2', '-ftree-vectorize',
                                 '-fno-schedule-insns', '-fno-schedule-insns2')
        guard = re.search(r'^[ \t]*kortest[ \t]+(?P<mask>%k[0-7]),[ \t]*(?P=mask)\n'
                          r'[ \t]*j[ez][ \t]+(?P<label>\.L\d+)$',
                          guards, re.M)
        if not guard:
            raise SystemExit('FAIL: no GCC kortest and mask-empty guard')
        for distance in (1, 160):
            body = guard[0] + f'\n.fill {distance}, 1, 0x90\n' + guard['label'] + ':'
            for pad in pads:
                check_target(args.assembler, args.objdump, obj, pad, body, guard['label'], 'je')
    print(f'PASS: GCC scatter retry and short/near forward guards at {len(pads)} padding offsets')


if __name__ == '__main__':
    main()
