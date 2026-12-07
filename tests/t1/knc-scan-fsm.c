// options: -mphinix -mknc-card=7120 -fdump-tree-optimized=stderr
// scan-output: ^;; Function count_unescaped \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4 \((?:(?!^;; Function)[\s\S])*?__knc_scan \([^,]+, count_unescaped\._loopfn\.\d+, 0B,
// scan-output: ^;; Function unescaped_positions \((?:(?!^;; Function)[\s\S])*?__knc_scan \([^,]+, unescaped_positions\._loopfn\.\d+, unescaped_positions\._loopfn\.\d+,
// scan-output-not: ^;; Function written_input \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function overlapping_output \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function bounded_writer \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function call_then_count \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function narrow_index \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function cond_load \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function counter_wrap\._loopfn\.
// scan-output-not: ^;; Function index_wrap\._loopfn\.
// scan-output-not: ^;; Function partial_increment \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function wrapping_short\._loopfn\.
// scan-output-not: ^;; Function wide_counter \((?:(?!^;; Function)[\s\S])*?__knc_scan \(

/* S16-253: a serial byte scan carrying only a small explicit state, the
   index and one counter is lowered to outlined count and ordered-emit
   workers (S16-252's escape/quote scanner shape, unchanged C).  The card
   test knc-scan-fsm-card.c includes this file.  */

unsigned long long
count_unescaped (const unsigned char *data, unsigned long n)
{
  unsigned state = 0;
  unsigned long long count = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      ++count;
  return count;
}

unsigned long
unescaped_positions (const unsigned char *data, unsigned long n, unsigned *out)
{
  unsigned state = 0;
  unsigned long k = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      out[k++] = i;
  return k;
}

/* Negatives: the scan writes its input; the ordered output is the input.  */
unsigned long
written_input (unsigned char *data, unsigned long n)
{
  unsigned state = 0;
  unsigned long count = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      ++count, data[i] = ' ';
  return count;
}

unsigned long
overlapping_output (unsigned char *data, unsigned long n)
{
  unsigned state = 0;
  unsigned long k = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      data[k++] = (unsigned char) i;
  return k;
}

/* Review negatives: the counter bounds the writes; a call is followed by a
   plain assignment in its block; a narrow output index wraps.  */
unsigned long
bounded_writer (const unsigned char *data, unsigned long n, unsigned *out, unsigned long cap)
{
  unsigned state = 0;
  unsigned long k = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|' && k < cap)
      out[k++] = i;
  return k;
}

unsigned long
call_then_count (const unsigned char *data, unsigned long n, void (*mark) (unsigned long))
{
  unsigned state = 0;
  unsigned long count = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      mark (i), ++count;
  return count;
}

unsigned
narrow_index (const unsigned char *data, unsigned long n, unsigned *out)
{
  unsigned state = 0;
  unsigned char k = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      out[k++] = i;
  return k;
}

/* Second review: a load done only in state 0 (reading past a NUL); a narrow
   counter and a narrow != index starting high wrap; the store's increment is
   skipped on some paths.  */
unsigned long
cond_load (const unsigned char *data, unsigned long n)
{
  unsigned state = 0;
  unsigned long k = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state == 0)
      {
	if (data[i] == 0)
	  state = 1;
	else
	  ++k;
      }
  return k;
}

unsigned short
counter_wrap (const unsigned char *data, unsigned short n, unsigned *out)
{
  unsigned state = 0;
  unsigned short k = 65000;
  for (unsigned short i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      out[k++] = i;
  return k;
}

unsigned long
index_wrap (const unsigned char *data, unsigned short e, unsigned *out)
{
  unsigned state = 0;
  unsigned long k = 0;
  for (unsigned short i = 65000; i != e; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      out[k++] = i;
  return k;
}

unsigned long
partial_increment (const unsigned char *data, unsigned long n, unsigned *out)
{
  unsigned state = 0;
  unsigned long k = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      {
	unsigned long t = k + 1;
	out[k] = i;
	if (i & 1)
	  k = t;
	else if (i % 1000)
	  k = t, state = 1;
      }
  return k;
}

/* Third review: a signed narrow index wraps when overflow is defined; task
   words are 64 bits, so a wider counter would be truncated.  */
__attribute__ ((optimize ("wrapv"))) unsigned long
wrapping_short (const unsigned char *data, short e)
{
  unsigned state = 0;
  unsigned long k = 0;
  for (short i = 32000; i != e; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      ++k;
  return k;
}

unsigned __int128
wide_counter (const unsigned char *data, unsigned long n, unsigned __int128 k)
{
  unsigned state = 0;
  for (unsigned long i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      ++k;
  return k;
}
