// S16-272: one-level pointee prefetch, enabled by --param=knc-pointee-prefetch=1.
// A counted loop that loads p = a[i] from a unit-stride pointer array on every
// iteration and uses *p prefetches *a[i+d].  The extra load reads the future
// index clamped to n - 1, so it stays inside the array.
// Distance d is the L2 distance scaled by the loop body size.  One level only.
// options: -O2 -ffp-contract=off --param=knc-pointee-prefetch=1 -fdump-tree-aprefetch-details=stdout
// The run-time proof of the clamp is tests/bench/pointee-prefetch/walk.c.

// Positives: an index walk, a pointer walk (a range-for over a vector), a pure
// call in the body, and a pointer do-while all fire.  The clamp is checked in
// the dump: the index walk builds a MIN, the pointer walk a MIN and a MAX, and the
// pointer do-while a MAX (it may start at or past END).
// scan-output: ;; Function walk_sum (?:(?!;; Function)[\s\S])*?pointee prefetch
// scan-output: ;; Function walk_sum (?:(?!;; Function)[\s\S])*?MIN_EXPR <
// scan-output: ;; Function walk_ptr (?:(?!;; Function)[\s\S])*?pointee prefetch
// scan-output: ;; Function walk_ptr (?:(?!;; Function)[\s\S])*?MIN_EXPR <
// scan-output: ;; Function walk_ptr (?:(?!;; Function)[\s\S])*?MAX_EXPR <
// scan-output: ;; Function walk_pure (?:(?!;; Function)[\s\S])*?pointee prefetch
// scan-output: ;; Function walk_dw_ptr (?:(?!;; Function)[\s\S])*?pointee prefetch
// scan-output: ;; Function walk_dw_ptr (?:(?!;; Function)[\s\S])*?MAX_EXPR <
// and the asm prefetches through a register just loaded from memory.
// scan-asm-func walk_sum: \bmovq\s+[^\n]*,\s*(%r\w+)\n[\s\S]{0,600}?\bvprefetch[01]\s+-?\d*\(\1\)
// scan-asm-func walk_ptr: \bmovq\s+[^\n]*,\s*(%r\w+)\n[\s\S]{0,600}?\bvprefetch[01]\s+-?\d*\(\1\)
// A 96-byte pointee always spans two lines: a second prefetch at offset 95.
// scan-asm-func walk_wide: \bvprefetch[01]\s+(?:-?\d*)\((%r\w+)\)[\s\S]{0,200}?\bvprefetch[01]\s+95\(\1\)
// An 8-byte pointee aligned to 8 cannot straddle: one line only.
// scan-output: ;; Function walk_small (?:(?!;; Function)[\s\S])*?pointee prefetch
// scan-output-not: ;; Function walk_small (?:(?!;; Function)[\s\S])*?next line too
// scan-asm-func walk_small: \bmovq\s+[^\n]*,\s*(%r\w+)\n[\s\S]{0,600}?\bvprefetch[01]\s+-?\d*\(\1\)
// scan-asm-func walk_small: \A(?![\s\S]*\bvprefetch[01]\s+7\()

// Negatives: an array of non-pointers and a stride-2 walk get no prefetch
// through a loaded pointer.
// scan-asm-func walk_ints: \A(?![\s\S]*\bmovq\s+[^\n]*,\s*(%r\w+)\n[\s\S]{0,600}?\bvprefetch[01]\s+-?\d*\(\1\))
// scan-asm-func walk_stride2: \A(?![\s\S]*\bmovq\s+[^\n]*,\s*(%r\w+)\n[\s\S]{0,600}?\bvprefetch[01]\s+-?\d*\(\1\))
// A body that already prefetches by hand is left alone.
// scan-output-not: ;; Function walk_manual (?:(?!;; Function)[\s\S])*?pointee prefetch
// A call that may not return breaks the clamp (the loop may stop before n - 1).
// scan-output-not: ;; Function walk_call (?:(?!;; Function)[\s\S])*?pointee prefetch
// A pointer walk that steps two elements and reads q[1] would read past END.
// scan-output-not: ;; Function walk_ptr_stride2 (?:(?!;; Function)[\s\S])*?pointee prefetch
// An integer do-while has no entry test, so the clamp could wrap: left alone.
// scan-output-not: ;; Function walk_dw_int (?:(?!;; Function)[\s\S])*?pointee prefetch

struct obj { double a, b; };
struct wide { double v[12]; };
struct small { double v; };

double
walk_sum (struct obj **a, long n)
{
  double s = 0;
  for (long i = 0; i < n; ++i)
    {
      struct obj *p = a[i];
      s += p->a * p->b;
    }
  return s;
}

extern void use (struct obj *);
/* Local pure-const analysis proves this returns, so the call is allowed.  */
static __attribute__ ((noinline)) double
peek (struct obj *p)
{
  return p->a * 2;
}

void
walk_call (struct obj **a, long n)
{
  for (long i = 0; i < n; ++i)
    use (a[i]);
}

double
walk_pure (struct obj **a, long n)
{
  double s = 0;
  for (long i = 0; i < n; ++i)
    s += peek (a[i]);
  return s;
}

double
walk_wide (struct wide **a, long n)
{
  double s = 0;
  for (long i = 0; i < n; ++i)
    {
      struct wide *p = a[i];
      s += p->v[0] + p->v[11];
    }
  return s;
}

double
walk_small (struct small **a, long n)
{
  double s = 0;
  for (long i = 0; i < n; ++i)
    s += a[i]->v;
  return s;
}

long
walk_ints (long *a, long *b, long n)
{
  long s = 0;
  for (long i = 0; i < n; ++i)
    s += b[a[i] & 0xff];
  return s;
}

double
walk_stride2 (struct obj **a, long n)
{
  double s = 0;
  for (long i = 0; i < n; i += 2)
    {
      struct obj *p = a[i];
      s += p->a * p->b;
    }
  return s;
}

double
walk_manual (struct obj **a, long n)
{
  double s = 0;
  for (long i = 0; i < n; ++i)
    {
      __builtin_prefetch (a[i + 8]);
      struct obj *p = a[i];
      s += p->a * p->b;
    }
  return s;
}

double
walk_ptr (struct obj **a, struct obj **end)
{
  double s = 0;
  for (struct obj **q = a; q != end; ++q)
    {
      struct obj *p = *q;
      s += p->a * p->b;
    }
  return s;
}

double
walk_dw_ptr (struct obj **a, struct obj **end)
{
  double s = 0;
  struct obj **q = a;
  do
    {
      struct obj *p = *q;
      s += p->a * p->b;
    }
  while (++q < end);
  return s;
}

double
walk_dw_int (struct obj **a, long n)
{
  double s = 0;
  long i = 0;
  do
    {
      struct obj *p = a[i];
      s += p->a * p->b;
    }
  while (++i < n);
  return s;
}

double
walk_ptr_stride2 (struct obj **a, struct obj **end)
{
  double s = 0;
  for (struct obj **q = a; q != end; q += 2)
    {
      struct obj *p = q[1];
      s += p->a * p->b;
    }
  return s;
}
