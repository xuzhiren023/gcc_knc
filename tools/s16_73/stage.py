"""Stage the hand prototype or check compiler parallelization of unchanged HPCG."""
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHARED = ROOT.parent / "_shared"
SRC = SHARED / "corpus-build/sources/hpcg-3.1/src"
FROZEN = SHARED / "gcc-knc-16.2.0-s16base"
SCRATCH = ROOT / ".scratch"
PATCHED = SCRATCH / "hpcg-src"
STAGE = SHARED / "S16-73"


def replace(path, before, after):
    content = path.read_text()
    if content.count(before) != 1:
        raise ValueError(f"Expected one matching insertion point in {path.name}: {before}")
    path.write_text(content.replace(before, after))


def prepare():
    PATCHED.mkdir(exist_ok=True)
    for name in ("SparseMatrix.hpp", "SetupHalo_ref.cpp", "GenerateProblem_ref.cpp"):
        shutil.copyfile(SRC / name, PATCHED / name)
    header = PATCHED / "SparseMatrix.hpp"
    replace(header, "struct SparseMatrix_STRUCT {",
            '#include "proof.hpp"\nstruct SparseMatrix_STRUCT {')
    replace(header, "};\ntypedef struct SparseMatrix_STRUCT",
            "  mutable spmv::Proof spmv_proof;\n};\ntypedef struct SparseMatrix_STRUCT")
    replace(header, "  A.title = 0;", "  A.spmv_proof = {};\n  A.title = 0;")
    replace(header, "inline void DeleteMatrix(SparseMatrix & A) {",
            "inline void DeleteMatrix(SparseMatrix & A) {\n  A.spmv_proof = {};")
    gen = PATCHED / "GenerateProblem_ref.cpp"
    replace(gen, '#include "GenerateProblem_ref.hpp"',
            '#include "GenerateProblem_ref.hpp"\n#include "guard.hpp"')
    replace(gen, "  A.matrixDiagonal = matrixDiagonal;",
            "  A.matrixDiagonal = matrixDiagonal;\n#ifdef GUARDED_SPMV\n"
            "  spmv::generated(A);\n#endif")
    halo = PATCHED / "SetupHalo_ref.cpp"
    replace(halo, '#include "SetupHalo_ref.hpp"',
            '#include "SetupHalo_ref.hpp"\n#include "guard.hpp"\n#include "measure.hpp"')
    replace(halo, "  // Extract Matrix pieces", """  const long long start = spmv_now_ns();
#ifdef GUARDED_SPMV
  spmv::Proof &proof = A.spmv_proof;
  proof.ready = false;
  proof.index_rows = proof.value_rows = {};
  bool valid = spmv::same_storage(A);
#endif
  // Extract Matrix pieces""")
    original = "    for (int j=0; j<cur_nnz; j++) mtxIndL[i][j] = mtxIndG[i][j];"
    replace(halo, original, """#ifdef GUARDED_SPMV
    valid = valid && spmv::record_row(A, i, cur_nnz);
    for (int j = 0; j < cur_nnz; ++j) {
      const global_int_t column = mtxIndG[i][j];
      mtxIndL[i][j] = column;
      if (column < 0 || column >= A.localNumberOfColumns) valid = false;
    }
#else
""" + original + "\n#endif")
    replace(halo, "#else // Run this section if compiling for MPI",
            "#ifdef GUARDED_SPMV\n  proof.ready = valid;\n#endif\n"
            "  spmv_record_setup(localNumberOfRows, spmv_now_ns() - start);\n"
            "#else // Run this section if compiling for MPI")
    prepare_reports(PATCHED)


