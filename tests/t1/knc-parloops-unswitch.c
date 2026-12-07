// S14-52: the quiet path of an invariant logging flag can run in parallel.
// options: -O2 -march=knc -ftree-parallelize-loops=60
// scan-asm-func update: \bcall\s+GOMP_parallel\b

extern void report (int, unsigned);

void
update (unsigned *values, int n, int verbose)
{
  for (int i = 0; i < n; ++i)
    {
      values[i] += 1;
      if (verbose)
        report (i, values[i]);
    }
}
