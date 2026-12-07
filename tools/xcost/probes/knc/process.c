#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include "probe.h"

int main(int argc, char **argv)
{
  if (argc == 2 && !strcmp(argv[1], "child"))
    return 0;

  double samples[repeats];
  for (int r = 0; r < repeats; ++r) {
    double start = now_ns();
    for (int i = 0; i < 16; ++i) {
      pid_t child = fork();
      require(child >= 0, "fork");
      if (!child) {
        execl(argv[0], argv[0], "child", (char *)NULL);
        _exit(127);
      }
      int status;
      require(waitpid(child, &status, 0) == child && WIFEXITED(status)
              && WEXITSTATUS(status) == 0, "wait for empty child");
    }
    samples[r] = (now_ns() - start) / 16;
  }
  report("process.start_exit", samples);

  /* Repeated buffered output into an on-card file, including fflush. */
  enum { bytes = 1000000, batch = 16 };
  static char data[bytes];
  memset(data, 'x', sizeof data);
  FILE *out = tmpfile();
  require(out != NULL, "open temporary output");
  for (int r = 0; r < repeats; ++r) {
    rewind(out);
    double start = now_ns();
    for (int i = 0; i < batch; ++i)
      require(fwrite(data, 1, bytes, out) == bytes, "write output");
    require(fflush(out) == 0, "flush output");
    samples[r] = (now_ns() - start) / batch;
  }
  require(fclose(out) == 0, "close temporary output");
  report("process.output", samples);
  return 0;
}
