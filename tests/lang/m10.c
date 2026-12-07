float fmaxf(float, float);
void m10_c(float *restrict z, const float *restrict x, const float *restrict y, unsigned long n) { for (unsigned long i = 0; i < n; ++i) z[i] = fmaxf(x[i], y[i]); }
