/* S16-67: one exclusive card job, one fresh libgomp process per placement. */
#define _GNU_SOURCE
#include <errno.h>
#include <omp.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { REPEATS = 21, MAX_CORES = 60, MAX_THREADS = 240, GUARD_BATCH = 65536 };
static const int trips[] = {1, 240, 4096};
static const char *static_names[] = {"static_n1", "static_n240", "static_n4096"};
static int cores, contexts, threads;

extern void GOMP_parallel(void (*)(void *), void *, unsigned, unsigned);
extern void GOMP_barrier(void);

static void require(int ok, const char *what)
{
  if (!ok) {
    fprintf(stderr, "S16-67 FAIL cores=%d contexts=%d: %s\n", cores, contexts, what);
    exit(2);
  }
}

static uint64_t now_ns(void)
{
  struct timespec t;
  require(clock_gettime(CLOCK_MONOTONIC, &t) == 0, "clock_gettime");
  return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void idle_gap(void)
{
  struct timespec left = {0, 350000000};
  while (nanosleep(&left, &left) != 0)
    require(errno == EINTR, "nanosleep");
}

static void empty(void *unused)
{
  (void)unused;
  __asm__ volatile ("" ::: "memory");
}

/* Same executable and loader dependencies in every cell.  The initialized
   zero-fork cell isolates exit/spin from card init and worker creation. */
static void exit_cost(const char *mode)
{
  int level = mode[4] - '0';
  uint64_t entry = now_ns();
  if (level)
    require(omp_get_num_procs() == threads, "unexpected initialized placement");
  uint64_t initialized = now_ns(), first = initialized, second;
  if (level >= 2) {
    GOMP_parallel(empty, NULL, threads, 0);
    first = now_ns();
  }
  if (level == 3)
    GOMP_parallel(empty, NULL, threads, 0);
  second = now_ns();
  unsigned value = 0;
  if (mode[5] == '+')
    for (unsigned i = 0; i < 1000000; ++i)
      value = 1664525U * value + 1013904223U;
  __asm__ volatile ("" : : "r" (value) : "memory");
  uint64_t end = now_ns();
  printf("EXIT child=%s entry=%llu init=%llu first=%llu second=%llu post=%llu end=%llu\n",
         mode, (unsigned long long)entry, (unsigned long long)(initialized-entry),
         (unsigned long long)(first-initialized), (unsigned long long)(second-first),
         (unsigned long long)(end-second), (unsigned long long)end);
}

static void static_loop(int n, int *hits)
{
  if (hits) {
    #pragma omp parallel for schedule(static) num_threads(threads)
    for (int i = 0; i < n; ++i) {
      #pragma omp atomic update
      ++hits[i];
    }
  } else {
    #pragma omp parallel for schedule(static) num_threads(threads)
    for (int i = 0; i < n; ++i)
      __asm__ volatile ("" : : "r" (i));
  }
}

static void check_inner(void *outer_thread)
{
  require(omp_get_num_threads() == 1 && omp_get_level() == 2
          && omp_get_active_level() == 1
          && omp_get_ancestor_thread_num(1) == *(int *)outer_thread,
          "nested region did not run inactive");
}

static void check_runtime(void)
{
  int cpus[MAX_THREADS], tids[MAX_THREADS], seen[CPU_SETSIZE] = {0};
  int hits[4096] = {0};
  const char *places = getenv("OMP_PLACES");
  for (int i = 0; i < threads; ++i) {
    int length;
    require(sscanf(places, "{%d}%n", &cpus[i], &length) == 1,
            "invalid placement");
    places += length + (i + 1 < threads);
  }

  for (int limit = 1; limit <= 2; ++limit) {
    omp_set_max_active_levels(limit);
    #pragma omp parallel num_threads(threads)
    {
      int t = omp_get_thread_num();
      cpu_set_t mask;
      require(omp_get_num_threads() == threads && omp_get_max_active_levels() == limit,
              "outer team size or levels");
      require(sched_getaffinity(0, sizeof mask, &mask) == 0
              && CPU_COUNT(&mask) == 1 && CPU_ISSET(cpus[t], &mask)
              && sched_getcpu() == cpus[t], "worker affinity");
      tids[t] = syscall(SYS_gettid);
      seen[cpus[t]] = 1;
      GOMP_barrier();
      if (t == 0)
        for (int i = 0; i < threads; ++i)
          require(seen[cpus[i]] == 1, "barrier visibility");
      GOMP_parallel(check_inner, &t, limit == 1 ? 2 : 1, 0);
    }
  }

  idle_gap();
  for (int i = 1; i < threads; ++i) {
    char path[64], state;
    snprintf(path, sizeof path, "/proc/self/task/%d/stat", tids[i]);
    FILE *file = fopen(path, "r");
    require(file && fscanf(file, "%*d (%*[^)]) %c", &state) == 1 && state == 'S',
            "worker was not asleep after the spin timeout");
    fclose(file);
  }
  #pragma omp parallel num_threads(threads)
  require(tids[omp_get_thread_num()] == syscall(SYS_gettid), "sleeping team was not reused");
  for (unsigned j = 0; j < sizeof trips / sizeof trips[0]; ++j) {
    memset(hits, 0, sizeof hits);
    static_loop(trips[j], hits);
    for (int i = 0; i < 4096; ++i)
      require(hits[i] == (i < trips[j]), "static iteration coverage");
  }
}

static inline int apart(uintptr_t a, uintptr_t a_span, uintptr_t b, uintptr_t b_span)
{
  return a + a_span <= b || b + b_span <= a;
}

static unsigned __attribute__((noipa)) guard_batch(uintptr_t a, uintptr_t b)
{
  unsigned taken = 0;
  for (int i = 0; i < GUARD_BATCH; ++i) {
    uintptr_t start_a = a, span_a = 16, start_b = b, span_b = 8;
    __asm__ ("" : "+r" (start_a), "+r" (span_a), "+r" (start_b), "+r" (span_b));
    int pass = apart(start_a, span_a, start_b, span_b);
    __asm__ volatile ("" : "+r" (pass));
    taken += pass;
  }
  return taken;
}

static void check_guard(void)
{
  require(guard_batch(16, 64) == GUARD_BATCH && guard_batch(64, 16) == GUARD_BATCH
          && guard_batch(16, 32) == GUARD_BATCH && guard_batch(24, 16) == GUARD_BATCH
          && guard_batch(16, 31) == 0 && guard_batch(23, 16) == 0,
          "overlap guard truth table");
}

static int compare(const void *a, const void *b)
{
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

static void report(const char *metric, double sample[REPEATS])
{
  qsort(sample, REPEATS, sizeof *sample, compare);
  printf("S16-67 ROW %s %d %d %d %d %.3f %.3f %.3f\n", metric, cores, contexts,
         threads, REPEATS, sample[0], sample[REPEATS / 2], sample[REPEATS - 1]);
  fflush(stdout);
}

static double team_cost(int levels)
{
  enum { BARRIERS = 256, NESTED_CALLS = 256 };
  uint64_t longest = 0;
  int batch = levels ? NESTED_CALLS : BARRIERS;
  omp_set_max_active_levels(levels ? levels : 1);
  #pragma omp parallel num_threads(threads) reduction(max:longest)
  {
    GOMP_barrier();
    uint64_t start = now_ns();
    if (levels)
      for (int i = 0; i < batch; ++i)
        GOMP_parallel(empty, NULL, levels == 1 ? 2 : 1, 0);
    else
      for (int i = 0; i < batch; ++i)
        GOMP_barrier();
    longest = now_ns() - start;
  }
  return (double)longest / batch;
}

static void measure(void)
{
  double samples[REPEATS];
  GOMP_parallel(empty, NULL, threads, 0);
  for (int r = 0; r < REPEATS; ++r) {
    uint64_t start = now_ns();
    for (int i = 0; i < 32; ++i)
      GOMP_parallel(empty, NULL, threads, 0);
    samples[r] = (now_ns() - start) / 32.0;
  }
  report("fork_parked", samples);
  for (int r = 0; r < REPEATS; ++r) {
    idle_gap();
    uint64_t start = now_ns();
    GOMP_parallel(empty, NULL, threads, 0);
    samples[r] = now_ns() - start;
  }
  report("fork_cold", samples);
  for (unsigned j = 0; j < sizeof trips / sizeof trips[0]; ++j) {
    for (int r = 0; r < REPEATS; ++r) {
      uint64_t start = now_ns();
      for (int i = 0; i < 32; ++i)
        static_loop(trips[j], NULL);
      samples[r] = (now_ns() - start) / 32.0;
    }
    report(static_names[j], samples);
  }
  const char *team_names[] = {"barrier", "nested_max_1", "nested_max_2"};
  for (int levels = 0; levels <= 2; ++levels) {
    for (int r = 0; r < REPEATS; ++r)
      samples[r] = team_cost(levels);
    report(team_names[levels], samples);
  }
  for (int r = 0; r < REPEATS; ++r) {
    uint64_t start = now_ns();
    unsigned taken = guard_batch(16, 32) + guard_batch(32, 16);
    samples[r] = (now_ns() - start) / (2.0 * GUARD_BATCH);
    require(taken == 2 * GUARD_BATCH, "guard batch results");
  }
  report("overlap_guard", samples);
}

/* Group by physical core as in the S13-02 density launcher. */
static void topology(int cpu_ids[MAX_CORES][4])
{
  cpu_set_t granted;
  int ids[MAX_CORES], counts[MAX_CORES] = {0}, found = 0;
  require(sched_getaffinity(0, sizeof granted, &granted) == 0, "runner affinity");
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
    if (!CPU_ISSET(cpu, &granted))
      continue;
    char path[96];
    int id, i;
    snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
    FILE *file = fopen(path, "r");
    require(file && fscanf(file, "%d", &id) == 1, "read physical core id");
    fclose(file);
    for (i = 0; i < found && ids[i] != id; ++i)
      ;
    require(i < MAX_CORES && counts[i] < 4, "core or context outside full profile");
    if (i == found)
      ids[found++] = id;
    cpu_ids[i][counts[i]++] = cpu;
  }
  require(found == MAX_CORES, "runner did not grant 60 cores");
  for (int i = 0; i < found; ++i)
    require(counts[i] == 4, "runner did not grant four contexts per core");
}

static void launch(int cpu_ids[MAX_CORES][4], const char *mode)
{
  char places[2048], core_arg[8], context_arg[8];
  size_t offset = 0;
  cpu_set_t mask;
  CPU_ZERO(&mask);
  for (int i = 0; i < cores; ++i)
    for (int j = 0; j < contexts; ++j) {
      int cpu = cpu_ids[i][j];
      offset += snprintf(places + offset, sizeof places - offset, "%s{%d}",
                         offset ? "," : "", cpu);
      CPU_SET(cpu, &mask);
    }
  snprintf(core_arg, sizeof core_arg, "%d", cores);
  snprintf(context_arg, sizeof context_arg, "%d", contexts);
  uint64_t begin = now_ns();
  pid_t child = fork();
  require(child >= 0, "fork benchmark process");
  if (!child) {
    require(sched_setaffinity(0, sizeof mask, &mask) == 0, "restrict benchmark CPUs");
    require(clearenv() == 0 && setenv("OMP_PLACES", places, 1) == 0
            && setenv("OMP_PROC_BIND", "close", 1) == 0, "configure child OpenMP environment");
    execl("/proc/self/exe", "autopar-runtime-costs", mode, core_arg, context_arg, (char *)NULL);
    require(0, "exec benchmark process");
  }
  int status;
  require(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 0,
          "benchmark child failed");
  if (!strncmp(mode, "exit", 4)) {
    printf("EXIT parent=%s begin=%llu reaped=%llu\n", mode, (unsigned long long)begin,
           (unsigned long long)now_ns());
    fflush(stdout);
  }
}

int main(int argc, char **argv)
{
  if (argc == 4) {
    cores = atoi(argv[2]);
    contexts = atoi(argv[3]);
    threads = cores * contexts;
    require((cores == 15 || cores == 30 || cores == 60)
            && contexts >= 1 && contexts <= 4, "unexpected profile");
    if (!strncmp(argv[1], "exit", 4)) {
      exit_cost(argv[1]);
    } else if (!strcmp(argv[1], "check")) {
      check_runtime();
      check_guard();
      printf("S16-67 CHECK %d %d %d PASS\n", cores, contexts, threads);
    } else {
      require(!strcmp(argv[1], "measure"), "unexpected mode");
      measure();
    }
    return 0;
  }
  int cpu_ids[MAX_CORES][4];
  if (argc == 2 && !strcmp(argv[1], "exit-cost")) {
    const char *cells[] = {"exit0", "exit1", "exit2", "exit3",
                           "exit0+", "exit1+", "exit2+", "exit3+"};
    topology(cpu_ids);
    cores = 15;
    contexts = 1;
    for (int r = 0; r < 6; ++r)
      for (int i = 0; i < 8; ++i)
        launch(cpu_ids, cells[r % 2 ? 7-i : i]);
    return 0;
  }
  require(argc == 1, "unexpected arguments");
  topology(cpu_ids);
  const char *modes[] = {"check", "measure"};
  for (unsigned i = 0; i < sizeof modes / sizeof modes[0]; ++i)
    for (cores = 15; cores <= MAX_CORES; cores *= 2)
      for (contexts = 1; contexts <= 4; ++contexts)
        launch(cpu_ids, modes[i]);
  puts("S16-67 COMPLETE");
  return 0;
}
