// options: -mphinix -mknc-card=7120 -fchecking -fdump-tree-parloops2-details=stderr -fdump-tree-optimized=stderr
// options: -x c++ -mphinix -mknc-card=7120 -fchecking -fdump-tree-parloops2-details=stderr -fdump-tree-optimized=stderr
// scan-output: ^;; Function structural_scan \((?:(?!^;; Function)[\s\S])*?__knc_scan \([^,]+, \w*structural_scan\w*\._loopfn\.\d+, \w*structural_scan\w*\._loopfn\.\d+,
// scan-output: nest: 3 modes, 6 states, cost \d+, reach 12 = Cx 4 \+ maxoff 4 \+ R 3 \+ 1
// scan-output-not: ^;; Function scan_written \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function scan_quote_mid \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function scan_nul_stop \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function scan_goto_back \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function scan_store_after \((?:(?!^;; Function)[\s\S])*?__knc_scan \(
// scan-output-not: ^;; Function scan_token_start \((?:(?!^;; Function)[\s\S])*?__knc_scan \(

/* S16-262: a structural scan whose lexical state is its program point
   (simdjson's fallback stage 1): token, whitespace, string (escapes, 2-4 byte
   UTF-8) and primitive loops, an output pointer advanced once per token, an
   error flag written with constants.  The C++ compile is B5's scan () after
   inlining.  knc-scan-fsm-card.c includes this file.  */

enum { SPACE = 1, OPERATOR = 2, STOP = 4 };

struct scanner
{
  const unsigned char *buf;
  unsigned len, idx;
  unsigned *next;
  int error;
  unsigned char table[256];	/* A member, as simdjson's char_table.  */
};

static inline void
scanner_init (struct scanner *s, const unsigned char *buf, unsigned len, unsigned *out)
{
  s->buf = buf, s->len = len, s->idx = 0, s->next = out, s->error = 0;
  for (unsigned c = 0; c < 256; ++c)
    s->table[c] = (c == ' ' || c == '\t' || c == '\n' || c == '\r') * SPACE
		  | (c == '{' || c == '}' || c == '[' || c == ']' || c == ':' || c == ',') * OPERATOR
		  | (c == '"' || c == '\\' || c < 0x20 || c >= 0x80) * STOP;
}

static inline void
add_structural (struct scanner *s)
{
  *s->next++ = s->idx;
}

/* Returns 1 if the string is unclosed.  */
static inline int
scan_string (struct scanner *s)
{
  s->idx++;
  while (s->idx < s->len)
    {
      do
	{
	  if (s->table[s->buf[s->idx]] & STOP)
	    break;
	  s->idx++;
	}
      while (s->idx < s->len);
      if (s->idx >= s->len)
	return 1;
      unsigned char c = s->buf[s->idx];
      if (c == '"')
	return 0;
      if (c == '\\')
	s->idx += 2;
      else if (c & 0x80)
	{
	  /* simdjson's validate_utf8_character without the streaming cases.  */
	  unsigned i = s->idx, l = s->len;
	  const unsigned char *b = s->buf;
	  if ((c & 0x40) == 0)
	    s->error = 11, s->idx++;
	  else if ((c & 0x20) == 0)
	    {
	      if (i + 1 >= l || (b[i + 1] & 0xc0) != 0x80)
		s->error = 11, s->idx++;
	      else
		s->idx += 2;
	    }
	  else if ((c & 0x10) == 0)
	    {
	      if (i + 2 >= l || (b[i + 1] & 0xc0) != 0x80 || (b[i + 2] & 0xc0) != 0x80)
		s->error = 11, s->idx++;
	      else
		s->idx += 3;
	    }
	  else if (i + 3 >= l || (b[i + 1] & 0xc0) != 0x80 || (b[i + 2] & 0xc0) != 0x80
		   || (b[i + 3] & 0xc0) != 0x80)
	    s->error = 11, s->idx++;
	  else
	    s->idx += 4;
	}
      else
	{
	  s->error = 14;
	  s->idx++;
	}
    }
  return 1;
}

