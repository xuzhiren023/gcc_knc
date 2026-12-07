#define N 512
void m18_c(double b[N][N], const double a[N][N]) { for (int t = 0; t < N; t++) for (int r = 0; r < N; r++) for (int s = 0; s < N; s++) b[r][s] += a[r][t] * a[s][t]; }
