// options: -O2 -march=knc -fsched-verbose=1 -fdump-rtl-sched2=/dev/stdout
// S16-44: an x87 arithmetic issue must occupy both issue pipes.  Match
// the reservation printed for the arithmetic itself, not nearby moves.
// scan-output: ^;;\s+\d+-->[^\n]*=[^\n]*\+[^\n]*:(?=[^\n]*knc-u)(?=[^\n]*knc-v)[^\n]*knc-fp
// scan-output: ^;;\s+\d+-->[^\n]*=[^\n]*\*[^\n]*:(?=[^,\n]*knc-u)(?=[^,\n]*knc-v)[^,\n]*knc-fp[^,\n]*,knc-fp

long double
x87_add (long double a, long double b)
{
  return a + b;
}

long double
x87_mul (long double a, long double b)
{
  return a * b;
}
