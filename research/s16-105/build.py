"""Run from the worktree root with Cygwin python3.12; append host for the host oracle."""
from pathlib import Path
import subprocess
import sys

here = Path("research/s16-105")
tmp = Path(".scratch")
tmp.mkdir(exist_ok=True)
host = sys.argv[1:] == ["host"]
shared = Path("../_shared")
sdk = shared / "gcc-knc-16.2.0-5/bin"
cc = "gcc" if host else str(sdk / "k1om-mpss-linux-gcc.exe")
flags = ["-O3", "-std=gnu11", "-ffp-contract=off"]
if host:
    flags += ["-DHOST"]
else:
    flags += ["-march=knc", "--sysroot=" + str(shared / "toolchain/sysroot")]
    print((sdk.parent / "VERSION").read_text().strip(), flush=True)
scalar, normal, assembly, table = [], [], [], []
for typ, size, x87, suf in [("float", 4, "s", "s"), ("double", 8, "l", "d")]:
    full = 64 // size
    for width in [1, 2, 4, 8, 16]:
        base = suf + str(width)
        for arm in ["gcc", "auto", "scheduled", "mask", "plain", "pack_in", "extract", "compact", "join"]:
            if host and arm != "gcc" or arm == "join" and width != full:
                continue
            name = arm + "_" + base
            sig = f"void {name}(void *dest,const void *src,const void *delta,int rounds)"
            table.append((sig, name, size, width, arm))
            if arm in ("gcc","auto"):
                body = [sig + "{", f"{typ} *out=dest; const {typ} *in=src;",
                        f"{typ} inc=*(const {typ}*)delta;"]
                body += [f"{typ} a{i}=in[{i}];" for i in range(width)]
                body += ["while(rounds--) {"] + [f"a{i}+=inc;" for i in range(width)] + ["}"]
                body += [f"out[{i}]=a{i};" for i in range(width)] + ["}"]
                (scalar if arm=="gcc" else normal).extend(body)
                continue
            lines = [".p2align 4", ".globl " + name, ".type " + name + ",@function", name + ":"]
            if arm == "scheduled":
                # Seven independent outputs plus the increment fit the x87 stack.
                for start in range(0, width, 7):
                    ids = list(range(start, min(width, start + 7)))
                    label = f".L{name}_{start}"
                    lines += [f"fld{x87} {i*size}(%rsi)" for i in ids]
                    lines += [f"fld{x87} (%rdx)", "mov %ecx,%eax", label + ":"]
                    lines += [f"fadd %st,%st({j+1})" for j in range(len(ids))]
                    lines += ["dec %eax", "jnz " + label, "fstp %st(0)"]
                    lines += [f"fstp{x87} {i*size}(%rdi)" for i in reversed(ids)]
            else:
                staged_in = arm in ("compact", "pack_in")
                staged_out = arm in ("compact", "extract")
                if staged_in or staged_out:
                    lines += ["push %rbp", "mov %rsp,%rbp", "and $-64,%rsp", "sub $128,%rsp",
                              "mov %rdi,%r10"]
                if staged_in:
                    lines += ["vpxord %zmm0,%zmm0,%zmm0","vmovdqa32 %zmm0,(%rsp)"]
                    for offset in range(0,width*size,8):
                        reg = "%eax" if width*size-offset==4 else "%rax"
                        lines += [f"mov {offset}(%rsi),{reg}", f"mov {reg},{offset}(%rsp)"]
                    lines += ["mov %rsp,%rsi"]
                if staged_out:
                    lines += ["mov %rsp,%rdi"]
                lines += [f"vbroadcasts{suf} (%rdx),%zmm2"]
                mask = "{%k1}" if arm == "mask" else ""
                if mask or arm == "join":
                    bits = min(width, full) if mask else full // 2
                    lines += ["mov $%d,%%eax" % ((1<<bits)-1), "kmov %eax,%k1"]
                packs = (width + full - 1) // full
                for i in range(packs):
                    op = f"vbroadcasts{suf}" if width == 1 and arm == "plain" else f"vmovap{suf}"
                    lines += [f"{op} {64*i}(%rsi),%zmm{i}"]
                label = ".L" + name
                if arm == "join":
                    lines += ["knot %k1,%k2", f"vmovap{suf} %zmm0,%zmm3",
                              "dec %ecx", "jz " + label + "_last"]
                lines += [label + ":"]
                for i in range(packs):
                    if arm == "join":
                        lines += [f"vaddp{suf} %zmm2,%zmm0,%zmm0{{%k1}}",
                                  f"vaddp{suf} %zmm2,%zmm3,%zmm3{{%k2}}"]
                    else:
                        lines += [f"vaddp{suf} %zmm2,%zmm{i},%zmm{i}{mask}"]
                lines += ["dec %ecx", "jnz " + label]
                if arm == "join":
                    lines += [f"vmovap{suf} %zmm3,%zmm0{{%k2}}",label+"_last:",
                              f"vaddp{suf} %zmm2,%zmm0,%zmm0"]
                for i in range(packs):
                    lines += [f"vmovap{suf} %zmm{i},{64*i}(%rdi){mask}"]
                if staged_out:
                    for offset in range(0,width*size,8):
                        reg = "%eax" if width*size-offset==4 else "%rax"
                        lines += [f"mov {offset}(%rsp),{reg}", f"mov {reg},{offset}(%r10)"]
                if staged_in or staged_out:
                    lines += ["leave"]
            assembly.extend(lines + ["ret", f".size {name},.-{name}"])
