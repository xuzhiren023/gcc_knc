#include <vector>
#include <algorithm>
#include <numeric>
#include <cmath>
#include <array>
#include <string>
#include <string_view>
#include <cstdint>
#include <cstddef>
extern "C" {
#define BODY(X) if (state) state = 0; else if ((X) == 92) state = 1; else if ((X) == 124) ++count;
struct Str { const unsigned char *p; unsigned long n; unsigned long size() const { return n; } unsigned char operator[](unsigned long i) const { return p[i]; } };
extern "C++" { template <class It> static unsigned long long count_it(It b, It e) { unsigned state = 0; unsigned long long count = 0; for (; b != e; ++b) { BODY(*b) } return count; } }
unsigned long long m01_ptr(const unsigned char *data, unsigned long n) { unsigned state = 0; unsigned long long count = 0; for (unsigned long i = 0; i < n; ++i) { BODY(data[i]) } return count; }
unsigned long long m01_str(const Str &s) { unsigned state = 0; unsigned long long count = 0; for (unsigned long i = 0; i < s.size(); ++i) { BODY(s[i]) } return count; }
unsigned long long m01_iter(const unsigned char *b, const unsigned char *e) { return count_it(b, e); }
unsigned long long m01_vecit(const std::vector<unsigned char> &v) { return count_it(v.begin(), v.end()); }
unsigned long long m01_vecidx(const std::vector<unsigned char> &v) { unsigned state = 0; unsigned long long count = 0; for (std::size_t i = 0; i < v.size(); ++i) { BODY(v[i]) } return count; }
unsigned long long m01_rangefor(const std::vector<unsigned char> &v) { unsigned state = 0; unsigned long long count = 0; for (unsigned char c : v) { BODY(c) } return count; }
unsigned long long m01_string(const std::string &s) { unsigned state = 0; unsigned long long count = 0; for (std::size_t i = 0; i < s.size(); ++i) { BODY(s[i]) } return count; }
unsigned long long m01_sview(std::string_view s) { unsigned state = 0; unsigned long long count = 0; for (char c : s) { BODY(c) } return count; }
unsigned long long m01_foreach(const std::vector<unsigned char> &v) { unsigned state = 0; unsigned long long count = 0; std::for_each(v.begin(), v.end(), [&](unsigned char c) { BODY(c) }); return count; }
}
