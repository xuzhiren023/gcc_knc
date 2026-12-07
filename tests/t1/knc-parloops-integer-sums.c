// options: -O3 -march=knc -ftree-parallelize-loops=4 -DT1_CHECK -fdump-tree-parloops2=stderr
// scan-asm-func unsigned_sum: call\s+GOMP_parallel\b
// scan-asm-not: ^volatile_sum\._loopfn\.
// scan-asm-func count_newlines: call\s+GOMP_parallel\b
// scan-asm-func sum_above: call\s+GOMP_parallel\b
// scan-asm-func signed_sum: call\s+GOMP_parallel\b
// scan-asm-func add_global: call\s+GOMP_parallel\b
// scan-asm-func add_field: call\s+GOMP_parallel\b
// scan-asm-func add_to: call\s+GOMP_parallel\b
// scan-asm-func two_counts: call\s+GOMP_parallel\b
// scan-asm-not: ^(?:strict_sum|guarded_load)\._loopfn\.
// scan-asm-not: ^volatile_count\._loopfn\.
// scan-asm-not: ^trapping_sum:(?:(?!^\s*\.size)[\s\S])*?call\s+GOMP_parallel\b
// scan-output: ^int refused_sum \([^\n]*\n\{(?:(?!^}|= external_term \()[\s\S])*?= external_term \((?:(?!^}|= external_term \()[\s\S])*?^}
// scan-output-not: ^int refused_sum \((?:(?!^})[\s\S])*?^  # unsigned_sum_\d+ = PHI <
// scan-output: ^int signed_sum \((?:(?!^})[\s\S])*?^  unsigned int (unsigned_sum_\d+);(?:(?!^})[\s\S])*?^  # \1 = PHI <
#include <stddef.h>

__attribute__ ((noipa)) size_t
count_newlines (const unsigned char *buf, size_t n, size_t count)
{
  for (size_t i = 0; i < n; ++i)
    if (buf[i] == '\n') ++count;
  return count;
}

__attribute__ ((noipa)) unsigned
sum_above (const unsigned *a, size_t n, unsigned limit, unsigned sum)
{
  for (size_t i = 0; i < n; ++i)
    if (a[i] > limit) sum += a[i];
  return sum;
}

__attribute__ ((noipa)) int
signed_sum (const int *a, size_t n, int sum)
{
  for (size_t i = 0; i < n; ++i) sum += a[i];
  return sum;
}

#ifdef T1_CHECK
unsigned
unsigned_sum (const unsigned *a, size_t n, unsigned sum)
{
  for (size_t i = 0; i < n; ++i) sum += a[i];
  return sum;
}

unsigned
volatile_sum (const volatile unsigned *a, size_t n, unsigned sum)
{
  for (size_t i = 0; i < n; ++i) sum += a[i];
  return sum;
}

unsigned volatile_count (const volatile unsigned *a, size_t n, unsigned count)
{
  for (size_t i = 0; i < n; ++i)
    if (a[i] > 3) ++count;
  return count;
}

size_t
two_counts (const unsigned char *buf, unsigned *b, size_t n, size_t c)
{
  for (size_t i = 0; i < n; ++i)
    if (buf[i] == '\n') ++c;
  for (size_t i = 1; i < n; ++i)
    {
      if (b[i] > 4) ++c;
      b[i] = b[i - 1] + 1;
    }
  return c;
}

unsigned
guarded_load (const int *k, const unsigned *b, size_t n, unsigned s)
{
  for (size_t i = 0; i < n; ++i)
    if (k[i]) s += b[i];
  return s;
}

extern int external_term (int);
int
refused_sum (const int *a, size_t n, int sum)
{
  for (size_t i = 0; i < n; ++i) sum += external_term (a[i]);
  return sum;
}

__attribute__ ((optimize ("trapv"))) int
trapping_sum (const int *a, size_t n, int sum)
{
  for (size_t i = 0; i < n; ++i) sum += a[i];
  return sum;
}
#endif

unsigned global_total;
struct stats { unsigned tag, total; };

__attribute__ ((noipa)) void
add_global (const unsigned *a, size_t n)
{
  for (size_t i = 0; i < n; ++i) global_total += a[i];
}

__attribute__ ((noipa)) void
add_field (struct stats *s, const unsigned *a, size_t n)
{
  for (size_t i = 0; i < n; ++i) s->total += a[i];
}

__attribute__ ((noipa)) void
add_to (unsigned *total, const unsigned *a, size_t n)
{
  for (size_t i = 0; i < n; ++i) *total += a[i];
}

double
strict_sum (const double *a, size_t n, double sum)
{
  for (size_t i = 0; i < n; ++i)
    if (a[i] > 0.0) sum += a[i];
  return sum;
}

// Compile NATIVE_CHECK with -fopenmp and link with --wrap=GOMP_parallel.
#ifdef NATIVE_CHECK
#include <limits.h>
#include <stdio.h>

static unsigned forks;
extern void __real_GOMP_parallel (void (*)(void *), void *, unsigned, unsigned);
void
__wrap_GOMP_parallel (void (*body)(void *), void *data, unsigned n, unsigned flags)
{
  ++forks;
  __real_GOMP_parallel (body, data, n, flags);
}

int
main (void)
{
  enum { n = 32768 };
  static unsigned char text[n];
  static unsigned a[n];
  static int values[n];
  struct stats s = { 11, 13 };
  unsigned dest = 17;

  text[0] = text[n - 1] = '\n';
  a[0] = 3; a[n / 2] = 7; a[n - 1] = 5;
  /* Check the exact seeded result across chunks. Each serial prefix fits.  */
  values[0] = INT_MAX; values[1] = 1;
  values[n / 2] = INT_MIN; values[n - 1] = 3;
  unsigned fallback = 31;
  add_to (NULL, NULL, 0);
  add_to (&fallback, a, 2);
  unsigned short_result = fallback;
  unsigned short_filtered = sum_above (a, 2, 2, 23);
  int short_signed = signed_sum (values, 2, -1);
  unsigned short_forks = forks;
  size_t count = count_newlines (text, n, 19);
  unsigned filtered = sum_above (a, n, 4, 23);
  int signed_result = signed_sum (values, n, -1);
  global_total = 29;
  add_global (a, n);
  add_field (&s, a, n);
  add_to (&dest, a, n);
  unsigned disjoint_forks = forks;

  #pragma omp parallel num_threads(2)
  {
    #pragma omp single
    add_to (&fallback, a, n);
  }
  unsigned nested_forks = forks - disjoint_forks;

  /* At the midpoint the input is already 7+3. Reading it doubles 10. */
  add_to (&a[n / 2], a, n);
  unsigned overlap_forks = forks - disjoint_forks - nested_forks;
  printf ("count=%zu filtered=%u signed=%d global=%u field=%u dest=%u "
          "overlap=%u disjoint_forks=%u overlap_forks=%u\n", count, filtered,
          signed_result, global_total, s.total, dest, a[n / 2], disjoint_forks,
          overlap_forks);
  printf ("short=%u short_filtered=%u short_signed=%d short_forks=%u "
          "nested=%u region_forks=%u\n", short_result, short_filtered,
          short_signed, short_forks, fallback, nested_forks);
  return !(count == 21 && filtered == 35 && signed_result == 2
           && global_total == 44 && s.tag == 11 && s.total == 28 && dest == 32
           && a[n / 2] == 25 && disjoint_forks == 6 && overlap_forks == 0
           && short_result == 34 && short_filtered == 26
           && short_signed == INT_MAX && short_forks == 0
           && fallback == 49 && nested_forks == 1);
}
#endif
