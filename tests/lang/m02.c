void m02_c(unsigned *out, unsigned n, unsigned seed) { for (unsigned i = 0; i < n; ++i) out[i] = seed ^ (3u * i); }
