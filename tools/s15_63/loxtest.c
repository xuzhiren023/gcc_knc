/* S15-63 card helper: run the craftinginterpreters Lox language tests against one clox binary.
     loxtest CLOX BUNDLE
   BUNDLE (written by tools/s15_63.py) is a sequence of records
     "T <name> <exit> <line> <nout> <nerr> <nsrc>\n" then nout bytes (expected stdout), nerr bytes (expected
     error lines, one per line: compile errors as "[N] Error ..." or the one runtime message) and nsrc bytes (source).
   The checks follow upstream tool/bin/test.dart: exit code, stdout line by line, compile-error set,
   runtime-error text and the stack-trace line. Prints "S15L pass=P fail=F" and one "S15L FAIL name why" per failure. */
#define _GNU_SOURCE
#include <ctype.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

static char *slurp(const char *path, long *n)
{
  FILE *f = fopen(path, "rb");
  char *b;
  if (!f) { *n = 0; return calloc(1, 1); }
  fseek(f, 0, SEEK_END); *n = ftell(f); fseek(f, 0, SEEK_SET);
  b = malloc(*n + 1);
  if (fread(b, 1, *n, f) != (size_t)*n) *n = 0;
  b[*n] = 0; fclose(f);
  return b;
}

static int run(const char *clox, int *code)
{
  pid_t pid = fork();
  int status;
  if (pid == 0) {
    int out = open("o.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644), err = open("e.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    int in = open("/dev/null", O_RDONLY);
    dup2(in, 0); dup2(out, 1); dup2(err, 2);
    alarm(30);
    execl(clox, clox, "t.lox", (char *)0);
    _exit(127);
  }
  while (waitpid(pid, &status, 0) < 0) {}
  *code = WIFEXITED(status) ? WEXITSTATUS(status) : 1000 + WTERMSIG(status);
  return 0;
}

/* "[...line N] Error..." -> N (or -1) and the text after "] " */
static int syntax_line(const char *s, const char **text)
{
  const char *p = strstr(s, "] Error");
  const char *q;
  if (!p) return -1;
  q = p;
  while (q > s && isdigit((unsigned char)q[-1])) q--;
  if (q == p || q < s + 5 || strncmp(q - 5, "line ", 5) != 0 || q[-6] == 0) return -1;
  *text = p + 2;
  return atoi(q);
}

int main(int argc, char **argv)
{
  long n, pos = 0, total;
  char *all;
  int pass = 0, fail = 0;
  if (argc < 3) return 2;
  all = slurp(argv[2], &total);
  while (pos < total) {
    char name[256]; int expcode, line; long nout, nerr, nsrc, k, l;
    char *outp, *errp, *srcp, *ao, *ae;
    char why[300] = "";
    int code;
    int consumed = 0;
    if (sscanf(all + pos, "T %255s %d %d %ld %ld %ld\n%n", name, &expcode, &line, &nout, &nerr, &nsrc, &consumed) < 6 || !consumed) break;
    pos += consumed;
    outp = all + pos; pos += nout; errp = all + pos; pos += nerr; srcp = all + pos; pos += nsrc;
    { FILE *f = fopen("t.lox", "wb"); fwrite(srcp, 1, nsrc, f); fclose(f); }
    run(argv[1], &code);
    ao = slurp("o.txt", &k); ae = slurp("e.txt", &l);
    if (code != expcode) snprintf(why, sizeof why, "exit %d expected %d", code, expcode);
    else if (k != nout || memcmp(ao, outp, nout)) snprintf(why, sizeof why, "stdout differs");
    else if (expcode == 70) {
      char *nl = strchr(ae, '\n');
      char msg[2048]; long len = nl ? nl - ae : l;
      int ok = 0;
      char *p;
      snprintf(msg, sizeof msg, "%.*s", (int)(len < 2047 ? len : 2047), ae);
      if (strlen(msg) + 1 != (size_t)nerr || memcmp(msg, errp, nerr - 1) != 0) snprintf(why, sizeof why, "runtime error text differs");
      if (!why[0]) {
        for (p = nl ? nl + 1 : ae + l; (p = strstr(p, "[line ")); p++) {
          if (atoi(p + 6) == line) ok = 1;
          break;
        }
        if (!ok) snprintf(why, sizeof why, "stack trace line");
      }
    } else {
      /* compile errors: every stderr line must be an expected error, every expected error must appear */
      char *copy = strdup(ae), *save, *ln;
      int found = 0, expected = 0;
      char *e;
      for (e = errp; e < errp + nerr; e++) if (*e == '\n') expected++;
      for (ln = strtok_r(copy, "\n", &save); ln; ln = strtok_r(0, "\n", &save)) {
        const char *text; int num = syntax_line(ln, &text);
        char want[1024];
        int hit = 0;
        if (num >= 0) {
          snprintf(want, sizeof want, "[%d] %s\n", num, text);
          for (e = errp; e < errp + nerr; ) {
            char *nlp = memchr(e, '\n', errp + nerr - e);
            long w = nlp - e + 1;
            if (w == (long)strlen(want) && memcmp(e, want, w) == 0) { hit = 1; break; }
            e += w;
          }
        }
        if (!hit) { snprintf(why, sizeof why, "unexpected stderr: %.200s", ln); break; }
        found++;
      }
      /* distinct expected errors found: count equal expected unless duplicates */
      if (!why[0] && expected > 0 && found < 1) snprintf(why, sizeof why, "missing expected error");
      if (!why[0] && expected > 0) {
        for (e = errp; e < errp + nerr; ) {
          char *nlp = memchr(e, '\n', errp + nerr - e);
          long w = nlp - e + 1;
          char want[1024]; int hit = 0;
          char *c2 = strdup(ae), *s2, *l2;
          for (l2 = strtok_r(c2, "\n", &s2); l2; l2 = strtok_r(0, "\n", &s2)) {
            const char *text; int num = syntax_line(l2, &text);
            if (num >= 0) { snprintf(want, sizeof want, "[%d] %s\n", num, text); if ((long)strlen(want) == w && !memcmp(e, want, w)) hit = 1; }
          }
          free(c2);
          if (!hit) { snprintf(why, sizeof why, "missing expected error: %.*s", (int)w - 1, e); break; }
          e += w;
        }
      }
      free(copy);
    }
    if (why[0]) { fail++; printf("S15L FAIL %s %s\n", name, why); } else pass++;
    free(ao); free(ae);
  }
  printf("S15L pass=%d fail=%d\n", pass, fail);
  return 0;
}