# Four 27-slot CSR rows. Keep the ordered accumulator in zmm0 across
# iterations and include all scalar gathers and packing stores.
assembly += [".globl dot_four",".type dot_four,@function","dot_four:",
             "push %rbp","mov %rsp,%rbp","and $-64,%rsp","sub $128,%rsp",
             "vpxord %zmm0,%zmm0,%zmm0","vmovapd %zmm0,(%rsp)",
             "vmovapd %zmm0,64(%rsp)",".Ldot_four:"]
for lane in range(4):
    assembly += [f"movslq {108*lane}(%rcx),%rax","mov (%rsi,%rax,8),%r9",
                 f"mov %r9,{8*lane}(%rsp)",f"mov {216*lane}(%rdx),%rax",
                 f"mov %rax,{64+8*lane}(%rsp)"]
assembly += ["vmovapd (%rsp),%zmm1","vmulpd 64(%rsp),%zmm1,%zmm1",
             "vaddpd %zmm1,%zmm0,%zmm0","add $4,%rcx","add $8,%rdx","dec %r8d",
             "jnz .Ldot_four","vmovapd %zmm0,(%rsp)"]
for lane in range(4):
    assembly += [f"mov {8*lane}(%rsp),%rax",f"mov %rax,{8*lane}(%rdi)"]
assembly += ["leave","ret",".size dot_four,.-dot_four"]
(tmp / "scalar.c").write_text("\n".join(scalar) + "\n")
(tmp / "auto.c").write_text("\n".join(normal) + "\n")
(tmp / "micro.s").write_text(".text\n" + "\n".join(assembly) + "\n")
(tmp / "entries.h").write_text("\n".join(sig+";" for sig,*_ in table) +
    "\nstatic const struct entry entries[]={\n" + "".join(
        f'{{"{arm}",{s},{w},{name}}},\n' for _, name,s,w,arm in table) + "};\n")

def run(*args):
    subprocess.run([cc, *flags, *map(str,args)], check=True)

run("-fno-tree-vectorize", "-S", tmp/"scalar.c", "-o", tmp/"scalar.s")
sources = [tmp/"scalar.s"]
if not host:
    run("-S", tmp/"auto.c", "-o", tmp/"auto.s")
    sources += [tmp/"auto.s",tmp/"micro.s"]
run("-S", here/"region.c", "-o", tmp/"region.s")
out = tmp/"host.exe" if host else shared/"S16-105/virtual"
run("-I.scratch", here/"driver.c", tmp/"region.s", *sources, "-pthread", "-o", out)
if host:
    subprocess.run([str(out), "check"], check=True)

