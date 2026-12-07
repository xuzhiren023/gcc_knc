"""S15-57 card classes for card_run --pack (S15-81 rule, docs/card-run.md): a serial job may be packed only
when it is compute-bound, i.e. its working set fits one core's 512 KB L2; memory-heavy jobs stay exclusive
(S15-79: STREAM, NPB-MG, PB-ludcmp, SQLite-like moved when packed). Sizes are read from each program's
source at the arguments we run (static data checked with size(1) on the GCC-KNC binaries). Where a program's
working set is near or above half the L2, or unknown, it is memory-heavy: a wrong 'compute' costs a wrong
result, a wrong 'memory' only card time."""

COMPUTE, MEMORY = 'compute', 'memory'

SUITE = {  # whole-suite rules
    'tsvc2': (MEMORY, 'global arrays LEN_1D 32000 / LEN_2D 256x256 floats (~2.5 MB); loops stream 2-5 of them '
                      '(256 KB-1.25 MB); one binary times every loop'),
    'rodinia': (MEMORY, 'data-set inputs of MBs (graphs, grids, matrices 1024-2048 square, video, 65536x256 points)'),
    'embench': (COMPUTE, 'Embench-IoT is sized for 64 KB RAM boards: static data and heap under 20 KB'),
}

POLYBENCH_COMPUTE = {'jacobi-1d': 'LARGE_DATASET N=2000: two double arrays, 32 KB'}
POLYBENCH_MEMORY = 'LARGE_DATASET (PolyBench 4.2 default): arrays of MBs; S15-79 found PB-ludcmp moves when packed'

BOTS = {
    'alignment': (COMPUTE, 'prot.100.aa: 100 short protein sequences, pairwise DP rows of a few KB'),
    'concom': (MEMORY, '100000 nodes x 20 links, pointer chasing over MBs'),
    'fft': (MEMORY, '-n 33554432 complex doubles (512 MB)'),
    'fib': (COMPUTE, '-n 20: recursion only'),
    'floorplan': (COMPUTE, 'input.20: 20 cells, small boards copied per step'),
    'health': (MEMORY, 'medium.input: linked lists of patients over a village tree, MBs'),
    'knapsack': (COMPUTE, 'knapsack-036: 36 items, recursion only'),
    'nqueens': (COMPUTE, '-n 14: 14-entry boards on the stack'),
    'sort': (MEMORY, '-n 33554432 ints (128 MB plus scratch)'),
    'sparselu': (MEMORY, '25x25 blocks of 25x25 floats with fill-in (about 1.5 MB)'),
    'strassen': (MEMORY, '-n 1024 doubles: three 8 MB matrices'),
    'uts': (COMPUTE, 'medium.input: depth-first tree, nodes on the stack, SHA-1 per node'),
}