def prepare_reports(folder):
    for name in ("main.cpp", "CG.cpp", "CG_ref.cpp"):
        shutil.copyfile(SRC / name, folder / name)
    main = folder / "main.cpp"
    replace(main, '#include "ReportResults.hpp"',
            '#include "ReportResults.hpp"\n#include "measure.hpp"')
    replace(main, "  // Clean up", "  spmv_finish(A, x_overlap, b_computed, x);\n  // Clean up")
    for name in ("CG", "CG_ref"):
        cg = folder / (name + ".cpp")
        replace(cg, f'#include "{name}.hpp"', f'#include "{name}.hpp"\n#include <cstdio>')
        marker = "  times[0] += mytimer() - t_begin;"
        line = next(line for line in cg.read_text().splitlines() if line.startswith(marker))
        replace(cg, line, line + f'\n  std::printf("S73_EXACT {name} %d %a %a\\n", niters, normr, normr0);')


def run(*args):
    subprocess.run(list(map(str, args)), check=True)


def check_compiler(driver, adaptive=False):
    # Use the original translation unit and headers. The hand prototype's
    # patched sources and OpenMP pragma would hide a missing compiler transform.
    source = SRC / "ComputeSPMV_ref.cpp"
    SCRATCH.mkdir(exist_ok=True)
    assembly = SCRATCH / ("adaptive-spmv.s" if adaptive else "compiler-spmv.s")
    dump = SCRATCH / "compiler-spmv.parloops"
    report = SCRATCH / "compiler-spmv.opt"
    options = ["-ftree-parallelize-loops=60"]
    symbol = "GOMP_knc_indirect_row_guard_team"
    if adaptive:
        options = ["-ftree-parallelize-loops", "-mknc-adaptive-autopar"]
        symbol = "GOMP_knc_autopar_inspect"
    with report.open("w") as diagnostics:
        subprocess.run([*driver, "-O3", "-DHPCG_NO_MPI", "-DHPCG_NO_OPENMP",
                        *options, "-fopt-info-loop-optimized",
                        "-fdump-tree-parloops2-details=" + str(dump),
                        "-S", str(source), "-o", str(assembly)],
                       stderr=diagnostics, check=True)
    # HPCG 3.1 line 61 is the row loop. The ordered inner sum cannot satisfy
    # this check, nor can a remark about a vectorized or versioned loop.
    row = re.search(r"ComputeSPMV_ref\.cpp:61:\d+: optimized: parallelizing outer loop\b",
                    report.read_text())
    ir = dump.read_text()
    early = re.search(r"ComputeSPMV_ref\.cpp:61:\d+: optimized: parallelizing outer loop "
                      r"\d+ if live indirect row ranges do not overlap", ir)
    code = assembly.read_text()
    inspection = re.search(rf"\bcallq?\s+{symbol}\b", code)
    fork = re.search(r"\bcallq?\s+GOMP_parallel\b", code)
    # The gather selector consumes the completed scan's total and supplies the fork operand.
    gather = re.search(r"  (_\d+) = row_total\.\d+;\n(?:  [^\n;]+;\n)*?"
                       r"  (_\d+) = GOMP_knc_autopar_choose(?:_work)?(?:_placement)? \([^;\n]+, 2, \1, [^;\n]+\);", ir)
    selector = not adaptive or (gather and f"num_threads({gather[2]})" in ir)
    if not row or not early or not inspection or not fork or not selector:
        sys.exit(f"FAIL unchanged HPCG SpMV: outer-row optimization remark={bool(row)}, "
                 f"early row guard={bool(early)}, team-aware guard={bool(inspection)}, "
                 f"compute selector={bool(selector)}, OpenMP dispatch={bool(fork)}; see {report.name} and {dump.name} in .scratch")
    print("PASS unchanged HPCG SpMV:", early.group(), "in parloops2 with", symbol)
    return assembly


