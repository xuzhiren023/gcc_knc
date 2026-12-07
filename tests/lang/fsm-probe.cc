#define BODY(X) if (state) state = 0; else if ((X) == 92) state = 1; else if ((X) == 124) ++count;
unsigned long long count_ptr(const unsigned char *data, unsigned long n) {
  unsigned state = 0; unsigned long long count = 0;
  for (unsigned long i = 0; i < n; ++i) { BODY(data[i]) }
  return count;
}
struct Str { const unsigned char *p; unsigned long n; unsigned long size() const { return n; } unsigned char operator[](unsigned long i) const { return p[i]; } };
unsigned long long count_str(const Str &s) {
  unsigned state = 0; unsigned long long count = 0;
  for (unsigned long i = 0; i < s.size(); ++i) { BODY(s[i]) }
  return count;
}
template <class It> unsigned long long count_it(It b, It e) {
  unsigned state = 0; unsigned long long count = 0;
  for (; b != e; ++b) { BODY(*b) }
  return count;
}
template unsigned long long count_it<const unsigned char *>(const unsigned char *, const unsigned char *);
