#define _GNU_SOURCE
#include "roof.h"
#include "recipes.h"
#include <omp.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *names[] = {"read","write","copy","triad","rmw","stride","random","cluster",
  "gather64","scatter","hist","stencil3","stencil5","column"};
static const int useful[] = {4,4,8,12,12,4,8,8,12,8,12,16,24,8};
static const int live_words[] = {1,1,2,3,2,1,2,2,3,2,2,2,2,2};
static const int count = sizeof recipes / sizeof recipes[0];
static int workers, cores, check;

static word mixed(word v)
{
  v ^= v >> 16; v *= 0x7feb352dU; v ^= v >> 15; v *= 0x846ca68bU;
  return v ^ (v >> 16);
}

static word *buffer(int n)
{
  word *p;
  if (posix_memalign((void **)&p, 64, (n+64UL)*4)) exit(2);
  return p+16; /* Space for stencil halos and split loads at the last vector. */
}

static int lookup(enum access op) { return op >= RANDOM && op <= DOUBLE_GATHER; }
static int updating(enum access op) { return op == HIST || op == RMW; }
static int writing(enum access op) { return !(lookup(op) || op == READ || op == STRIDE); }

static data slice(enum access op, data d, int t)
{
  int first = t*d.shard;
  if (!lookup(op) && op != SCATTER && op != HIST && op != WRITE)
    d.x += first*(op == STRIDE ? d.arg : 1);
  if (op == TRIAD) d.b += first;
  if (writing(op) && op != HIST && op != SCATTER) d.y += first;
  if (lookup(op) || op == SCATTER || op == HIST) d.idx += first;
  d.n = d.shard;
  return d;
}

static word run_shards(enum access op, data d, body *fn, int tile)
{
  word sum = 0;
#pragma omp parallel for schedule(static,1) reduction(+:sum)
  for (int t = 0; t < workers; t++) {
    data s = slice(op, d, t);
    if (!fn) { sum += reference(op,s); continue; }
    word lane[16] __attribute__((aligned(64))) = {0};
    if (tile) {
      fn(s.x,s.b,s.y,s.idx,s.n/WIDTH,lane);
    } else if (op == COLUMN) {
      int rows = s.n/WIDTH;
      for (int c = 0; c < WIDTH; c++)
        fn(s.x+c, s.b, s.y+c*rows, s.idx, rows, lane);
    } else {
      fn(s.x, s.b, s.y, s.idx, s.n, lane);
      if (!writing(op))
        for (int i = 0; i < 16; i++) sum += lane[i];
    }
  }
  return sum;
}

static void reset(word *y, int n)
{
#pragma omp parallel for schedule(static)
  for (int i = -1; i <= n; i++) y[i] = 0x1badcafeU + i;
}

static int difference(const word *y, const word *want, int n)
{
  int bad=n+1;
#pragma omp parallel for schedule(static) reduction(min:bad)
  for (int t=0; t<workers; t++) {
    int lo=t*(n/workers)-(t==0), hi=(t+1)*(n/workers)+(t+1==workers);
    if (memcmp(y+lo,want+lo,(size_t)(hi-lo)*4))
      for (int i=lo; i<hi; i++) if (y[i]!=want[i]) { bad=i; break; }
  }
  return bad;
}

static double measure(enum access op, data d, word *want, word expected, compiled_fn *cc,
                      body *fn, const char *label, size_t footprint)
{
  double times[3];
  int reps = check ? 0 : 3;
  int tile = !strncmp(label,"tile-",5);
  for (int r = -1; r < reps; r++) {
    if (writing(op) && (r == -1 || updating(op))) reset(d.y, d.n);
    double start = omp_get_wtime();
    word got = cc ? cc(op, d) : run_shards(op, d, fn, tile);
    double dt = omp_get_wtime()-start;
    if (r >= 0) times[r] = dt;
    int i = writing(op) && (r == -1 || r == reps-1) ? difference(d.y,want,d.n) : d.n+1;
    if (got != expected || i <= d.n) {
      printf("MISMATCH %s arg=%d %s sum=%08x expected=%08x at=%d", names[op],d.arg,label,got,expected,i);
      if (writing(op) && i <= d.n) printf(" got=%08x expected=%08x",d.y[i],want[i]);
      puts(""); exit(1);
    }
  }
  if (check) return 0;
  for (int i=1; i<3; i++)
    for (int j=i; j>0 && times[j]<times[j-1]; j--) {
      double tmp=times[j]; times[j]=times[j-1]; times[j-1]=tmp;
    }
  double bytes = (double)d.n*useful[op];
  printf("ROW %s arg=%d cores=%d workers=%d live_B=%zu n=%d recipe=%s sum=%08x sec=%.9f,%.9f,%.9f GBps=%.4f\n",
         names[op],d.arg,cores,workers,footprint,d.n,label,expected,times[0],times[1],times[2],bytes/times[1]/1e9);
  return times[1];
}

