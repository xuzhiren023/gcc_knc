// options: -O3 -march=knc -ftree-parallelize-loops -mknc-adaptive-autopar -fno-tree-vectorize -fdump-tree-optimized=stderr -fopt-info-loop-missed
// Check that parloops prices the outer rows of both functions.
// scan-output: ^;; Function csr_rows \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4 \(255,
// scan-output: ^;; Function sibling_rows \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4 \(127,

// The chooser must receive tail + 1009, either folded or computed from
// row_offset[4] (37) and row_offset[260] (1046 + tail).
// scan-output: ^;; Function csr_rows \((?:(?:(?!^;; Function)[\s\S])*?^  (?P<tail>\w+) = \([^()\n]+\) tail_\d+\(D\);(?:(?!^;; Function)[\s\S])*?^  (?P<folded>\w+) = (?P=tail) \+ 1009;|(?:(?!^;; Function)[\s\S])*?^  row_offset\[4\] = 37;(?:(?!^;; Function)[\s\S])*?^  (?P<input>\w+) = \([^()\n]+\) tail_\d+\(D\);(?:(?!^;; Function)[\s\S])*?^  (?P<end>\w+) = (?P=input) \+ 1046;(?:(?!^;; Function)[\s\S])*?^  row_offset\[260\] = (?P=end);(?:(?!^;; Function)[\s\S])*?^  <bb \d+>[^\n]*\n(?=(?:(?!^  <bb |^;; Function)[\s\S])*?^  (?P<lo>\w+) = MEM\[\([^()\n]+\)&row_offset \+ 32B\];)(?=(?:(?!^  <bb |^;; Function)[\s\S])*?^  (?P<hi>\w+) = MEM\[\([^()\n]+\)&row_offset \+ 2080B\];)(?:(?!^  <bb |^;; Function)[\s\S])*?^  (?P<max>\w+) = MAX_EXPR <(?:(?P=lo), (?P=hi)|(?P=hi), (?P=lo))>;(?:(?!^  <bb |^;; Function)[\s\S])*?^  (?P<span>\w+) = (?P=max) - (?P=lo);)(?:(?!^;; Function)[\s\S])*?^  \w+ = __knc_autopar_choose_v4 \(255, \d+, \d+, \d+, 2, (?(folded)(?P=folded)|(?P=span)), [1-9]\d*, \d+, \d+, &__knc_autopar_site\.\d+\)
void
csr_rows (unsigned *restrict out, const unsigned *values,
          const unsigned *column, const unsigned *x, unsigned short tail)
{
  const unsigned long long row_offset[261] = {
    [0 ... 3] = 19, [4 ... 64] = 37, [65 ... 192] = 394,
    [193 ... 259] = 971, [260] = 1046ULL + tail
  };
  for (unsigned row = 4; row < 260; ++row)
    {
      unsigned sum = 0;
      for (unsigned long long k = row_offset[row]; k < row_offset[row + 1]; ++k)
        sum += values[k] * x[column[k]];
      out[row] = sum;
    }
}

// Each row fills its scratch prefix, then consumes a separately sized prefix.
// Both column loops carry state between iterations. Rows are independent.
// The compute request must use the sum of two variable issue terms as its
// per-row inner work, with unit weight. Trace each width into that same sum.
// scan-output: ^  (\w+) = \([^()\n]+\) left_\d+\(D\);[\s\S]*?^  (\w+) = \1 (?:\*|<<) [1-9]\d*;[\s\S]*?^  (\w+) = (?:\2 \+ \w+|\w+ \+ \2);[\s\S]*?__knc_autopar_choose_v4 \(127, \d+, \d+, \d+, 0, \3, 1, \d+, \d+, &__knc_autopar_site\.\d+\)
// scan-output: ^  (\w+) = \([^()\n]+\) right_\d+\(D\);[\s\S]*?^  (\w+) = \1 (?:\*|<<) [1-9]\d*;[\s\S]*?^  (\w+) = (?:\2 \+ \w+|\w+ \+ \2);[\s\S]*?__knc_autopar_choose_v4 \(127, \d+, \d+, \d+, 0, \3, 1, \d+, \d+, &__knc_autopar_site\.\d+\)
void
sibling_rows (unsigned (*out)[128 * 256], int left, int right)
{
  unsigned scratch[256];
  if (right <= 0 || right > left || left > 256)
    return;
  for (int row = 0; row < 128; ++row)
    {
      unsigned state = row;
      int j = 0;
      do
        {
          state = state * 33u + j;
          scratch[j] = state;
        }
      while (++j != left);
      j = 0;
      do
        {
          state = (state >> 1) ^ scratch[j];
          (*out)[row * 256 + j] = state;
        }
      while (++j != right);
    }
}

