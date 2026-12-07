// S5-13: the conditional gather must use the compare mask, directly or copied
// with kmov because the gather consumes it and the masked store still needs it.
// The destination is aligned to permit the existing KNC masked-store lowering.
// kortest reads both mask operands and writes only the flags.
// Anchor the write check at line start and require a mnemonic after indentation.
// options: -O3 -fvect-cost-model=unlimited
// scan-asm-func masked_gather: \bvpcmpd\s+\$4,[^\n]*,\s*%k(?P<cmp>[0-7])\s*\n(?:(?!^[ \t]*(?!kortest\b)\S[^\n]*,\s*%k(?P=cmp)\s*$)[\s\S])*?(?:\bkmov\s+%k(?P=cmp),\s*%k(?P<copy>[1-7])\s*\n[\s\S]*?)?\bvgatherdps\s+[^\n]*\{%k(?(copy)(?P=copy)|(?P=cmp))\}
// scan-asm-func masked_gather: ^\s*(?P<label>\.L[\w.$]+|[0-9]+):\s*\n\s*vgatherdps\s+[^\n]*\{%k(?P<mask>[1-7])\}\s*\n\s*kortest\s+%k(?P=mask),\s*%k(?P=mask)\s*\n\s*jn(?:e|z)\s+(?P=label)b?\b
// scan-asm-func masked_scatter: \bvpcmpd\s+\$4,[^\n]*,\s*%k(?P<cmp>[0-7])\s*\n(?:(?!^[ \t]*(?!kortest\b)\S[^\n]*,\s*%k(?P=cmp)\s*$)[\s\S])*?(?:\bkmov\s+%k(?P=cmp),\s*%k(?P<copy>[1-7])\s*\n[\s\S]*?)?\bvscatterdps\s+[^\n]*\{%k(?(copy)(?P=copy)|(?P=cmp))\}
// scan-asm-func masked_scatter: ^\s*(?P<label>\.L[\w.$]+|[0-9]+):\s*\n\s*vscatterdps\s+[^\n]*\{%k(?P<mask>[1-7])\}\s*\n\s*kortest\s+%k(?P=mask),\s*%k(?P=mask)\s*\n\s*jn(?:e|z)\s+(?P=label)b?\b
float a_masked[1024] __attribute__((aligned(64)));
int idx_masked[1024] __attribute__((aligned(64)));
int m[1024] __attribute__((aligned(64)));

void masked_gather (const float *restrict b)
{
  for (int i = 0; i < 1024; ++i)
    if (m[i])
      a_masked[i] = b[idx_masked[i]];
}

// The contiguous source is aligned for the KNC masked load.
void masked_scatter (float *restrict b)
{
  for (int i = 0; i < 1024; ++i)
    if (m[i])
      b[idx_masked[i]] = a_masked[i];
}