def build(host):
    prepare()
    obj = SCRATCH / ("host" if host else "mic")
    obj.mkdir(exist_ok=True)
    cross = FROZEN / "bin/k1om-mpss-linux-"
    cxx = "g++" if host else str(cross) + "g++"
    base = ["-O2"] if host else ["-O3", "-march=knc"]
    flags = [*base, "-DHPCG_NO_MPI", "-DHPCG_NO_OPENMP", "-I" + str(HERE),
             "-I" + str(SRC), "-include", PATCHED / "SparseMatrix.hpp"]
    jobs = []

    def unit(source, stem, *extra):
        dest = obj / (stem + ".o")
        jobs.append([cxx, *flags, *extra, "-c", source, "-o", dest])
        return dest

    kernel = SRC / "ComputeSPMV_ref.cpp"
    serial = unit(kernel, "serial_spmv", "-DComputeSPMV_ref=serial_spmv")
    parallel = unit(kernel, "parallel_spmv", "-UHPCG_NO_OPENMP", "-fopenmp",
                    "-DComputeSPMV_ref=parallel_spmv")
    arms = ["guarded"] if host else ["serial", "guarded"]
    objects = {}
    private = {"ComputeSPMV_ref", "GenerateProblem_ref", "SetupHalo_ref"}
    common = []
    if not host:
        for original in sorted(SRC.glob("*.cpp")):
            if original.stem not in private:
                source = PATCHED / original.name
                common.append(unit(source if source.exists() else original, original.stem))
    for arm in arms:
        extra = ["-DGUARDED_SPMV"] if arm == "guarded" else []
        objects[arm] = [*common, serial]
        if extra:
            objects[arm].append(parallel)
        for name in ("SetupHalo_ref", "GenerateProblem_ref"):
            objects[arm].append(unit(PATCHED / (name + ".cpp"), arm + name, *extra))
        objects[arm].append(unit(HERE / "dispatch.cpp", arm + "_dispatch", *extra))
    if host:
        test = ROOT / "tests/bench/autopar/spmv-guard.cpp"
        objects["guarded"].append(unit(test, "guard_test", "-fopenmp"))
    workers = min(int(os.environ.get("KNC_BUILD_JOBS", "12")), 12)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(lambda args: run(*args), jobs))
    if host:
        program = obj / "guard-test.exe"
        run(cxx, *objects["guarded"], "-fopenmp", "-Wl,--wrap=GOMP_parallel", "-o", program)
        run(program)
        return
    sysroot = SHARED / "toolchain/sysroot"
    link = ["-Wl,-rpath-link," + str(sysroot / d) for d in ("lib64", "usr/lib64")]
    for arm in arms:
        run(cxx, *base, *objects[arm], *link, *(["-fopenmp"] if arm == "guarded" else []),
            "-lrt", "-o", STAGE / ("hpcg-" + arm))
    launch = STAGE / "launch"
    run(str(cross) + "gcc", *base, ROOT / "tools/corpus/launch.c", *link, "-lrt", "-o", launch)
    strip = SHARED / "toolchain/cross/bin/k1om-mpss-linux-strip"
    for lib in ("libstdc++.so.6", "libgcc_s.so.1", "libgomp.so.1"):
        found = subprocess.check_output([cxx, "-print-file-name=" + lib], text=True).strip()
        shutil.copyfile(Path(found).resolve(strict=True), STAGE / lib)
        run(strip, "--strip-debug", STAGE / lib)
    (STAGE / "pair.sh").write_bytes((HERE / "pair.sh").read_text().encode())
    run(sys.executable, ROOT / "tools/knc_lint", launch, STAGE / "hpcg-serial", STAGE / "hpcg-guarded")
    print("Frozen binaries and corpus launcher built and linted in", STAGE)


