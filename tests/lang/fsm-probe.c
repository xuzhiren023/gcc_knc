#define BODY(X) if (state) state = 0; else if ((X) == 92) state = 1; else if ((X) == 124) ++count;
unsigned long long count_ptr(const unsigned char *data, unsigned long n) {
  unsigned state = 0; unsigned long long count = 0;
  for (unsigned long i = 0; i < n; ++i) { BODY(data[i]) }
  return count;
}

