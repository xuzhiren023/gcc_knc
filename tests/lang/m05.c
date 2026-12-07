void m05_c(float *restrict y, const float *restrict x, const int *restrict idx, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = x[idx[i]]; }
