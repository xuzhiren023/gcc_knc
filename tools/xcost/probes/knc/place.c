/* Restrict children to the granted core topology before libgomp initialization. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include "probe.h"

int main(int argc, char **argv)
{
  require(argc >= 3, "place pack|THREADS PROGRAM [ARGS...]");
  int ids[60], cpus[60][4], count[60] = {0}, cores = 0;
  cpu_set_t granted, mask;
  require(sched_getaffinity(0, sizeof granted, &granted) == 0, "granted CPUs");
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
    if (!CPU_ISSET(cpu, &granted))
      continue;
    char path[96];
    snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
    FILE *file = fopen(path, "r");
    int id, core = 0;
    require(file && fscanf(file, "%d", &id) == 1, "physical core ID");
    fclose(file);
    while (core < cores && ids[core] != id)
      ++core;
    require(core < 60 && count[core] < 4, "outside full-card topology");
    if (core == cores)
      ids[cores++] = id;
    cpus[core][count[core]++] = cpu;
  }
  require(cores == 60 && CPU_COUNT(&granted) == 240, "expected full-card lease");
  if (!strcmp(argv[1], "pack")) {
    int flags = fcntl(STDOUT_FILENO, F_GETFL);
    require(flags >= 0 && fcntl(STDOUT_FILENO, F_SETFL, flags | O_APPEND) == 0, "append packed output");
    for (int core = 0; core < cores; ++core) {
      pid_t child = fork();
      require(child >= 0, "fork packed probe");
      if (!child) {
        CPU_ZERO(&mask);
        CPU_SET(cpus[core][0], &mask);
        require(sched_setaffinity(0, sizeof mask, &mask) == 0, "pin packed probe");
        execv(argv[2], argv + 2);
        require(0, "exec packed probe");
      }
    }
    int pass = 1;
    for (int core = 0; core < cores; ++core) {
      int status;
      pass &= wait(&status) > 0 && WIFEXITED(status) && WEXITSTATUS(status) == 0;
    }
    return !pass;
  }
  int team = atoi(argv[1]), active = team <= cores ? team : cores, offset = 0;
  require(active > 0 && team % active == 0 && team / active <= 4, "team size");
  char places[2048];
  CPU_ZERO(&mask);
  for (int core = 0; core < active; ++core)
    for (int context = 0; context < team / active; ++context) {
      int cpu = cpus[core][context];
      offset += snprintf(places + offset, sizeof places - offset, "%s{%d}",
                         offset ? "," : "", cpu);
      CPU_SET(cpu, &mask);
    }
  require(sched_setaffinity(0, sizeof mask, &mask) == 0, "pin team");
  require(setenv("OMP_PLACES", places, 1) == 0 && setenv("OMP_PROC_BIND", "close", 1) == 0
          && setenv("OMP_DYNAMIC", "false", 1) == 0, "set team placement");
  printf("PLACE team=%d cpus=%s\n", team, places);
  fflush(stdout);
  execv(argv[2], argv + 2);
  require(0, "exec team probe");
  return 2;
}
