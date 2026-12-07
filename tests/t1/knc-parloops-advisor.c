// S16-269: the parallelism advisor.  Every loop that autopar leaves serial
// gets one missed record saying why (the first refusal) and which parallel
// form could apply.  One loop per category; the scans at the end of the file
// name each loop's line.  tests/t1/knc-parloops-advisor.py checks that the
// JSON optimization record carries the same fields and that the records do
// not change object code.
extern int f (int);
extern void note (int);

/* why: trip count unknown (the exit test reads data).  */
int
trip_data (const int *restrict s, int *restrict d)
{
  int n = 0;
  while (s[n])
    {
      d[n] = s[n] + 1;
      n++;
    }
  return n;
}

/* why: trip count unknown (only an assumption on the step makes it counted).  */
void
trip_assumption (unsigned lo, unsigned hi, int *a)
{
  for (unsigned i = lo; i != hi; i += 4)
    a[i] = 0;
}

/* why: dependence on a carried value that is not a reduction; form: none.  */
void
carried_value (int n, const int *restrict a, int *restrict b)
{
  int s = 1;
  for (int i = 0; i < n; i++)
    {
      s = s * 3 + a[i];
      b[i] = s;
    }
}

/* why: dependence between two memory references; sum, a reduction, is
   live after the loop but does not block it.  */
int memory_pair (int n, int *restrict a, const int *restrict b)
{ int sum = 0;
  for (int i = 1; i < n; i++)
    sum += a[i] = a[i - 1] + b[i];
  return sum; }

/* why: call without known effects.  */
void
unknown_call (int n, int *restrict a)
{
  for (int i = 0; i < n; i++)
    a[i] = f (i);
}

/* why: excess precision (rho is used inside the second loop).  The first
   loop is an ordered floating-point fold.  */
double
excess (int n, double *restrict x, const double *restrict y,
	const double *restrict w)
{
  double rho = 0.0;
  for (int i = 0; i < n; i++)
    rho += w[i] * w[i];
  for (int i = 0; i < n; i++)
    x[i] = y[i] * rho;
  return rho;
}

/* why: unsupported control flow (a second exit).  */
void
early_exit (int n, const int *restrict a, int *restrict b)
{
  for (int i = 0; i < n; i++)
    {
      if (a[i] < 0)
	break;
      b[i] = a[i];
    }
}

/* why: cold or size-optimized.  */
__attribute__ ((cold)) void
cold_fill (int n, int *a)
{
  for (int i = 0; i < n; i++)
    a[i] = i;
}

/* why: below the work floor.  */
void
small_work (int *restrict a, const int *restrict b)
{
  for (int i = 0; i < 200; i++)
    a[i] = b[i] * 3;
}

/* form: small-state scan (esc takes two values).  */
int
scan_quotes (const char *restrict s, int n)
{
  int esc = 0, count = 0;
  for (int i = 0; i < n; i++)
    {
      char c = s[i];
      if (!esc && c == '"')
	count++;
      esc = !esc && c == '\\';
    }
  return count;
}

/* form: counter-derived independent work (each draw follows from ctr).  */
static inline unsigned long
mix (unsigned long x)
{
  x ^= x >> 31;
  x *= 0x9E3779B97F4A7C15UL;
  return x ^ (x >> 29);
}

void
counter_draws (long n, unsigned long *out, unsigned long *scratch)
{
  unsigned long ctr = 0;
  for (long i = 0; i < n; i++)
    {
      ctr += 2;
      scratch[0] = mix (ctr);
      out[i] = scratch[0] & 1;
    }
}

/* form: parallel-producer pipeline (a stateless stage feeds the fold).  */
double
pipeline (int n, const double *restrict x, const double *restrict y)
{
  double acc = 0.0;
  for (int i = 0; i < n; i++)
    {
      double d = x[i] - y[i];
      double q = d * d / (1.0 + y[i] * y[i]);
      acc += q * x[i] + q;
    }
  return acc;
}

/* form: outer-loop candidate (the enclosing loop calls note).  */
void
outer_candidate (int n, int m, double *restrict a, const double *restrict b)
{
  for (int i = 0; i < n; i++)
    {
      note (i);
      for (int j = 1; j < m; j++)
	a[i * m + j] = a[i * m + j - 1] * b[j];
    }
}

/* Parallelized loops name their form.  */
void
doall (int n, int *restrict a, const int *restrict b)
{
  for (int i = 0; i < n; i++)
    a[i] = b[i] * b[i] + 7;
}

/* A field keeps its name; the pair's distance when the index is not plain.  */
struct rows { double a[64]; };
void
field_pair (int n, struct rows *s)
{
  for (int i = 1; i < n; i++)
    s->a[i] = s->a[i - 1] * 0.5;
}

/* No counter form when another carried dependence (b) coexists; kept as
   one loop.  */
__attribute__ ((optimize ("no-tree-loop-distribution"))) void
counter_mixed (long n, unsigned long *restrict a, unsigned long *restrict b,
	       unsigned long *restrict c)
{
  unsigned long ctr = 0;
  for (long i = 0; i < n; i++)
    {
      ctr += 2;
      a[i + 1] = mix (ctr);
      c[i] = a[i];
      b[i + 1] = b[i] * 3 + 1;
    }
}

/* A nest deferred to the second pass and parallelized there at its outer
   loop: its inner loop has no serial record.  */
