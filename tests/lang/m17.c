void m17_c(float *restrict y, const float *restrict x, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = x[n - 1 - i]; }
