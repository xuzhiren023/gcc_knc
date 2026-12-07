/* S15-08: run a program with ./libmemstat.so preloaded (absolute path, so children that change
   directory keep it) and the run directory as LD_LIBRARY_PATH. Usage: memstat-run ./workload [args...].
   Original code. */
#define _GNU_SOURCE
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char cwd[PATH_MAX], lib[PATH_MAX + 32];
    if (argc < 2 || !getcwd(cwd, sizeof cwd)) {
        fprintf(stderr, "usage: memstat-run PROGRAM [ARGS...]\n");
        return 2;
    }
    snprintf(lib, sizeof lib, "%s/libmemstat.so", cwd);
    if (access(lib, R_OK)) { perror(lib); return 2; }
    setenv("LD_PRELOAD", lib, 1);
    /* the staged compiler runtimes (libgfortran.so.5, libstdc++.so.6) sit beside the program, as the
       S15-09 ab driver and tools/corpus/launch.c arrange; without this the card's older copies load */
    setenv("LD_LIBRARY_PATH", cwd, 1);
    execv(argv[1], argv + 1);
    perror(argv[1]);
    return 127;
}
