// options: -O3 -march=knc -ftree-parallelize-loops -mknc-adaptive-autopar -fno-tree-vectorize -fdump-tree-optimized=stderr -fopt-info-loop-all
// scan-work-guard costly_mix: 127, 4, [1-9]\d{2,}, 0\b
// scan-work-guard large_fill: 4194303, 8, [1-9]\d*, 0\b
// scan-output: optimized: .*128 iterations.*profitable with a ready team of [1-9]\d+ workers
// scan-output: missed: .*cheap_fill.*256 iterations.*insufficient estimated work
// scan-output: ^;; Function cheap_fill \((?:(?!^;; Function)[\s\S])*?^  (?:\*\w+|MEM\[[^\n]+\]) = [^;]+;
// scan-output-not: ^;; Function cheap_fill \((?:(?!^;; Function)[\s\S])*?GOMP_parallel \(

// Even a ready team costs more than these 256 independent word stores.
void
cheap_fill (unsigned long long *out)
{
  for (unsigned i = 0; i < 256; ++i)
    out[i] = i;
}

// Same stores as cheap_fill. Only the number of iterations changes.
void
large_fill (unsigned long long *out)
{
  for (unsigned i = 0; i < (1u << 22); ++i)
    out[i] = i;
}

// A ready team can repay dispatch in 128 iterations of this dependency chain.
// Expand the work in the body so parloops considers one ordinary inner loop.
#define MIX(x) ((x) = ((x) ^ ((x) >> 13)) * 2654435761u + seed)
#define MIX4(x) do { MIX (x); MIX (x); MIX (x); MIX (x); } while (0)
#define MIX16(x) do { MIX4 (x); MIX4 (x); MIX4 (x); MIX4 (x); } while (0)
#define MIX64(x) do { MIX16 (x); MIX16 (x); MIX16 (x); MIX16 (x); } while (0)

void
costly_mix (unsigned *out, unsigned seed)
{
  for (unsigned i = 0; i < 128; ++i)
    {
      unsigned x = i + seed;
      MIX64 (x);
      MIX64 (x);
      out[i] = x;
    }
}
