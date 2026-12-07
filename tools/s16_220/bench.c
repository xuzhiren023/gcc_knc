/* Use the S16-217 scalar oracle, plain hand gather, worker slices and timer. */
#define main memroof_entry
#include "sweep.c"
#undef main

extern compiled_fn base, candidate;
typedef void csr_fn(int, const int *, const int *, const double *, const double *, double *, int);
extern csr_fn base_scalar, candidate_scalar, base_gather, truth_scalar;

static void lookup_case(enum access op, int dram)
{
  int target = dram ? (1<<26)/workers : 65536*cores/(2*workers);
  int shard = (target + (dram ? 63 : 0)) & ~63;
  int n = workers*shard;
  data d = {buffer(n), NULL, NULL, (int *)buffer(n), n, shard, op==CLUSTER ? 8 : 1};
#pragma omp parallel for schedule(static)
  for (int i=0; i<n; ++i) {
    d.x[i] = mixed(i+777);
    int span = dram ? n : shard;
    int origin = dram ? 0 : (i/shard)*shard;
    word h = mixed(i+99);
    if (op==CLUSTER) {
      h = mixed(i/8+117);
      d.idx[i] = origin + h%(span/16)*16 + (h>>16)%9 + i%8;
    } else d.idx[i] = origin + h%span;
  }
  body *hand = NULL;
  for (int i=0; i<count; ++i)
    if (recipes[i].op==op && recipes[i].arg==d.arg
        && !strcmp(recipes[i].name,"base-0-0-1-vmovaps"))
      hand=recipes[i].run;
  word expected = run_shards(op,d,NULL,0);
  if (!hand || !expected) exit(2);
  size_t bytes = (size_t)n*8;
  measure(op,d,NULL,expected,base,NULL,"before",bytes);
  measure(op,d,NULL,expected,candidate,NULL,"after",bytes);
  measure(op,d,NULL,expected,NULL,hand,"hand",bytes);
  free(d.x-16);
  free(d.idx-16);
}

static void rows(csr_fn *fn, int nr, const int *rp, const int *col,
                 const double *val, const double *x, double *out)
{
#pragma omp parallel
  {
    int t = omp_get_thread_num(), nt = omp_get_num_threads();
    int lo = (long)nr*t/nt, hi = (long)nr*(t+1)/nt;
    fn(hi-lo,rp+lo,col,val,x,out+lo,rp[nr]);
  }
}

static void csr_case(int length)
{
  int nr = 240*1024, nx = 1<<20, nnz = nr*length;
  int *rp = malloc((nr+1)*sizeof *rp), *col = malloc(nnz*sizeof *col);
  double *x = malloc(nx*sizeof *x), *val = malloc(nnz*sizeof *val);
  double *out = malloc(nr*sizeof *out), *want = malloc(nr*sizeof *want);
  if (!rp || !col || !x || !val || !out || !want) exit(2);
#pragma omp parallel for schedule(static)
  for (int i=0; i<=nr; ++i) rp[i] = i*length;
#pragma omp parallel for schedule(static)
  for (int i=0; i<nx; ++i) x[i] = (int)(mixed(i+777)%9)-4;
#pragma omp parallel for schedule(static)
  for (int j=0; j<nnz; ++j) {
    col[j] = (mixed(j/8+117)%(nx/8))*8 + j%8;
    val[j] = (int)(mixed(j+99)%7)-3;
  }
  rows(truth_scalar,nr,rp,col,val,x,want);
  csr_fn *arms[] = {base_scalar,candidate_scalar,base_gather};
  const char *labels[] = {"before","after","hand-ordered"};
  for (int rep=-1; rep<5; ++rep)
    for (int j=0; j<3; ++j) {
      int arm = (rep+j+3)%3;
      double start = omp_get_wtime();
      rows(arms[arm],nr,rp,col,val,x,out);
      double dt = omp_get_wtime()-start;
      if (memcmp(want,out,nr*sizeof *out)) {
        printf("MISMATCH csr rows=%d length=%d arm=%s\n",nr,length,labels[arm]);
        exit(1);
      }
      if (rep>=0)
        printf("ROW csr rows=%d length=%d workers=%d arm=%s sample=%d seconds=%.9f\n",
               nr,length,workers,labels[arm],rep,dt);
    }
  free(rp); free(col); free(x); free(val); free(out); free(want);
}

int main(void)
{
  setvbuf(stdout,NULL,_IOLBF,0);
  cores = 60;
  workers = omp_get_max_threads();
  if (workers!=60 && workers!=120 && workers!=240) return 2;
  int cpus[240];
#pragma omp parallel
  {
    if (omp_get_num_threads()!=workers) exit(2);
    cpus[omp_get_thread_num()] = sched_getcpu();
  }
  printf("PLACEMENT workers=%d cpus=",workers);
  for (int i=0; i<workers; ++i) printf("%s%d",i?",":"",cpus[i]);
  puts("");
  for (int dram=0; dram<=1; ++dram) {
    lookup_case(RANDOM,dram);
    lookup_case(CLUSTER,dram);
  }
  csr_case(27);
  puts("PASS indexed timings exact");
  return 0;
}
