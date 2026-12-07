"""Check that both class-A MG workers still have a packed stencil update."""

import argparse
from pathlib import Path
import re
import subprocess
import sys


def packed_update(body):
    # A k1om scalar tail can also use *pd with a single active mask bit.
    # Require full-width arithmetic on a repeated path in the worker.
    instructions = {}
    for address, opcode, operands in re.findall(
        r"^[ \t]*([0-9a-f]+):[ \t]+(\w+)[ \t]*([^\n]*)$", body, re.MULTILINE
    ):
        pc = int(address, 16)
        instructions[pc] = (opcode, operands)
        if opcode not in ("jne", "jb", "jl", "ja", "jg", "jnz"):
            continue
        target = re.match(r"([0-9a-f]+)\s+<", operands)
        if not target:
            continue
        start = int(target[1], 16)
        loop = [(op, args) for at, (op, args) in instructions.items() if start <= at < pc]
        # Exclude outer backedges enclosing another loop.
        if any(op.startswith("j") for op, _ in loop):
            continue
        packed = {op for op, args in loop if "%zmm" in args and "{%k" not in args}
        if "vaddpd" in packed and any(
            op == "vmulpd" or re.fullmatch(r"vf(n?m(add|sub))\d+pd", op) for op in packed
        ):
            return f"0x{start:x}..0x{pc:x} ({', '.join(sorted(packed))})"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--objdump", default="k1om-mpss-linux-objdump")
    args = parser.parse_args()
    listing = subprocess.check_output(
        [args.objdump, "-d", "--no-show-raw-insn", args.binary], text=True
    )
    parts = re.split(r"(?m)^[0-9a-f]+ <([^>]+)>:\s*\n", listing)
    functions = dict(zip(parts[1::2], parts[2::2]))
    failures = []
    for name in ("resid_", "psinv_"):
        if name not in functions:
            failures.append(f"{name} missing from input binary")
            continue
        # Explicit OpenMP and tree-parloops name their outlined workers differently.
        prefixes = (name + "._omp_fn.", name.removesuffix("_") + "._loopfn.")
        workers = [body for symbol, body in functions.items() if symbol.startswith(prefixes)]
        if not workers:
            failures.append(f"{name} has no outlined OpenMP worker")
            continue
        if not re.search(r"\bcallq?\s+[^\n]*<GOMP_parallel(?:@plt)?>", functions[name]):
            failures.append(f"{name} has no OpenMP parallel dispatch")
        updates = list(filter(None, map(packed_update, workers)))
        if not updates:
            failures.append(f"{name} worker has no packed double-precision stencil loop")
        else:
            print(name, *updates)
    for failure in failures:
        print(failure, file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
