// options: -O2 -march=knc -fno-tree-vectorize -ftree-parallelize-loops -mknc-adaptive-autopar -mknc-phinix-region-report -fchecking=1 -fdump-tree-parloops2=stderr
// options: -O3 -march=knc -fno-tree-vectorize -ftree-parallelize-loops -mknc-adaptive-autopar -mknc-phinix-region-report -fchecking=1 -fdump-tree-parloops2=stderr
// S16-247 splits stream into a forwarding entry plus stream.knc_parallel.0 (priced entry, holds the chooser and
// serial region) and stream.knc_serial.1, so the scans anchor on the priced entry.
// Follow each decline edge to the PHINIX reason. S16-239 can place other
// blocks between the chooser's decline block and the shared PHI.
// scan-output: ^;; Function stream\.knc_parallel\.0 \((?:(?!^;; Function)[\s\S])*?^  <bb (\d+)>[^\n]*\n(?:  \w+ = [^\n]+;\n)*?  (\w+) = __knc_autopar_choose_v4 \([^;\n]+, &(__knc_autopar_site\.\d+)\);\n  (\w+) = \3\[0\];\n  (\w+) = \(unsigned int\) \4;\n  (\w+) = \(unsigned int\) \2;\n  if \(\6 > 1\)\n    goto [^\n]+\n  else\n    goto <bb (\d+)>;(?:(?!^;; Function)[\s\S])*?^  <bb \7>[^\n]*\n  \w+ = \3\[1\];\n(?:(?!^;; Function)[\s\S])*?^  # (\w+) = PHI <[^>\n]*\b\5\(\7\)[^>\n]*>(?:(?!^;; Function)[\s\S])*?__knc_phinix_serial \([^,\n]+, \8,
// scan-output: ^;; Function stream\.knc_parallel\.0 \((?:(?!^;; Function)[\s\S])*?^  <bb (\d+)>[^\n]*\n(?:  \w+ = [^\n]+;\n)*?  (\w+) = \w+ > \d+;\n  if \(\2 != 0\)\n    goto [^\n]+\n  else\n    goto <bb (\d+)>;(?:(?!^;; Function)[\s\S])*?^  <bb \3>[^\n]*\n  # (\w+) = PHI <[^>\n]*\b4\(\1\)[^>\n]*>(?:(?!^;; Function)[\s\S])*?__knc_phinix_serial \([^,\n]+, \4,
// scan-asm-func zero3: \b(?:call|jmp)\s+__knc_phinix_serial\b

/* S16-188: NPB-MG zero3 in C.  Keep the stores visible to parloops.  */
__attribute__ ((optimize ("no-tree-loop-distribute-patterns")))
void
zero3 (int n1, int n2, int n3, double z[n3][n2][n1])
{
  for (int k = 0; k < n3; ++k)
    for (int j = 0; j < n2; ++j)
      for (int i = 0; i < n1; ++i)
        z[k][j][i] = 0.0;
}

void
stream (double *out, const double *in, int n)
{
  for (int i = 0; i < n; ++i)
    out[i] = 2.0 * in[i];
}
