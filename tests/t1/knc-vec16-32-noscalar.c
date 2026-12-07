// S14-01 / ADR-0014 amendment 1 point 5 (T1, compile only, red first): code that
// uses no 16- or 32-byte vector type must not change.  The short modes are legal
// for explicit generic vectors only; basic-block SLP must not pick them for a
// 16-byte member-wise struct copy, a 16-byte _Complex double constant store or a
// 32-byte group of copies, nor raise the alignment of
// the complex object from 8 to 16 (found by the KNC asm comparison against knc:
// pr113623, pr25513, 20020323-1, bb-slp-1).  Those stay scalar moves: no
// 16/32-byte broadcast load, no pack store, no mask set up for one.
// options: -O2 -march=knc
// scan-asm-func copy16: \bmovq\s+gsrc\b[\s\S]*\bmovq\s+%r\w+, gdst\b
// scan-asm-func cstore16: \bfstpl\s+gz\b
// scan-asm-func copy32: \bmov[lq]\s+qsrc\b[\s\S]*\bmov[lq]\s+%\w+, qdst\b
// scan-asm-not: \bvpackstore\w*\b
// scan-asm-not: \bvbroadcast[fi](?:32x4|64x4)\b
// scan-asm-not: \bkmov\b
// scan-asm: \.align 8\n\s*\.type\s+gz\b
struct pair { long *a, *b; };
struct pair gsrc, gdst;
void copy16 (void) { gdst.a = gsrc.a; gdst.b = gsrc.b; }

_Complex double gz;
void cstore16 (void) { gz = 0.5; }

unsigned int qsrc[8], qdst[8];
void copy32 (void)
{
  unsigned int a = qsrc[0], b = qsrc[1], c = qsrc[2], d = qsrc[3];
  unsigned int e = qsrc[4], f = qsrc[5], g = qsrc[6], h = qsrc[7];
  qdst[0] = a; qdst[1] = b; qdst[2] = c; qdst[3] = d;
  qdst[4] = e; qdst[5] = f; qdst[6] = g; qdst[7] = h;
}
