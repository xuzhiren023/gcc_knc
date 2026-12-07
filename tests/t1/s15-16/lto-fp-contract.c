/* S15-16: an LTO link must not contract code compiled -ffp-contract=off
   after the inliner moves it into a caller built with the default
   (-ffp-contract=fast).  Built twice by tools/check.py --lto-fp-contract:
   -DSTRICT_UNIT with -ffp-contract=off, then without it, both -flto.
   Scalar double on KNC is x87, so the only FMA possible is the vector
   vfmadd of the vectorized loop.  */

void axpy_strict (double *restrict, const double *restrict, const double *, int);
void axpy_default (double *restrict, const double *restrict, const double *, int);

#define AXPY_BODY                       \
  double a = *pa;                       \
  for (int i = 0; i < n; i++)           \
    y[i] = a * x[i] + y[i];

#ifdef STRICT_UNIT

void
axpy_strict (double *restrict y, const double *restrict x, const double *pa, int n)
{
  AXPY_BODY
}

#else

void
axpy_default (double *restrict y, const double *restrict x, const double *pa, int n)
{
  AXPY_BODY
}

/* The caller does FP math of its own (both inline summaries have FP
   expressions).  */
__attribute__ ((noinline)) double
strict_into_fp_caller (double *restrict y, const double *restrict x,
                       const double *pa, int n)
{
  axpy_strict (y, x, pa, n);
  return y[0] * 0.5;
}

/* The caller has no FP expressions, so inlining would hand it the callee's
   FP flags.  */
__attribute__ ((noinline)) void
strict_into_plain_caller (double *restrict y, const double *restrict x,
                          const double *pa, int n)
{
  axpy_strict (y, x, pa, n);
}

/* Control: default code in a default caller is still contracted, so the
   scan can see an FMA when one is there.  */
__attribute__ ((noinline)) void
default_into_caller (double *restrict y, const double *restrict x,
                     const double *pa, int n)
{
  axpy_default (y, x, pa, n);
}

#endif
