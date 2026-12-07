void m19_c(const float *restrict a, const float *restrict b, float *restrict c) {
  for (int i = 0; i < 4; ++i) for (int j = 0; j < 4; ++j) { float s = 0; for (int k = 0; k < 4; ++k) s += a[i*4+k] * b[k*4+j]; c[i*4+j] = s; } }