static void sweep(enum access op, int arg, int dram)
{
  int scale = op == STRIDE ? arg : 1;
  int cost = live_words[op]*scale;
  int block = op == COLUMN ? WIDTH*16 : 64;
  /* DRAM has at least 256 MiB in the addressed stream. L2 counts all live
     arrays together and splits the budget across siblings of the same core. */
  int target = dram ? (1<<26)/workers : (65536*cores/workers)/cost;
  if (dram) target /= op == DOUBLE_GATHER ? 2 : scale;
  if (check) target = block*32;
  int shard = (dram ? (target+block-1)/block : target/block)*block;
  int n = shard*workers, nx = op == DOUBLE_GATHER ? n*2 : n*scale;
  int ny = writing(op) ? n : 0;
  data d = {buffer(op == WRITE || op == HIST || op == SCATTER ? 0 : nx),
            buffer(op == TRIAD ? n : 0), buffer(ny), (int *)buffer(
            lookup(op) || op == HIST || op == SCATTER ? n : 0), n,shard,arg};
  if (op != WRITE && op != HIST && op != SCATTER) {
#pragma omp parallel for schedule(static)
    for (int i=-2; i<nx+2; i++) {
      word v = mixed((word)i+777);
      if (op == TRIAD) ((float *)d.x)[i] = (float)(v & 0xffff);
      else d.x[i] = v;
    }
  }
  if (op == TRIAD) {
#pragma omp parallel for schedule(static)
    for (int i=0; i<n; i++) ((float *)d.b)[i] = (float)(mixed(i+311) & 0xffff);
  }
  if (lookup(op) || op == HIST || op == SCATTER) {
#pragma omp parallel for schedule(static)
    for (int i=0; i<n; i++) {
      int local = !dram || !lookup(op), base = local ? i/shard*shard : 0;
      int span = local ? shard : n;
      word h = mixed(i+99);
      if (op == CLUSTER) {
        /* Sorted runs contained in aligned lines (two lines for run 32).
           Short runs vary their starting lane inside the selected line. */
        int width = arg > 16 ? arg : 16;
        h = mixed(i/arg+117);
        d.idx[i] = base + h%(span/width)*width + (h>>16)%(width-arg+1) + i%arg;
      } else {
        if (op == HIST && (i&15) < 3) h = mixed((i&~15)+99);
        d.idx[i] = base + h%span;
      }
    }
  }
  word *want = buffer(ny);
  if (ny) reset(want, ny);
  data truth = d; truth.y = want;
  word expected = run_shards(op, truth, NULL, 0);
  if (!writing(op) && !expected) { puts("degenerate scalar sum"); exit(1); }
  size_t footprint = (size_t)n*cost*4;
  compiled_fn *automatic = workers==120 ? auto120 : workers==240 ? auto240 : auto60;
  compiled_fn *arms[] = {plain, fast, indexed, fastindexed, automatic};
  const char *labels[] = {"O2","fast","ipf","fast-ipf","autopar"};
  for (int a=0; a<5; a++)
    measure(op,d,want,expected,arms[a],NULL,labels[a],footprint);
  if (lookup(op) || op == HIST || op == SCATTER)
    measure(op,d,want,expected,NULL,NULL,"scalar",footprint);
  int winner = -1;
  double best = 1e30;
  for (int phase=0; phase<2; phase++) {
    int parent = winner;
    for (int i=0; i<count; i++) {
      const struct recipe *r = recipes+i;
      if (r->op != op || r->arg != arg || (r->parent >= 0) != phase) continue;
      if (phase && !check && r->parent != parent) continue;
      double t = measure(op,d,want,expected,NULL,r->run,r->name,footprint);
      if (t < best) { best = t; winner = i; }
    }
  }
  printf("%s %s arg=%d live_B=%zu",check?"CHECK":"BEST",names[op],arg,footprint);
  if (!check) printf(" recipe=%s",recipes[winner].name);
  puts("");
  free(d.x-16); free(d.b-16); free(d.y-16); free(d.idx-16); free(want-16);
}

int main(int argc, char **argv)
{
  if (argc != 3) return 2;
  setvbuf(stdout,NULL,_IOLBF,0);
  cores = atoi(argv[1]); check = !strcmp(argv[2],"check");
  workers = omp_get_max_threads();
  if (!check && strcmp(argv[2],"l2") && strcmp(argv[2],"dram")) return 2;
  if (cores<=0 || workers<cores || workers>240 || (check && workers!=1)) return 2;
  int cpus[240], actual=0;
#pragma omp parallel
  {
#pragma omp single
    actual=omp_get_num_threads();
    cpus[omp_get_thread_num()]=sched_getcpu();
  }
  if (actual!=workers) return 2;
  if (!check) {
    cpu_set_t placed;
    CPU_ZERO(&placed);
    for (int i=0;i<workers;i++) {
      if (cpus[i]<0 || cpus[i]>=CPU_SETSIZE) return 2;
      CPU_SET(cpus[i],&placed);
    }
    const char *list=getenv("GOMP_CPU_AFFINITY");
    if (!list) return 2;
    for (int i=0;i<workers;i++) {
      char *end;
      long cpu=strtol(list,&end,10);
      if (end==list || cpu<0 || cpu>=CPU_SETSIZE || !CPU_ISSET(cpu,&placed)) return 2;
      CPU_CLR(cpu,&placed); list=end;
    }
  }
  printf("PLACEMENT cores=%d workers=%d cpus=",cores,workers);
  for (int i=0;i<workers;i++) printf("%s%d",i?",":"",cpus[i]);
  puts("");
  for (int i=0; i<count; i++)
    if (!i || recipes[i].op!=recipes[i-1].op || recipes[i].arg!=recipes[i-1].arg)
      sweep(recipes[i].op,recipes[i].arg,!strcmp(argv[2],"dram"));
  return 0;
}
