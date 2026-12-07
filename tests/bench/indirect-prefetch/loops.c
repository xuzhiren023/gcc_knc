/* Keep these five loops in a separate translation unit from the caller.
   The first four use the types and iteration bounds of the G10 audit. */
double ind_sum(const double *x, const int *col, long n)
{
    double sum = 0;
    for (long i = 0; i < n; ++i)
        sum += x[col[i]];
    return sum;
}

long ind_isum(const long *x, const int *col, long n)
{
    long sum = 0;
    for (long i = 0; i < n; ++i)
        sum += x[col[i]];
    return sum;
}

void ind_copy(double *restrict y, const double *restrict x,
              const int *restrict col, long n)
{
    for (long i = 0; i < n; ++i)
        y[i] = x[col[i]];
}

void ind_inc(int *restrict x, const int *restrict col, long n)
{
    for (long i = 0; i < n; ++i)
        ++x[col[i]];
}

/* Probe the first bucket of a power-of-two hash table. */
long hash_probe(const int *x, const int *col, long n, unsigned mask)
{
    long matches = 0;
    for (long i = 0; i < n; ++i) {
        unsigned key = (unsigned)col[i];
        unsigned bucket = ((key ^ (key >> 16)) * 2654435761u) & mask;
        matches += (unsigned)x[bucket] == key;
    }
    return matches;
}
