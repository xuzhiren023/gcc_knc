/* S15-57: write every dumped PolyBench live-out unrounded to arrays.bin (80-byte name, uint64 count, doubles).
   Integer arrays (DATA_TYPE int) are stored as doubles, which is exact for their range.
   Other fprintf calls pass through. */
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int s15_fprintf(FILE *stream, const char *format, ...)
{
  static FILE *output;
  static uint64_t count;
  static long count_offset;
  static int started;
  va_list args;
  int result = 0;
  va_start(args, format);
  if (!strcmp(format, "begin dump: %s")) {
    char name[80] = {0};
    if (output) exit(3);
    output = fopen("arrays.bin", started++ ? "r+b" : "wb");
    if (!output || fseek(output, 0, SEEK_END)) exit(3);
    snprintf(name, sizeof name, "%s", va_arg(args, const char *));
    count = 0;
    if (fwrite(name, 1, sizeof name, output) != sizeof name) exit(3);
    count_offset = ftell(output);
    if (count_offset < 0 || fwrite(&count, sizeof count, 1, output) != 1) exit(3);
  } else if (output && (!strcmp(format, "%0.2lf ") || !strcmp(format, "%0.2f "))) {
    double x = va_arg(args, double);
    if (fwrite(&x, sizeof x, 1, output) != 1) exit(3);
    ++count;
  } else if (output && !strcmp(format, "%d ")) {
    double x = va_arg(args, int);
    if (fwrite(&x, sizeof x, 1, output) != 1) exit(3);
    ++count;
  } else if (!strcmp(format, "\nend   dump: %s\n")) {
    if (!output || !count || fseek(output, count_offset, SEEK_SET) ||
        fwrite(&count, sizeof count, 1, output) != 1 || fclose(output)) exit(3);
    output = NULL;
  } else if (output) {
    if (strcmp(format, "\n")) exit(4); /* an unknown value format would be lost */
  } else if (!strstr(format, "DUMP_ARRAYS")) {
    result = vfprintf(stream, format, args);
  }
  va_end(args);
  return result;
}
