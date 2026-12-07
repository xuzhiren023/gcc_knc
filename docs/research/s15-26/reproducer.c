// S15-26: with -mknc-doloop the RTL doloop pass gives a counted loop a
// decrement-and-branch end (subtract one, jump if not zero), which is the
// loop form GCC's modulo scheduler (SMS, -fmodulo-sched) requires.  Without
// a doloop_end pattern SMS rejects every KNC loop ("SMS doloop_register_get
// failed"), and without -mknc-doloop that stays so with the patch applied.
// Reproducer for knc-doloop-sms.patch (not merged; S15-26 closed as a no-go).
// Compile with the options line below and read the dump: before the
// modulo-sched.cc addend fix the loop is counted (doloop pass) yet SMS still
// prints "SMS doloop_register_get failed"; after it, "SMS succeeded 7 2".
// SMS overlaps iterations (stage count 2 or more) only when each address has
// its own register (-fno-ivopts: with one shared in-place induction register
// its anti-dependence makes the recurrence bound the whole body), with
// register moves allowed, and with the one-thread-per-core latencies (at the
// default of 4 every scalar latency rounds to one issue slot).
// options: -O2 -march=knc -fno-tree-vectorize -fno-unroll-loops -fno-ivopts --param=knc-threads-per-core=1 -mknc-doloop -fmodulo-sched -fmodulo-sched-allow-regmoves -fdump-rtl-sms=stdout
// scan-output: ^SMS doloop\s*$
// scan-output: SMS succeeded \d+ [2-9] \(with ii, sc\)
// scan-asm-func mix: ^\s*(?:sub[lq]\s+\$1,|dec[lq]\s|add[lq]\s+\$-1,).*\n\s*jn[ez]\s+\.L\d+

void
mix (int *restrict d, const int *restrict a, const int *restrict b, int n)
{
  for (int i = 0; i < n; i++)
    d[i] = (a[i] * 3 + b[i]) ^ (a[i] >> 2);
}