unsigned
structural_scan (const unsigned char *buf, unsigned len, unsigned *out, int *error)
{
  struct scanner s;
  scanner_init (&s, buf, len, out);
  int unclosed = 0;
  for (; s.idx < s.len; s.idx++)
    {
      do
	{
	  if (!(s.table[s.buf[s.idx]] & SPACE))
	    break;
	  s.idx++;
	}
      while (s.idx < s.len);
      if (s.idx >= s.len)
	break;
      if (s.buf[s.idx] == '"')
	{
	  add_structural (&s);
	  if (scan_string (&s))
	    {
	      unclosed = 1;
	      break;
	    }
	}
      else if (s.table[s.buf[s.idx]] & OPERATOR)
	add_structural (&s);
      else
	{
	  add_structural (&s);
	  while (s.idx + 1 < s.len && !(s.table[s.buf[s.idx + 1]] & (SPACE | OPERATOR))
		 && s.buf[s.idx + 1] != '"')
	    s.idx++;
	}
    }
  *error = s.error + unclosed;
  return s.next - out;
}

/* Negatives.  The scan writes its own input.  */
unsigned
scan_written (unsigned char *buf, unsigned len, unsigned *out)
{
  unsigned *next = out;
  for (unsigned i = 0; i < len; i++)
    {
      while (i < len && buf[i] == ' ')
	i++;
      if (i >= len)
	break;
      *next++ = i;
      buf[i] = 0;
      while (i + 1 < len && buf[i + 1] != ' ')
	i++;
    }
  return next - out;
}

/* The quote byte is read in the middle loop and used in the inner loop: an
   entry into the inner loop cannot know it.  */
unsigned
scan_quote_mid (const unsigned char *buf, unsigned len, unsigned *out)
{
  unsigned *next = out;
  for (unsigned i = 0; i < len; i++)
    {
      *next++ = i;
      while (i < len && buf[i] != '\n')
	{
	  unsigned char q = buf[i];
	  if (q == '"' || q == '\'')
	    {
	      i++;
	      while (i < len && buf[i] != q)
		i++;
	    }
	  i++;
	}
    }
  return next - out;
}

/* A data exit: the scan stops at a NUL byte before LEN, so no
   chunk may read further.  */
unsigned
scan_nul_stop (const unsigned char *buf, unsigned len, unsigned *out)
{
  unsigned *next = out;
  for (unsigned i = 0; i < len; i++)
    {
      do
	if (buf[i] != ' ')
	  break;
      while (++i < len);
      if (i >= len || buf[i] == 0)
	break;
      *next++ = i;
      while (i + 1 < len && buf[i + 1] != ' ')
	i++;
    }
  return next - out;
}

/* A cycle that does not advance the position: a stop there never ends.  */
unsigned
scan_goto_back (const unsigned char *buf, unsigned len, unsigned *out)
{
  unsigned *next = out, i = 0;
  while (i < len)
    {
      *next++ = i;
    prim:
      while (i + 1 < len && buf[i + 1] != ' ')
	i++;
      if (buf[i] == ' ')
	goto prim;
      i += 2;
    }
  return next - out;
}

/* The store follows the inner loop: a stop inside it has counted the token
   but not written it.  */
unsigned
scan_store_after (const unsigned char *buf, unsigned len, unsigned *out)
{
  unsigned *next = out;
  for (unsigned i = 0; i < len; i++)
    {
      unsigned *slot = next++;
      if (buf[i] == '"')
	for (i++; i < len && buf[i] != '"'; i++)
	  ;
      *slot = i;
    }
  return next - out;
}

/* The token's start is kept across the inner loop: an entry into the inner
   loop cannot know it.  */
unsigned
scan_token_start (const unsigned char *buf, unsigned len, unsigned *out)
{
  unsigned *next = out;
  for (unsigned i = 0; i < len; i++)
    {
      while (i < len && buf[i] == ' ')
	i++;
      if (i >= len)
	break;
      unsigned start = i;
      while (i + 1 < len && buf[i + 1] != ' ')
	i++;
      *next++ = start;
    }
  return next - out;
}
