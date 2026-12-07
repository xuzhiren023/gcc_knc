/* Apply S16-67's core-id placement before the panel launcher starts its clock. */
#define _GNU_SOURCE
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv)
{
  cpu_set_t granted, mask;
  int ids[60], counts[60] = {0}, ncores = 0, ncpu = 0;
  char affinity[2048];
  size_t used = 0;
  if (argc < 3 || sched_getaffinity(0, sizeof granted, &granted)) return 2;
  int workers = atoi(argv[1]);
  const char *label = getenv("S65_PLACEMENT");
  if (!workers) {
    if (label) fprintf(stderr, "S65_PLACEMENT %s granted=%d runtime_default=1\n", label, CPU_COUNT(&granted));
    execv(argv[2], argv + 2); return 2;
  }
  int cores = workers < 60 ? workers : 60, density = workers / cores;
  CPU_ZERO(&mask);
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
    if (!CPU_ISSET(cpu, &granted)) continue;
    char path[96];
    int id, i;
    snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
    FILE *file = fopen(path, "r");
    if (!file || fscanf(file, "%d", &id) != 1 || fclose(file)) return 2;
    for (i = 0; i < ncores && ids[i] != id; ++i) {}
    if (i == 60) return 2;
    if (i == ncores) ids[ncores++] = id;
    if (i >= cores || counts[i]++ >= density) continue;
    CPU_SET(cpu, &mask);
    used += snprintf(affinity + used, sizeof affinity - used, "%s%d", ncpu++ ? " " : "", cpu);
  }
  if (ncpu != workers || sched_setaffinity(0, sizeof mask, &mask) ||
      setenv("GOMP_CPU_AFFINITY", affinity, 1)) return 2;
  if (label) fprintf(stderr, "S65_PLACEMENT %s cores=%d density=%d cpus=%s\n", label, cores, density, affinity);
  execv(argv[2], argv + 2);
  return 2;
}
