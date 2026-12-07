// S16-76: tools/phinix.py compares the compile summary with pass diagnostics.

void
fill (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed ^ (3u * i);
}

// Leave this loop to the vectorizer and array prefetch pass.
__attribute__ ((optimize ("tree-parallelize-loops=1"))) void
stream (float *restrict out, const float *restrict in, float a, unsigned long n)
{
  for (unsigned long i = 0; i < n; ++i)
    out[i] = a * in[i];
}

// Give the indexed prefetch pass one scalar loop with a read-only key stream.
__attribute__ ((optimize ("tree-parallelize-loops=1"))) void
indexed (double *restrict out, const double *restrict in,
         const int *restrict keys, long n)
{
#pragma GCC novector
  for (long i = 0; i < n; ++i)
    out[i] = in[keys[i]];
}

#ifdef PHINIX_FAST_PRAGMA
#pragma GCC optimize ("fast-math")
#endif

float
arithmetic (float a, float b, float c)
{
  return a * b + c;
}
