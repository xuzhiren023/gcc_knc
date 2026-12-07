// options: -O2 -march=knc -ftree-parallelize-loops -mknc-adaptive-autopar -fdump-tree-parloops2=stderr
// scan-output: ^void measured_work \([^\n]*\n\{(?:(?!^\})[\s\S])*?__knc_autopar_choose_v\d+ \([^,]+, \d+, \d+, 0, 0,
// scan-output: ^unsigned int unknown_work \([^\n]*\n\{(?:(?!^\})[\s\S])*?__knc_autopar_choose_v\d+ \([^,]+, \d+, \d+, 0, 5,
// scan-asm-func measured_work: \brdtsc\b[\s\S]*?\brdtsc\b
// scan-asm-func rounded_rows: __knc_autopar_choose_v4[\s\S]*?__knc_autopar_choose_v4
// scan-asm-loop-not rounded_rows: \b(?:vfmadd|vmul|vadd)\w*pd\b

#ifdef SERIAL_REFERENCE
#define ordered_sum serial_ordered_sum
#else
/* The callee's work is deliberately invisible to the static estimate. */
extern unsigned rotate_word (unsigned) __attribute__ ((const, nothrow));

unsigned
rounded_rows (double *restrict out, const double *restrict x,
	      const unsigned *restrict k, unsigned n, unsigned long rounds)
{
  unsigned sum = 5;
  for (unsigned i = 0; i < n; ++i)
    {
      double v = x[i];
      unsigned long j = rounds;
      do v = v * 1.25 + 0.5; while (--j);
      out[i] = v;
      sum += k[i];
    }
  return sum;
}

void
measured_work (unsigned *out, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] += rotate_word (i + 1);
}

unsigned
unknown_work (unsigned *restrict out, const unsigned char *restrict count,
              unsigned n, unsigned long rounds)
{
  unsigned sum = 17;
  for (unsigned i = 0; i < n; ++i)
    {
      unsigned v = count[i];
      unsigned long j = rounds;
      do
        v = v * 33u + 1;
      while (--j);
      out[i] += (v ^ i) | 1u;
      sum += out[i];
    }
  return sum;
}
#endif

double __attribute__ ((optimize ("rounding-math", "no-associative-math")))
ordered_sum (const double *x, unsigned n)
{
  double sum = 0;
  for (unsigned i = 0; i < n; ++i)
    sum += x[i];
  return sum;
}
