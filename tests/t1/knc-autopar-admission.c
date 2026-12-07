// options: -O3 -march=knc -ftree-parallelize-loops -mknc-adaptive-autopar -fno-tree-vectorize -DLAST_SMALL=32431
// options: -O3 -march=knc -ftree-parallelize-loops -mknc-adaptive-autopar -fno-tree-vectorize --param=knc-autopar-admit-ns=211351450 -DLAST_SMALL=137020544
// scan-asm-admission variable_fill: 3243[012]|13702054[345]
// scan-asm-func last_serial: \A(?![\s\S]*\b(?:callq?\b|GOMP_|omp_))[\s\S]*\bmovq\s+%\w+,\s*[^%\n]*\(
// scan-asm-func first_admitted: \b__knc_autopar_choose_v4\b
// scan-asm-func first_admitted: \b__knc_GOMP_parallel\b
// scan-asm-func unknown_inner: \b__knc_autopar_choose_v4\b
// scan-asm-func csr_last_serial: \A(?![\s\S]*\b(?:callq?\b|GOMP_|omp_))[\s\S]*\bmovl\s+%\w+,\s*[^%\n]*\(
// scan-asm-func csr_first_admitted: \b__knc_autopar_choose_v4\b
// scan-asm-func csr_first_admitted: \b__knc_GOMP_parallel\b
// scan-asm-func csr_issue_last_serial: \A(?![\s\S]*\b(?:callq?\b|GOMP_|omp_))[\s\S]*\bmovl\s+%\w+,\s*[^%\n]*\(
// scan-asm-func csr_issue_first_admitted: \b__knc_autopar_choose_v4\b
// scan-asm-func csr_issue_first_admitted: \b__knc_GOMP_parallel\b

/* The S16-102 stream price for one 8-byte store is 154248 hundredths
   of a ps. LAST_SMALL is floor(H_ns * 100000 / 154248) for each build.
   The compare can use trips or the latch and either adjacent endpoint. */
static inline __attribute__ ((always_inline)) void
fill (unsigned long long *out, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = i;
}

void
variable_fill (unsigned long long *out, unsigned n)
{
  fill (out, n);
}

void
last_serial (unsigned long long *out)
{
  fill (out, LAST_SMALL);
}

void
first_admitted (unsigned long long *out)
{
  fill (out, LAST_SMALL + 1);
}

/* A short outer loop can still be expensive. Only the outer iterations are
   independent, and their full cost is unknown until lengths are read. */
void
unknown_inner (unsigned *restrict out, const unsigned *length)
{
  for (unsigned i = 0; i < 256; ++i)
    {
      unsigned x = i;
      for (unsigned j = 0; j < length[i]; ++j)
	x = (x ^ (x >> 13)) * 2654435761u;
      out[i] = x;
    }
}

/* A gather costs 45,084 ps per entry across the entire row span. */
#if LAST_SMALL == 32431
#define LAST_ENTRY 1109
#else
#define LAST_ENTRY 4687948
#endif

static inline __attribute__ ((always_inline)) void
csr (unsigned *restrict out, const unsigned *offsets, unsigned rows,
     const unsigned *v, const unsigned *col, const unsigned *x)
{
  for (unsigned r = 0; r < rows; ++r)
    {
      unsigned sum = 0;
      for (unsigned j = offsets[r]; j < offsets[r + 1]; ++j)
        sum += v[j] * x[col[j]];
      out[r] = sum;
    }
}

void
csr_last_serial (unsigned *restrict out, const unsigned *v,
                 const unsigned *col, const unsigned *x)
{
  static const unsigned offsets[257] = { [255] = 500, [256] = LAST_ENTRY };
  csr (out, offsets, 256, v, col, x);
}

void
csr_first_admitted (unsigned *restrict out, const unsigned *v,
                    const unsigned *col, const unsigned *x)
{
  static const unsigned offsets[257] = { [255] = 500, [256] = LAST_ENTRY + 1 };
  csr (out, offsets, 256, v, col, x);
}

/* The 500 entries cost 22,542 ns in gather time, below both values of H.
   Issue costs 1,616 ps per instruction, with 14 instructions per row and
   13 per entry. The dependency chain costs 3 issue intervals per row.
   LAST_ROW is floor ((floor (H_ns * 1000 / 1616) - 500 * 13) / 14).  */
#if LAST_SMALL == 32431
#define LAST_ROW 1746
#else
#define LAST_ROW 9341449
#endif

static const unsigned issue_offsets[LAST_ROW + 2] = {
  [LAST_ROW - 1] = 100, [LAST_ROW] = 500, [LAST_ROW + 1] = 500
};

void
csr_issue_last_serial (unsigned *restrict out, const unsigned *v,
                       const unsigned *col, const unsigned *x)
{
  csr (out, issue_offsets, LAST_ROW, v, col, x);
}

void
csr_issue_first_admitted (unsigned *restrict out, const unsigned *v,
                          const unsigned *col, const unsigned *x)
{
  csr (out, issue_offsets, LAST_ROW + 1, v, col, x);
}
