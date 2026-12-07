/* S2-11: Linux sched_setaffinity(2), setrlimit(2), execve(2).
   Build statically with the donor; no card-installed runtime is required. */
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

static int parse_number(const char *text, char **end, unsigned long *value) {
    if (*text < '0' || *text > '9') return 0;
    errno = 0;
    *value = strtoul(text, end, 10);
    return errno == 0;
}

/* A measured command already inherits the slot's affinity and RLIMIT_AS.
   Linux wait4 returns the largest RSS high-water mark in its waited-for tree. */
static int report_peak(const char *path, char **command) {
    struct rusage usage;
    int status;
    pid_t child = fork(), done;
    if (child < 0) {
        perror("claude-pin: fork");
        return 126;
    }
    if (child == 0) {
        execvp(command[0], command);
        perror("claude-pin: execvp");
        _exit(127);
    }
    do {
        done = wait4(child, &status, 0, &usage);
    } while (done < 0 && errno == EINTR);
    if (done < 0) {
        perror("claude-pin: wait4");
        return 126;
    }
    FILE *report = fopen(path, "w");
    if (report == NULL) {
        perror("claude-pin: peak report");
        return 126;
    }
    int written = fprintf(report, "%ld\n", usage.ru_maxrss);
    if (fclose(report) != 0 || written < 0) {
        perror("claude-pin: peak report");
        unlink(path);
        return 126;
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}

int main(int argc, char **argv) {
    cpu_set_t mask;
    struct rlimit limit;
    FILE *marker;
    const char *part;
    char *end;
    unsigned long cpu, mib;
    if (argc >= 4 && strcmp(argv[1], "--peak-file") == 0)
        return report_peak(argv[2], argv + 3);
    if (argc < 4) {
        fputs("claude-pin: expected CPUs MiB program [args]\n", stderr);
        return 125;
    }
    CPU_ZERO(&mask);
    part = argv[1];
    for (;;) {
        if (!parse_number(part, &end, &cpu) || cpu >= CPU_SETSIZE ||
            (*end != ',' && *end != '\0')) {
            fputs("claude-pin: invalid logical CPU list\n", stderr);
            return 125;
        }
        CPU_SET(cpu, &mask);
        if (!*end) break;
        part = end + 1;
    }
    if (!parse_number(argv[2], &end, &mib) || *end || mib > 16384) {
        /* S9-14 (owner 2026-11-10): exclusive turns may use the 7120P's 16 GB. */
        fputs("claude-pin: memory must be 0 (no limit) or 1..16384 MiB\n", stderr);
        return 125;
    }
    if (sched_setaffinity(0, sizeof(mask), &mask) != 0) {
        perror("claude-pin: sched_setaffinity");
        return 126;
    }
    /* RLIMIT_AS bounds virtual address space, stricter than resident memory
       for a single process. The hard limit and affinity survive exec/fork. */
    limit.rlim_cur = limit.rlim_max = (rlim_t)mib * 1024 * 1024;
    /* S9-23: 0 means no limit (an exclusive turn); skip setrlimit. */
    if (mib && setrlimit(RLIMIT_AS, &limit) != 0) {
        perror("claude-pin: setrlimit RLIMIT_AS");
        return 126;
    }
    /* Only a successful exec may leave evidence that enforcement succeeded. */
    marker = fopen("claude-pinned", "w");
    if (marker == NULL) {
        perror("claude-pin: claude-pinned");
        return 126;
    }
    if (fclose(marker) != 0) {
        perror("claude-pin: claude-pinned");
        unlink("claude-pinned");
        return 126;
    }
    execv(argv[3], argv + 3);
    perror("claude-pin: execv");
    unlink("claude-pinned");
    return 127;
}