void
nest_parallel (int n, double (*restrict a)[16], const double (*restrict b)[16])
{
  for (int i = 0; i < n; i++)
    for (int j = 0; j < 16; j++)
      a[i][j] = b[i][j] + 1;
}

/* The second pass refuses this deferred nest as a whole: the inner loop
   gets the outer loop's reason.  */
void
nest_refused (double (*restrict a)[16], const double (*restrict b)[16])
{
  for (int i = 0; i < 4; i++)
    for (int j = 0; j < 16; j++)
      a[i][j] = b[i][j] + 1;
}

/* form: ordered fold, under a condition and through fmax.  */
double
cond_sum (int n, const double *a, const int *c)
{
  double s = 0;
  for (int i = 0; i < n; i++)
    if (c[i] > 0)
      s += a[i];
  return s;
}

double
fmax_fold (int n, const double *a)
{
  double m = 0;
  for (int i = 0; i < n; i++)
    m = __builtin_fmax (m, a[i]);
  return m;
}

/* why: the last value is kept in memory named in the source.  */
struct keep { double last; };
void
last_store (int n, const double *restrict a, double *restrict out,
	    struct keep *restrict s)
{
  for (int i = 0; i < n; i++)
    {
      s->last = a[i] * 2;
      out[i] = s->last + 1;
    }
}

/* Ordered folds, not pipelines: address arithmetic is not stage work, and a
   stage that loads memory the loop writes is carried state.  */
double
dot (int n, const double *a, const double *b)
{
  double s = 0;
  for (int i = 0; i < n; i++)
    s += a[i] * b[i];
  return s;
}

double
written_stage (int n, double *x, const double *restrict y)
{
  double acc = 0;
  for (int i = 0; i < n; i++)
    {
      double d = x[i] - y[i];
      double q = d * d / (1.0 + y[i] * y[i]);
      acc += q * x[i] + q;
      x[i + 1] = q;
    }
  return acc;
}

// options: -mphinix -mknc-card=7120 -fopt-info-loop-missed-optimized
// scan-output: :15:\d+: missed: loop stays serial: why: trip count unknown: the exit test reads a value computed in the loop; form: none
// scan-output: :27:\d+: missed: loop stays serial: why: trip count unknown: needs the assumption \(hi - lo & 3\) == 0; form: none
// scan-output: :36:\d+: missed: loop stays serial: why: dependence: carried value 's'; form: none
// scan-output: :47:\d+: missed: loop stays serial: why: dependence: memory a\[i\] and a\[i - 1\]; form: none
// scan-output: :55:\d+: missed: loop stays serial: why: call without known effects: f; form: none
// scan-output: :66:\d+: missed: loop stays serial: why: dependence: carried value 'rho'; form: ordered fold
// scan-output: :68:\d+: missed: loop stays serial: why: excess precision.*; form: none
// scan-output: :77:\d+: missed: loop stays serial: why: unsupported control flow: no dominating exit; form: none
// scan-output: :89:\d+: missed: loop stays serial: why: cold or size-optimized; form: none
// scan-output: :97:\d+: missed: loop stays serial: why: below the work floor.*; form: none; work: about \d+ ns per call
// scan-output: :106:\d+: missed: loop stays serial: why: dependence: carried value 'esc'; form: small-state scan \(state 'esc'; scan lowering: not available in this compiler\)
// scan-output: :129:\d+: missed: loop stays serial: why: dependence: a value computed in the loop is used after it; form: counter-derived independent work \(counter 'ctr'\)
// scan-output: :142:\d+: missed: loop stays serial: why: dependence: carried value 'acc'; form: parallel-producer pipeline
// scan-output: :158:\d+: missed: loop stays serial: why: dependence: memory a\[\.\.\.\] and a\[\.\.\.\] \(distance 1 iteration\); form: outer-loop candidate \(enclosing loop at line 155: call without known effects\)
// scan-output: :155:\d+: missed: loop stays serial: why: call without known effects: note; form: none
// scan-output: :167:\d+: optimized: loop parallelized: form: independent iterations
// scan-output: :176:\d+: missed: loop stays serial: why: dependence: memory s->a\[\.\.\.\] and s->a\[\.\.\.\] \(distance 1 iteration\); form: none
// scan-output: :187:\d+: missed: loop stays serial: why: dependence: memory a\[i \+ 1\] and a\[i\]; form: none
// scan-output-not: :167:\d+: missed: loop stays serial
// scan-output: :201:\d+: optimized: loop parallelized: form: outer loop
// scan-output-not: :20[23]:\d+: missed: loop stays serial
// scan-output: :213:\d+: missed: loop stays serial: why: below the work floor: the enclosing loop's nest stays serial as a whole; form: outer-loop candidate \(enclosing loop at line 211: below the work floor\)
// scan-output: :221:\d+: missed: loop stays serial: why: dependence: carried value 's'; form: ordered fold
// scan-output: :231:\d+: missed: loop stays serial: why: dependence: carried value 'm'; form: ordered fold
// scan-output: :242:\d+: missed: loop stays serial: why: dependence: memory s->last receives the last iteration's value; form: none
// scan-output: :255:\d+: missed: loop stays serial: why: dependence: carried value 's'; form: ordered fold
// scan-output: :264:\d+: missed: loop stays serial: why: dependence: carried value 'acc'; form: ordered fold
