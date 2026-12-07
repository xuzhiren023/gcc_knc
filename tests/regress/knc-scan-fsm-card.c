#define _GNU_SOURCE
/* S16-253 runtime exactness of the T1 scan kernels, -mphinix, once per width:
   GOMP_KNC_SCAN_WORKERS=1 (generated worker alone), =N (N chunks; planted state
   changes on each chunk boundary byte), unset (selector), KNC_SCAN_ONE_CPU (selector
   on one CPU: S16-253 width 1, nest width 0).  The reference counts the backslash-run
   parity, a form the pass rejects.  Prints "S16-253 SCAN PASS" or FAILs.  */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <sched.h>

extern unsigned __knc_scan_workers (void);

#include "../t1/knc-scan-fsm.c"
#include "../t1/knc-scan-nest.c"

__attribute__ ((noipa)) static unsigned long
reference (const unsigned char *data, unsigned long n, unsigned *out)
{
  unsigned long run = 0, k = 0;
  for (unsigned long i = 0; i < n; ++i)
    {
      if (data[i] == '|' && run % 2 == 0)
	out[k++] = i;
      run = data[i] == '\\' ? run + 1 : 0;
    }
  return k;
}

/* A narrow counter: a high start must keep the serial loop (run-time guard).  */
__attribute__ ((noipa)) static unsigned short
short_positions (const unsigned char *data, unsigned short n, unsigned *out, unsigned short k)
{
  unsigned state = 0;
  for (unsigned short i = 0; i < n; ++i)
    if (state)
      state = 0;
    else if (data[i] == '\\')
      state = 1;
    else if (data[i] == '|')
      out[k++] = i;
  return k;
}

static int failures;

static void
check (int ok, const char *what, unsigned long n, long wanted)
{
  unsigned width = __knc_scan_workers ();
  if (!ok || (wanted >= 0 ? width != wanted : wanted == -1 && !width))
    printf ("FAIL %s n=%lu width=%u%s\n", what, n, width, ok ? "" : " value"), ++failures;
}

/* S16-262: the nest's semantics with every byte read through a call, a form
   the pass rejects.  */
__attribute__ ((noipa)) static unsigned
byte_at (const unsigned char *b, unsigned i)
{
  return b[i];
}

__attribute__ ((noipa)) static unsigned
nest_reference (const unsigned char *b, unsigned len, unsigned *out, int *error)
{
  unsigned i = 0, *next = out;
  int err = 0, unclosed = 0;
  struct scanner t;
  scanner_init (&t, b, len, out);
  for (; i < len; i++)
    {
      while (i < len && (t.table[byte_at (b, i)] & SPACE))
	i++;
      if (i >= len)
	break;
      unsigned c = byte_at (b, i);
      *next++ = i;
      if (c == '"')
	{
	  for (i++; i < len;)
	    {
	      c = byte_at (b, i);
	      if (c == '"')
		break;
	      if (c == '\\')
		i += 2;
	      else if (c >= 0x80)
		{
		  unsigned n = !(c & 0x40) ? 1 : !(c & 0x20) ? 2 : !(c & 0x10) ? 3 : 4, k = 1;
		  while (k < n && i + k < len && (byte_at (b, i + k) & 0xc0) == 0x80)
		    k++;
		  if (n == 1 || k < n)
		    err = 11, n = 1;
		  i += n;
		}
	      else
		err = c < 0x20 ? 14 : err, i++;
	    }
	  if (i >= len)
	    {
	      unclosed = 1;
	      break;
	    }
	}
      else if (!(t.table[c] & OPERATOR))
	while (i + 1 < len && !(t.table[byte_at (b, i + 1)] & (SPACE | OPERATOR))
	       && byte_at (b, i + 1) != '"')
	  i++;
    }
  *error = err + unclosed;
  return next - out;
}

