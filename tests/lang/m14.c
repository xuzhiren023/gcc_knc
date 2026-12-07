void m14_c(double *c, int rows, int stride, int extent) { for (int i = 0; i < rows; ++i) for (int j = 0; j < extent; ++j) c[i * stride + j] = (double) i; }
