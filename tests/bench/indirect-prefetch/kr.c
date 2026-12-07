/* Compile as GNU C11. The caller promotes f to double at this boundary. */
#ifdef ANSI_FLOAT
float kr(const float *x, const int *col, long n, float f)
#else
#ifndef LOCAL_ARG
#define LOCAL_ARG float
#endif
#ifdef PRIOR_PROTOTYPE
float kr(const float *, const int *, long, double);
#endif
float kr(x, col, n, f)
    const float *x;
    const int *col;
    long n;
    LOCAL_ARG f;
#endif
{
    float sum = 0;
    for (long i = 0; i < n; ++i)
        sum += x[col[i]] * f;
    return sum;
}

#ifndef ANSI_FLOAT
int main(void)
{
    float (*volatile call)() = kr;
    const float x[] = {1.0f};
    const int col[] = {0};
    return call(x, col, 1L, 2.0f) != 2.0f;
}
#endif