/* Valid JSON-like tokens; near every boundary of W chunks over [0, N - D), a
   planted state (in a string, on a backslash, in a 2-4 byte UTF-8 character,
   in a primitive, in whitespace); at ERR if nonzero a control byte in a string.  */
static void
nest_text (unsigned char *d, unsigned long n, unsigned plant, unsigned long err, unsigned long long seed)
{
  static const char *tok[] = { "{", "}", "[", "]", ":", ",", " ", "\n  ", "12345", "true",
			       "\"name\"", "\"a\\\"b\\\\\"", "\"caf\xc3\xa9\"",
			       "\"\xe2\x82\xac\xf0\x9f\x98\x80x\"", "-0.5e3" };
  static const char *at[] = { "\"abcdefgh\"", "\"ab\\\"cdef\"", "\"\xf0\x9f\x98\x80\"",
			      "\"x\xf0\x9f\x98\x80\"", "\"xy\xf0\x9f\x98\x80\"",
			      "\"\xe2\x82\xac\"", ",12345678", "      ,", "\"\\\\\"," };
  unsigned c = 1;
  for (unsigned long i = 0; i < n;)
    {
      unsigned long b = c < plant && n > 4096 ? (n - 12) * c / plant - 3 : n;
      const char *t = err && err <= b ? "\"a\x01" "b\"" : at[c % 9];
      b = err && err <= b ? err : b;
      if (i + 16 > b && b < n)
	{
	  memset (d + i, ' ', b > i ? b - i : 0), i = b > i ? b : i;
	  c += b != err, err = b == err ? 0 : err;
	}
      else
	{
	  seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
	  t = tok[(seed >> 33) % 15];
	}
      unsigned long l = strlen (t);
      memcpy (d + i, i + l <= n ? t : "            ", i + l <= n ? l : n - i);
      i += i + l <= n ? l : n - i;
    }
}

static void
nest_checks (long expect, unsigned char *data, unsigned *out, unsigned *want)
{
  unsigned plant = expect > 1 ? expect : 16;
  unsigned long sizes[] = { 10, 200, (1UL << 20) + 13, (3UL << 18) + 1, (1UL << 20) + 13,
			    (1UL << 20) + 13 };
  for (unsigned s = 0; s < 6; ++s)
    {
      unsigned long n = sizes[s];
      /* An error mid-input or in the last chunk ends the workers.  */
      nest_text (data, n, plant, s < 4 ? 0 : s == 4 ? n / 3 : n - 1000, 262 + s);
      int e1, e2;
      unsigned k = nest_reference (data, n, want, &e1);
      out[k] = 0xdeadbeef;
      unsigned got = structural_scan (data, n, out, &e2);
      check (got == k && e1 == e2 && (s < 4) == !e1 && !memcmp (out, want, k * sizeof *out)
	     && out[k] == 0xdeadbeef, s >= 4 ? "nest error" : "nest", n,
	     s < 2 ? 0 : n > 4096 && s < 4 ? expect : -2);
    }
  /* N - 1 bytes end at a PROT_NONE page, an open string ends in a backslash
     at N - 2: the serial scan never reads index N - 1, so no worker may.  */
  long page = sysconf (_SC_PAGESIZE);
  unsigned long m = 16 * page;
  unsigned char *map = mmap (NULL, m + page, PROT_READ | PROT_WRITE,
			     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0), *edge = map + 1;
  mprotect (map + m, page, PROT_NONE);
  nest_text (edge, m - 6, 1, 0, 7);
  memcpy (edge + m - 6, "\"abc\\", 5);
  int e1, e2;
  unsigned k = nest_reference (edge, m, want, &e1);
  check (structural_scan (edge, m, out, &e2) == k && e1 == e2
	 && !memcmp (out, want, k * sizeof *out), "nest guard page", m, expect);
}