// Only the output is restrict. The nonempty check and nesting probe
// must precede the bound loads.
// scan-output: ^;; Function csr_pointer \((?:(?!^;; Function|\boffsets_\d+\(D\))[\s\S])*?^  if \(n_\d+\(D\) > 0\)\n(?:(?!^;; Function|\boffsets_\d+\(D\))[\s\S])*?^  \w+ = __knc_omp_in_parallel \(\);
// The selector must receive max(offsets[n], offsets[0]) - offsets[0].
// scan-output: ^;; Function csr_pointer \((?:(?!^;; Function)[\s\S])*?^  (?P<n>\w+) = \(unsigned int\) n_\d+\(D\);(?:(?!^;; Function)[\s\S])*?^  (?P<lo>\w+) = (?:\*|MEM\[[^]\n]*?)(?P<base>offsets_\d+\(D\))\]?;\n(?:  \w+ = [^\n]+;\n)*?  (?P<size>\w+) = \(sizetype\) (?P=n);\n  (?P<bytes>\w+) = (?P=size) \* 4;\n  (?P<ptr>\w+) = (?P=base) \+ (?P=bytes);\n  (?P<hi>\w+) = (?:\*|MEM\[[^]\n]*?)(?P=ptr)\]?;\n  (?P<max>\w+) = MAX_EXPR <(?:(?P=hi), (?P=lo)|(?P=lo), (?P=hi))>;\n  (?P<top>\w+) = \([^)]+\) (?P=max);\n  (?P<bottom>\w+) = \([^)]+\) (?P=lo);\n  (?P<span>\w+) = (?P=top) - (?P=bottom);\n  \w+ = __knc_autopar_choose_v4 \([^,\n]+, \d+, \d+, 0, 2, (?P=span),
void
csr_pointer (int n, const int *offsets, const int *column, const int *values,
             const int *x, int *restrict out)
{
  for (int row = 0; row < n; ++row)
    {
      int sum = 0;
      for (int k = offsets[row]; k < offsets[row + 1]; ++k)
        sum += values[k] * x[column[k]];
      out[row] = sum;
    }
}

// The rows are independent, but the table is written in the loop.
// scan-output: ^;; Function csr_writes_offsets \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4 \(255, \d+, \d+, 0, 5, 0,
extern int row_offsets[856];
extern unsigned values[], column[], x[];
void
csr_writes_offsets (void)
{
  for (unsigned row = 0; row < 256; ++row)
    {
      unsigned sum = 0;
      for (int k = row_offsets[row]; k < row_offsets[row + 1]; ++k)
        sum += values[k] * x[column[k]];
      row_offsets[600 + row] = sum;
    }
}

// The remaining-use count changes, but even ready dispatch costs too much.
// scan-output: missed: repeated_tiny: 64 iterations, insufficient estimated work for dispatch
void
repeated_tiny (float *restrict a, const float *restrict b)
{
  for (int t = 0; t < 1000; ++t)
    {
      for (int i = 0; i < 64; ++i)
        a[i] = a[i] * b[i] + 1.0f;
      a[t & 63] += 1.0f;
    }
}
