#define N (1L << 24)
double a[N], c[N];
void m11_c(void) { for (long j = 0; j < N; j++) c[j] = a[j]; }