def build_compiler_card(build_tree, cxx, adaptive_stage=None):
    """Check this slot's output and stage that assembly with its serial oracle."""
    slot = Path(build_tree).resolve()
    driver = [cxx, "-B" + str(slot / "gcc") + "/", "-march=knc"]
    fixed_assembly = check_compiler(driver)
    adaptive = adaptive_stage is not None
    candidate_assembly = fixed_assembly
    if adaptive:
        headers = Path(cxx).resolve().parents[1] / "k1om-mpss-linux/include/c++/16.2.0"
        adaptive_driver = [slot / "gcc/xg++.exe", *driver[1:]]  # Recognizes the adaptive option.
        for directory in (headers, headers / "k1om-mpss-linux", headers / "backward"):
            adaptive_driver += ["-isystem", directory]
        candidate_assembly = check_compiler(adaptive_driver, adaptive=True)
    obj = SCRATCH / "compiler"
    obj.mkdir(exist_ok=True)
    package = Path(adaptive_stage).resolve() if adaptive else STAGE / "compiler"
    package.mkdir(exist_ok=True)
    prepare_reports(obj)
    halo = obj / "SetupHalo_ref.cpp"
    shutil.copyfile(SRC / halo.name, halo)
    replace(halo, '#include "SetupHalo_ref.hpp"',
            '#include "SetupHalo_ref.hpp"\n#include "measure.hpp"')
    replace(halo, "  // Extract Matrix pieces",
            "  const long long start = spmv_now_ns();\n  // Extract Matrix pieces")
    replace(halo, "#else // Run this section if compiling for MPI",
            "  spmv_record_setup(localNumberOfRows, spmv_now_ns() - start);\n"
            "#else // Run this section if compiling for MPI")

    flags = ["-O3", "-DHPCG_NO_MPI", "-DHPCG_NO_OPENMP",
             "-I" + str(SRC), "-I" + str(HERE)]
    jobs = []

    def unit(source, name, *extra):
        dest = obj / (name + ".o")
        jobs.append([*driver, *flags, *extra, "-c", source, "-o", dest])
        return dest

    common = []
    for upstream in sorted(SRC.glob("*.cpp")):
        if upstream.name == "ComputeSPMV_ref.cpp":
            continue
        observed = obj / upstream.name
        common.append(unit(observed if observed.exists() else upstream, upstream.stem))
    kernel = SRC / "ComputeSPMV_ref.cpp"
    serial = unit(kernel, "spmv-serial")
    oracle = unit(kernel, "spmv-oracle", "-DComputeSPMV_ref=serial_spmv")
    candidate = unit(candidate_assembly, "spmv-compiler")
    mode = ["-DADAPTIVE_SPMV"] if adaptive else []
    measure = unit(HERE / "dispatch.cpp", "measure", "-DCOMPILER_SPMV", *mode)
    fixture = unit(ROOT / "tests/bench/autopar/spmv-guard.cpp", "fixture")
    if adaptive:
        fixed = unit(fixed_assembly, "spmv-fixed")
        adaptive_fixture = unit(ROOT / "tests/bench/autopar/spmv-guard.cpp",
                                "fixture-adaptive", *mode)
    else:
        fixed = candidate
    fixture_halo = unit(SRC / "SetupHalo_ref.cpp", "fixture-halo")
    with ThreadPoolExecutor(min(12, int(os.environ.get("KNC_BUILD_JOBS", "12")))) as pool:
        list(pool.map(lambda args: run(*args), jobs))

    target = slot / "k1om-mpss-linux"
    libs = {"libgomp.so.1": target / "libgomp/.libs",
            "libstdc++.so.6": target / "libstdc++-v3/src/.libs",
            "libgcc_s.so.1": target / "libgcc"}
    link = ["-L" + str(d) for d in libs.values()]
    sysroot = SHARED / "toolchain/sysroot"
    link += ["-Wl,-rpath-link," + str(sysroot / d) for d in ("lib64", "usr/lib64")]
    wrap = "-Wl,--wrap="
    guard = wrap + ("GOMP_knc_autopar_inspect" if adaptive else "GOMP_knc_indirect_row_guard_team")
    for arm, impl in (("serial", serial), ("guarded", candidate)):
        run(*driver, *common, measure, impl, *link, "-fopenmp", "-lrt",
            wrap + "_Z15ComputeSPMV_refRK19SparseMatrix_STRUCTR13Vector_STRUCTS3_",
            guard, wrap + "GOMP_parallel",
            "-o", package / ("hpcg-" + arm))
    fixture_link = [oracle, obj / "GenerateProblem_ref.o", fixture_halo,
                    *link, "-fopenmp", "-lrt", wrap + "GOMP_parallel"]
    run(*driver, fixture, fixed, *fixture_link, "-o", package / "canary")
    binaries = ["hpcg-serial", "hpcg-guarded", "canary"]
    if adaptive:
        run(*driver, adaptive_fixture, candidate, *fixture_link, guard,
            "-o", package / "canary-adaptive")
        run(*driver, ROOT / "tools/corpus/launch.c", *link, "-lrt", "-o",
            package / "launch")
        binaries += ["canary-adaptive", "launch"]
    for lib, directory in libs.items():
        shutil.copyfile((directory / lib).resolve(strict=True), package / lib)
        run(SHARED / "toolchain/cross/bin/k1om-mpss-linux-strip", "--strip-debug", package / lib)
    for name in ("pair.sh", "compiler-canary.sh"):
        (package / name).write_bytes((HERE / name).read_text().encode())
    run(sys.executable, ROOT / "tools/knc_lint", *(package / f for f in binaries))


