unsigned long long m01_c(const unsigned char *data, unsigned long n) {
  unsigned state = 0; unsigned long long count = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state) state = 0; else if (data[i] == 92) state = 1; else if (data[i] == 124) ++count;
  return count;
}
