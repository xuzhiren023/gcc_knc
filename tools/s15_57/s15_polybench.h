/* S15-57: forced-include shim; the PolyBench dump calls go to s15_fprintf, the package stays unchanged. */
#include <stdio.h>
int s15_fprintf(FILE *, const char *, ...);
#define fprintf s15_fprintf
