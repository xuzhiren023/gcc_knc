#define N (1L << 20)
float sa[N], sb[N];
void m16_c(void) { for (long i = 0; i < N; ++i) sb[i] = 2.0f * sa[i]; }
void m16_c_ptr(float *restrict yy, const float *restrict xx, float a, unsigned long n) {
  float *restrict y = __builtin_assume_aligned (yy, 64); const float *restrict x = __builtin_assume_aligned (xx, 64);
  for (unsigned long i = 0; i < n; ++i) y[i] = a * x[i]; }
void m16_c_plain(float *restrict y, const float *restrict x, float a, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = a * x[i]; }