LLVM = {  # name (directory.stem as in binary_key): (class, reason)
    'Adobe-C++.functionobjects': (COMPUTE, 'tablesize 10000 doubles x2 (160 KB)'),
    'Adobe-C++.loop_unroll': (COMPUTE, 'SIZE 8000 arrays, 99 KB static'),
    'Adobe-C++.simple_types_constant_folding': (COMPUTE, 'one 8000-element array per test (at most 64 KB)'),
    'Adobe-C++.simple_types_loop_invariant': (COMPUTE, 'one 8000-element array per test (at most 64 KB)'),
    'Adobe-C++.stepanov_abstraction': (COMPUTE, 'SIZE 2000 doubles (96 KB static)'),
    'Adobe-C++.stepanov_vector': (COMPUTE, 'SIZE 2000 doubles (33 KB static)'),
    'BenchmarkGame.n-body': (COMPUTE, '5 bodies'),
    'BenchmarkGame.puzzle': (MEMORY, 'ARRAY_SIZE 500000 ints (2 MB) scanned 200 times'),
    'BenchmarkGame.spectral-norm': (COMPUTE, 'N 2000: three double vectors (48 KB)'),
    'BenchmarkGame.Large.fasta': (MEMORY, 'n 5000000: writes about 50 MB of stdout to the card RAM disk'),
    'CoyoteBench.almabench': (COMPUTE, 'planet tables only'),
    'CoyoteBench.fftbench': (MEMORY, 'TEST_SIZE 524288 coefficient arrays (MBs)'),
    'CoyoteBench.huffbench': (MEMORY, 'TEST_SIZE 10000000-byte buffer'),
    'CoyoteBench.lpbench': (MEMORY, 'N 1000 double matrix (8 MB)'),
    'Linpack.linpack-pc': (MEMORY, '200x201 double matrix (321 KB static) streamed by daxpy, over half the L2'),
    'McGill.chomp': (COMPUTE, '7x8 board game tree'),
    'McGill.misr': (COMPUTE, 'MAX_REG_LN 100 registers'),
    'McGill.queens': (COMPUTE, 'boards of 100 entries (3 KB static)'),
    'Misc.ReedSolomon': (COMPUTE, 'GF tables and 255-symbol blocks (4 KB static)'),
    'Misc.fbench': (COMPUTE, 'lens tables only'),
    'Misc.fp-convert': (COMPUTE, 'two 2048-float arrays (16 KB)'),
    'Misc.himenobmtxpa': (MEMORY, '64x64x128 float grids x14 (29 MB)'),
    'Misc.mandel-2': (COMPUTE, 'no arrays'),
    'Misc.mandel': (COMPUTE, 'no arrays'),
    'Misc.matmul_f64_4x4': (COMPUTE, '4x4 matrices'),
    'Misc.oourafft': (COMPUTE, 'N 1024 complex: five work arrays (about 90 KB)'),
    'Misc.perlin': (COMPUTE, '512-int permutation table'),
    'Misc.pi': (COMPUTE, 'no arrays'),
    'Misc.revertBits': (COMPUTE, 'no arrays'),
    'Misc.richards_benchmark': (COMPUTE, 'a few task records'),
    'Misc.salsa20': (COMPUTE, '64-byte state'),
    'Misc.whetstone': (COMPUTE, 'a few scalars and a 4-element array'),
    'Misc.dt': (COMPUTE, 'size 2048: two double arrays (32 KB)'),
    'Misc-C++.bigfib': (MEMORY, 'vector of every BigInt Fibonacci number up to N 50000 (MBs)'),
    'Misc-C++.mandel-text': (COMPUTE, 'no arrays'),
    'Misc-C++.oopack_v1p8': (COMPUTE, 'N 1000 vectors and 50x50 matrices (116 KB static)'),
    'Misc-C++.stepanov_container': (MEMORY, 'containers up to largest_size 1000000 elements'),
    'Misc-C++.stepanov_v1p2': (COMPUTE, 'SIZE 2000 doubles (32 KB static)'),
    'Misc-C++.Large.ray': (MEMORY, 'level-6 sphere scene (about 60000 nodes, MBs)'),
    'Misc-C++.Large.sphereflake': (MEMORY, 'level-6 flake, 9 children per node (about 600000 nodes)'),
    'Misc-C++-EH.spirit': (MEMORY, 'small input, but about 1.2 MB of template parser code: hot instruction '
                                   'footprint unknown'),
    'Shootout.ackermann': (COMPUTE, 'ack(3,8): recursion about 2000 frames deep'),
    'Shootout.ary3': (MEMORY, 'LENGTH 1500000 ints x2 (12 MB)'),
    'Shootout.fib2': (COMPUTE, 'recursion only'),
    'Shootout.hash': (MEMORY, 'LENGTH 3500000 hash entries'),
    'Shootout.heapsort': (MEMORY, 'LENGTH 8000000 doubles (64 MB)'),
    'Shootout.lists': (COMPUTE, 'lists of SIZE 100 nodes'),
    'Shootout.matrix': (COMPUTE, '10x10 int matrices'),
    'Shootout.methcall': (COMPUTE, 'one object'),
    'Shootout.nestedloop': (COMPUTE, 'no arrays'),
    'Shootout.objinst': (COMPUTE, 'one object allocated and freed per step'),
    'Shootout.random': (COMPUTE, 'no arrays'),
    'Shootout.sieve': (COMPUTE, '8192 flags (8 KB static)'),
    'Shootout.strcat': (MEMORY, 'string grows to 60 MB'),
    'Shootout-C++.ackermann': (MEMORY, 'ack(3,12): recursion about 32000 frames deep (MB of stack)'),
    'Shootout-C++.ary': (MEMORY, 'LENGTH 9000000 ints x2'),
    'Shootout-C++.ary2': (MEMORY, '10 x 900000 ints x2'),
    'Shootout-C++.ary3': (MEMORY, 'LENGTH 1500000 ints x2 (12 MB)'),
    'Shootout-C++.fibo': (COMPUTE, 'recursion only'),
    'Shootout-C++.hash': (MEMORY, 'LENGTH 500000 map entries'),
    'Shootout-C++.hash2': (MEMORY, 'two 10000-entry hash maps of strings (about 1 MB)'),
    'Shootout-C++.heapsort': (MEMORY, 'LENGTH 8000000 doubles (64 MB)'),
    'Shootout-C++.lists': (MEMORY, 'three std::list of 10000 nodes (about 1 MB)'),
    'Shootout-C++.lists1': (MEMORY, 'std::list of 1000000 nodes'),
    'Shootout-C++.matrix': (COMPUTE, '30x30 int matrices (11 KB)'),
    'Shootout-C++.methcall': (COMPUTE, 'one object'),
    'Shootout-C++.moments': (MEMORY, 'LENGTH 5000000 doubles (40 MB)'),
    'Shootout-C++.nestedloop': (COMPUTE, 'no arrays'),
    'Shootout-C++.objinst': (COMPUTE, 'one object allocated and freed per step'),
    'Shootout-C++.random': (COMPUTE, 'no arrays'),
    'Shootout-C++.sieve': (COMPUTE, '8192 flags'),
    'Shootout-C++.strcat': (MEMORY, 'string grows to 30 MB'),
    'Shootout-C++.EH.except': (COMPUTE, 'exceptions only, no arrays'),
    'Stanford.Bubblesort': (COMPUTE, 'Stanford globals 95 KB static; 500 ints'),
    'Stanford.FloatMM': (COMPUTE, '40x40 float matrices'),
    'Stanford.Oscar': (COMPUTE, '256-point FFT'),
    'Stanford.Perm': (COMPUTE, '10-element permutation'),
    'Stanford.Puzzle': (COMPUTE, '512-entry board'),
    'Stanford.Queens': (COMPUTE, '8 queens'),
    'Stanford.Quicksort': (COMPUTE, '5000 ints'),
    'Stanford.RealMM': (COMPUTE, '40x40 double matrices (121 KB static)'),
    'Stanford.Towers': (COMPUTE, '18 discs, 95 KB static'),
    'Stanford.Treesort': (COMPUTE, '5000-node tree in 95 KB static'),
}


def card_class(unit, omp=False):
    """(class, reason) for one program; OpenMP jobs use every core and are never packed."""
    if omp:
        return MEMORY, 'OpenMP job uses every hardware thread (card_run --pack is serial only)'
    suite, name = unit['suite'], unit['name']
    if suite in SUITE:
        return SUITE[suite]
    if suite == 'polybench':
        if name in POLYBENCH_COMPUTE:
            return COMPUTE, POLYBENCH_COMPUTE[name]
        return MEMORY, POLYBENCH_MEMORY
    if suite == 'bots':
        return BOTS[name]
    key = unit['binary_key'][len('llvm.'):]
    if key in LLVM:
        return LLVM[key]
    return MEMORY, 'not classified (unknown working set): exclusive'