def report_canary(build_tree, cxx):
    slot = Path(build_tree).resolve()
    driver = [cxx, "-B" + str(slot / "gcc") + "/", "-march=knc"]
    flags = ["-O3", "-DHPCG_NO_MPI", "-DHPCG_NO_OPENMP", "-I" + str(SRC)]
    package = Path(os.environ.get("KNC_REPORT_STAGE", SHARED / "S16-100"))
    package.mkdir(exist_ok=True)
    obj = SCRATCH / "report-canary"
    obj.mkdir(parents=True, exist_ok=True)
    kernel = SRC / "ComputeSPMV_ref.cpp"
    sources = [
        # The installed driver predates the slot driver's report spec.
        (kernel, "candidate", "-mphinix", "-Xpreprocessor", "-mknc-phinix-region-report",
         "-ftree-parallelize-loops=3"),
        (kernel, "oracle", "-DComputeSPMV_ref=serial_spmv"),
        (ROOT / "tests/bench/autopar/spmv-guard.cpp", "fixture", "-DPHINIX_CANARY"),
        (SRC / "GenerateProblem_ref.cpp", "generate"),
        (SRC / "SetupHalo_ref.cpp", "halo"),
    ]
    objects = []
    for source, name, *extra in sources:
        output = obj / (name + ".o")
        run(*driver, *flags, *extra, "-c", source, "-o", output)
        objects.append(output)
    target = slot / "k1om-mpss-linux"
    libs = {"libgomp.so.1": target / "libgomp/.libs",
            "libstdc++.so.6": target / "libstdc++-v3/src/.libs",
            "libgcc_s.so.1": target / "libgcc"}
    sysroot = SHARED / "toolchain/sysroot"
    canary = package / "canary"
    run(*driver, *objects, *("-L" + str(d) for d in libs.values()),
        *("-Wl,-rpath-link," + str(sysroot / d) for d in ("lib64", "usr/lib64")),
        "-fopenmp", "-Wl,--wrap=GOMP_parallel", "-Wl,--wrap=GOMP_knc_indirect_row_guard_team",
        "-o", canary)
    for lib, directory in libs.items():
        shutil.copyfile((directory / lib).resolve(strict=True), package / lib)
        run(SHARED / "toolchain/cross/bin/k1om-mpss-linux-strip", "--strip-debug", package / lib)
    (package / "compiler-canary.sh").write_bytes((HERE / "compiler-canary.sh").read_text().encode())
    run(sys.executable, ROOT / "tools/knc_lint", canary)


if __name__ == "__main__":
    if sys.argv[1:] in (["host"], ["card"]):
        build(sys.argv[1] == "host")
    elif sys.argv[1:2] == ["compiler"] and len(sys.argv) >= 3:
        check_compiler(sys.argv[2:])
    elif sys.argv[1:2] == ["compiler-card"] and len(sys.argv) == 4:
        build_compiler_card(*sys.argv[2:])
    elif sys.argv[1:2] == ["adaptive-card"] and len(sys.argv) == 5:
        build_compiler_card(*sys.argv[2:])
    elif sys.argv[1:2] == ["report-canary"] and len(sys.argv) == 4:
        report_canary(*sys.argv[2:])
    else:
        sys.exit("usage: stage.py host|card, compiler CXX [options], "
                 "{compiler-card|report-canary} BUILD CXX, or adaptive-card BUILD CXX STAGE")
