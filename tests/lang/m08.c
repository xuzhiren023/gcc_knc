void m08_c(float *restrict y, const float *restrict x, float a, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = a * x[i]; }
