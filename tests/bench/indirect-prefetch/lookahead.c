/* Explicit positive control for the address check and the card model.
   Compile separately so the automatic kernels in loops.c stay unmodified. */
long explicit_isum(const long *x, const int *col, long n)
{
    long sum = 0;
    for (long i = 0; i < n; ++i) {
        unsigned long last = (unsigned long)n - 1;
        unsigned long ahead = (unsigned long)i + 32;
        unsigned long next = ahead < last ? ahead : last;
        __builtin_prefetch(&x[col[next]], 0, 3);
        sum += x[col[i]];
    }
    return sum;
}
