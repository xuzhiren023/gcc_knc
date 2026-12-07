long from_start(const long *x, const int *col, unsigned long start, unsigned long n)
{
    long sum = 0;
    for (unsigned long i = start; i < n; ++i)
        sum += x[col[i]];
    return sum;
}

long embedded(const long *x, const int *col, long n, long salt)
{
    long sum = 0;
    for (long i = 0; i < n; ++i)
        sum += x[col[i]];
    return sum ^ salt;
}
