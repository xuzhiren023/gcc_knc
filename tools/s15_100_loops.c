typedef double v8df __attribute__((vector_size(64)));

// One denominator per row. The caller chooses the active row length.
void invariant(unsigned n, double d, const double *restrict a, double *restrict q)
{
    for (unsigned i = 0; i < n; ++i)
        q[i] = a[i] / d;
}

// The same operation after the vectorizer has chosen eight FP64 lanes.
void packed(unsigned n, const v8df *d, const v8df *restrict a, v8df *restrict q)
{
    if (n == 0)
        return;
    v8df divisor = *d;
    for (unsigned i = 0; i < n; ++i)
        q[i] = a[i] / divisor;
}

void changing(unsigned n, const v8df *d, const v8df *restrict a, v8df *restrict q)
{
    for (unsigned i = 0; i < n; ++i)
        q[i] = a[i] / d[i];
}
