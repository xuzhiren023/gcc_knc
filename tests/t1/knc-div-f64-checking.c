/* S16-75: FP64 vector division emits a shift with a literal count.  The
   scheduler must be able to query its latency with operand checking on.  */
// options: -O2 -march=knc -fchecking=2

typedef double v8df __attribute__ ((vector_size (64)));

void
div_f64 (v8df *out, const v8df *a, const v8df *b)
{
  *out = *a / *b;
}