int
main (void)
{
  const char *env = getenv ("GOMP_KNC_SCAN_WORKERS");
  long expect = env ? atol (env) : -1, nest = expect;
  if (getenv ("KNC_SCAN_ONE_CPU"))
    {
      cpu_set_t one;
      CPU_ZERO (&one);
      CPU_SET (1, &one);
      sched_setaffinity (0, sizeof one, &one);
      expect = 1, nest = 0;
    }
  unsigned plant = expect > 1 ? expect : 16;
  unsigned long sizes[] = { 200, (1UL << 20) + 13, (3UL << 18) + 1 };
  unsigned long top = (1UL << 20) + 13;
  unsigned char *data = malloc (top + 64), *copy = malloc (top + 64);
  unsigned *out = malloc ((top + 1) * sizeof *out), *want = malloc (top * sizeof *want);
  unsigned long long seed = 253;
  for (unsigned s = 0; s < sizeof sizes / sizeof *sizes; ++s)
    {
      unsigned long n = sizes[s];
      for (unsigned long i = 0; i < n; ++i)
	{
	  seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
	  unsigned r = seed >> 59;
	  data[i] = r < 8 ? '\\' : r < 12 ? '|' : 'a';
	}
      for (unsigned c = 1; c < plant && n > 1000; ++c)
	{
	  unsigned long b = n * c / plant;
	  const char *p[] = { "a\\|", "a\\|", "aa|", "\\\\\\|\\\\|" };
	  memcpy (data + b - 2 + (c % 4 == 1), p[c % 4], strlen (p[c % 4]));
	  if (c == 1)
	    memset (data + b - 150, '\\', 301);
	}
      unsigned long k = reference (data, n, want);
      long wanted = n > 1000 ? expect : 0;
      check (count_unescaped (data, n) == k, "count", n, wanted);
      out[k] = 0xdeadbeef;
      check (unescaped_positions (data, n, out) == k && !memcmp (out, want, k * sizeof *out)
	     && out[k] == 0xdeadbeef, "positions", n, wanted);
    }
  /* N - 1 bytes end at a PROT_NONE page after an odd backslash run over
     [N/2, N-2], so the serial loop never reads index N - 1 but the entry
     states of the last chunk disagree there: no worker may read it.  */
  long page = sysconf (_SC_PAGESIZE);
  unsigned long m = 16 * page;
  unsigned char *map = mmap (NULL, m + page, PROT_READ | PROT_WRITE,
			     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0), *edge = map + 1;
  mprotect (map + m, page, PROT_NONE);
  memcpy (edge, data, m / 2 - 1);
  edge[m / 2 - 1] = 'a';
  memset (edge + m / 2, '\\', m / 2 - 1);
  check (count_unescaped (edge, m) == reference (edge, m - 1, want), "guard page", m, expect);
  for (unsigned v = 0; v < 2; ++v)
    {
      static volatile unsigned short start[2] = { 0, 65000 };
      unsigned short k0 = start[v];
      unsigned long n = 60000, k = reference (data, n, want);
      unsigned *ring = (unsigned *) copy;
      for (unsigned j = 0; j < 65536; ++j)
	out[j] = ring[j] = j;
      for (unsigned long j = 0; j < k; ++j)
	ring[(unsigned short) (k0 + j)] = want[j];
      check (short_positions (data, n, out, k0) == (unsigned short) (k0 + k)
	     && !memcmp (out, ring, 65536 * sizeof *out), "narrow counter", n, k0 ? 0 : expect);
    }
  /* Output inside the input: the runtime must decline, serial semantics.  */
  unsigned long n = top - 64;
  memcpy (copy, data, top);
  unsigned long a = unescaped_positions (data, n, (unsigned *) (data + 64));
  check (a == reference (copy, n, (unsigned *) (copy + 64)) && !memcmp (data, copy, top),
	 "overlap", n, 0);
  nest_checks (nest, data, out, want);
  if (!failures)
    printf ("S16-253 SCAN PASS width=%ld\n", expect);
  return failures != 0;
}
