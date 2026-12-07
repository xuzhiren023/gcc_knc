// S16-42: an x87 call result is live only in the accumulator; stores made
// solely to spill its value around the call must not survive reload.
// Each x87 stack store in this fixture feeds a later load, add or broadcast
// of the same slot. Match the operand so frame offsets can change.
// options: -O3 -march=knc -mfpmath=387 -ffp-contract=off
// scan-asm-func call_chain: \bcall\b
// scan-asm-func call_chain: \A(?![\s\S]*^[ \t]*fstp?l[ \t]+(-?\d*\(%r(?:sp|bp)\))[ \t]*$(?![\s\S]*^[ \t]*(?:fldl|faddl|vbroadcastsd)[ \t]+\1(?:[ \t]*,|[ \t]*$)))

static __attribute__((noinline)) double
square_plus_one (double x)
{
  return x * x + 1.0;
}

double
call_chain (const double *a, long n)
{
  double sum = 0.0;
  for (long i = 0; i < n; ++i)
    sum += square_plus_one (a[i]);
  return sum;
}
