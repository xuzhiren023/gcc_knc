// S16-77: report only compiler-generated regions, with or without -fopenmp.
// options: -mphinix -mknc-card=7120 -ftree-parallelize-loops=4 -fopt-info-loop-optimized -fdump-tree-parloops2=stderr
// options: -mphinix -mknc-card=7120 -ftree-parallelize-loops=4 -fopenmp -fopt-info-loop-optimized -fdump-tree-parloops2=stderr
// scan-asm: ^\s*\.section\s+gcc_knc_phinix,
// S16-68 lead decision: the disabled serial path loads the flag once and tests it twice until S16-140 restores one branch.
// S16-232 change A: the serial copy has two entry edges (trip test fails; omp_in_parallel true). Each loads the flag and tests it once (2 movzbl + the parallel path's cmpb = 3 references; 2 entry testb + the exit testb = 3 tests). A third reference or test is allowed only with two movzbl/testb/jne sequences, and the last directive below keeps every flag reference out of the serial loops, so an extra in-loop load fails.
// scan-asm-func fill_large: \A(?:(?!(?:[\s\S]*?__knc_phinix_report_enabled\b){3})|(?!(?:[\s\S]*?__knc_phinix_report_enabled\b){4})(?=(?:[\s\S]*?\bmovzbl[ \t]+__knc_phinix_report_enabled[^\n]*\n[ \t]*testb[^\n]*\n[ \t]*jne[ \t]){2}))[\s\S]*?\bcmpb[ \t]+\$0,[ \t]*__knc_phinix_report_enabled[^\n]*\n(?:[ \t]*mov[lq][ \t]+%\w+,[ \t]*\d+\(%rsp\)\n)*[ \t]*j(?:e|ne|z|nz)[ \t]
// (the second directive also accepts r8-r15 for the flag register: change A's CFG makes the allocator pick r8.)
// scan-asm-func fill_large: \bmovzbl[ \t]+__knc_phinix_report_enabled[^,\n]*,[ \t]*%(?:e([a-d])x|r(\d+)d)\n(?:(?!(?:[\s\S]*?^[ \t]*(?:test|cmp)[bwlq][ \t]+[^\n]*,[ \t]*%(?:[er]?\1[xl]|r\2[dwb])\b){3})|(?!(?:[\s\S]*?^[ \t]*(?:test|cmp)[bwlq][ \t]+[^\n]*,[ \t]*%(?:[er]?\1[xl]|r\2[dwb])\b){4})(?=[ \t]*testb[^\n]*\n[ \t]*jne[^\n]*\n[\s\S]*?\bmovzbl[ \t]+__knc_phinix_report_enabled[^\n]*\n[ \t]*testb[^\n]*\n[ \t]*jne[ \t]))[ \t]*testb[ \t]+%(?:\1l|r\2b),[ \t]*%(?:\1l|r\2b)\n[ \t]*j(?:ne|nz)[ \t][\s\S]*?^[ \t]*testb[ \t]+%(?:\1l|r\2b),[ \t]*%(?:\1l|r\2b)\n[ \t]*j(?:e|z)[ \t]
// scan-asm-loop-not fill_large: __knc_phinix_report_enabled
// scan-asm-func plain: \A(?![\s\S]*phinix)
// scan-output: optimized: PHINIX region .*parallel.*guard-serial.*nesting-serial
// The original sum loop and the dispatch's serial copy report to the same region.
// scan-output: ^void add_sum \([^\n]*\n\{(?:(?!^})[\s\S])*?GOMP_knc_phinix_serial \(([^,\n]+),[^\n]*\n(?:(?!^})[\s\S])*?GOMP_knc_phinix_serial \(\1,

#if !defined PHINIX_NO_REGIONS

enum { count = 4096, small_count = 7 };
static unsigned large[count], small[small_count], nested[2][count];

__attribute__ ((noipa)) static void
fill_large (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed ^ (3u * i);
}

__attribute__ ((noipa)) static void
fill_small (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed + 5u * i;
}

__attribute__ ((noipa)) static void
fill_nested (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed ^ (7u * i);
}

__attribute__ ((noipa)) static void
add_sum (unsigned *total, const unsigned *in, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    *total += in[i];
}

#ifdef _OPENMP
extern int omp_get_num_threads (void);
extern int omp_get_thread_num (void);
#endif

static int
check_results (void)
{
  for (unsigned i = 0; i < count; ++i)
    if (large[i] != (13u ^ (3u * i))
        || nested[0][i] != (17u ^ (7u * i))
        || nested[1][i] != (18u ^ (7u * i)))
      return 1;
  for (unsigned i = 0; i < small_count; ++i)
    if (small[i] != 11u + 5u * i)
      return 1;
  return 0;
}
#endif

__attribute__ ((noipa)) unsigned
plain (unsigned x)
{
  return 2u * x + 1u;
}

int
main (void)
{
#if !defined PHINIX_NO_REGIONS
  int outer_size = 2;
  fill_large (large, count, 3);
  fill_large (large, count, 13);
  fill_small (small, small_count, 1);
  fill_small (small, small_count, 7);
  fill_small (small, small_count, 11);
  unsigned total = 19;
  add_sum (&total, small, small_count);
#ifdef _OPENMP
# pragma omp parallel num_threads(2)
  {
    unsigned row = omp_get_thread_num ();
    if (row == 0)
      outer_size = omp_get_num_threads ();
    fill_nested (nested[row], count, 17 + row);
  }
#else
  fill_nested (nested[0], count, 17);
  fill_nested (nested[1], count, 18);
#endif
  if (outer_size != 2 || total != 201 || check_results ())
    return 1;
#endif
  return plain (3) != 7;
}
