// S16-103: both loop shapes must pass the selected workers and placement to the fork.
// options: -O3 -march=knc -ftree-parallelize-loops -mknc-adaptive-autopar -fdump-tree-optimized=stderr
// stream_add forks complete groups of eight doubles. Each group reads two vectors and writes one.
// scan-output: ^;; Function stream_add \((?:(?!^;; Function)[\s\S])*?^  ([\w.]+) = n_\d+\(D\) >> 3;(?:(?!^;; Function)[\s\S])*?^  (\w+) = \1 \+ 4294967295;(?:(?!^;; Function)[\s\S])*?^  (\w+) = \([^)]+\) \2;(?:(?!^;; Function)[\s\S])*?^  (\w+) = __knc_autopar_choose_v4 \(\3, 192, 10, 0, 1, 0, 0, \d+, 24, &__knc_autopar_site\.\d+\);(?:(?!^;; Function)[\s\S])*?^  (\w+) = \(unsigned int\) \4;(?:(?!^;; Function)[\s\S])*?if \(\5 > 1\)(?:(?!^;; Function)[\s\S])*?__knc_GOMP_parallel \(stream_add\._loopfn\.\d+, [^,]+, \5, \w+\);
// scan-output: ^;; Function compute_mix \((?:(?!^;; Function)[\s\S])*?^  (\w+) = n_\d+\(D\) \+ 4294967295;(?:(?!^;; Function)[\s\S])*?^  (\w+) = \([^)]+\) \1;(?:(?!^;; Function)[\s\S])*?^  (\w+) = __knc_autopar_choose_v4 \(\2, 4, 21, 0, 0, 0, 0, \d+, 199, &__knc_autopar_site\.\d+\);(?:(?!^;; Function)[\s\S])*?^  (\w+) = \(unsigned int\) \3;(?:(?!^;; Function)[\s\S])*?if \(\4 > 1\)(?:(?!^;; Function)[\s\S])*?__knc_GOMP_parallel \(compute_mix\._loopfn\.\d+, [^,]+, \4, \w+\);
// scan-output: ^;; Function compute_mix \((?:(?!^;; Function)[\s\S])*?^  (\w+) = __knc_autopar_choose_v4 \([^;]+\);(?:(?!^;; Function)[\s\S])*?^  (\w+) = \1 >> 32;\s*(\w+) = \(unsigned int\) \2;(?:(?!^;; Function)[\s\S])*?__knc_GOMP_parallel \(compute_mix\._loopfn\.\d+, [^,]+, \w+, \3\);

void
stream_add (double *restrict out, const double *a, const double *b,
            unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = a[i] + b[i];
}

void
compute_mix (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    {
      unsigned x = seed + i;
      x = (x * x + seed) ^ (x >> 7);
      x = (x * x + i) ^ (x >> 9);
      x = (x * x + seed) ^ (x >> 11);
      out[i] = x * x + i;
    }
}
