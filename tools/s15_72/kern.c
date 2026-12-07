/* S15-72 reproducer: one "step" of a small implicit ODE solver, written
   for this ticket (not taken from any test unit).  Several N-length
   loops and one triangular NQ*N predictor per call, as a multistep
   solver does per step: error weights, predictor, copy, axpy, weighted
   max-norm, scale, retract.  The pointers are not restrict, so the
   vectorizer versions some loops for aliasing.  */
#include <math.h>

double
step (int n, int nq, double *yh, int nyh, double *y, double *acor,
      double *ewt, double r, double el0, double rtol, double atol)
{
  int i, j, i1, nqnyh = nq * nyh;

  for (i = 0; i < n; i++)		/* error weights */
    ewt[i] = rtol * fabs (y[i]) + atol;

  i1 = nqnyh;				/* predictor: Pascal triangle */
  for (j = 0; j < nq; j++)
    {
      i1 -= nyh;
      for (i = i1; i < nqnyh; i++)
	yh[i] += yh[i + nyh];
    }

  for (i = 0; i < n; i++)		/* copy */
    y[i] = yh[i];

  for (i = 0; i < n; i++)		/* axpy */
    y[i] = y[i] + el0 * acor[i];

  double vm = 0.0;			/* weighted max-norm */
  for (i = 0; i < n; i++)
    vm = fmax (vm, fabs (acor[i]) * ewt[i]);

  for (i = 0; i < n; i++)		/* scale and unscale */
    acor[i] *= r;
  for (i = 0; i < n; i++)
    acor[i] *= 1.0 / r;

  i1 = nqnyh;				/* retract the predictor */
  for (j = 0; j < nq; j++)
    {
      i1 -= nyh;
      for (i = i1; i < nqnyh; i++)
	yh[i] -= yh[i + nyh];
    }
  return vm;
}
