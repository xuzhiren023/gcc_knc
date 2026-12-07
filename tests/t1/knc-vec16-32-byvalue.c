// S14-01 / ADR-0014 amendment 1 point 4 (T1, compile only, red first): 16- and
// 32-byte vectors pass by value in the zmm0-zmm7 sequence and return in zmm0.
// Today a 16-byte one is a hard error and a 32-byte one warns (-Wpsabi); under
// -march=knc neither may happen, so -Werror=psabi makes the warning fatal.
// Only the low 16/32 bytes of an argument are defined at the boundary, so sum_*
// must replicate each argument (vpermf32x4 or equivalent, two of them) before the
// lane-wise add into zmm0, then return; a bare vadd would add garbage upper lanes.
// options: -O2 -march=knc -Wall -Werror=psabi
// scan-asm-func sum_v4sf: (?:\bvperm\w*\s[^\n]*\n[\s\S]*?){2}\bvaddps\s+[^\n]*%zmm0\s*\n\s*ret\b
// scan-asm-func rt_v4sf: \bcall\s+id_v4sf\b[\s\S]*\b(?:call|jmp)\s+sum_v4sf\b
// scan-asm-func sum_v2df: (?:\bvperm\w*\s[^\n]*\n[\s\S]*?){2}\bvaddpd\s+[^\n]*%zmm0\s*\n\s*ret\b
// scan-asm-func rt_v2df: \bcall\s+id_v2df\b[\s\S]*\b(?:call|jmp)\s+sum_v2df\b
// scan-asm-func sum_v8sf: (?:\bvperm\w*\s[^\n]*\n[\s\S]*?){2}\bvaddps\s+[^\n]*%zmm0\s*\n\s*ret\b
// scan-asm-func rt_v8sf: \bcall\s+id_v8sf\b[\s\S]*\b(?:call|jmp)\s+sum_v8sf\b
// scan-asm-func sum_v4df: (?:\bvperm\w*\s[^\n]*\n[\s\S]*?){2}\bvaddpd\s+[^\n]*%zmm0\s*\n\s*ret\b
// scan-asm-func rt_v4df: \bcall\s+id_v4df\b[\s\S]*\b(?:call|jmp)\s+sum_v4df\b
// scan-asm-not: ^\s*f(?:ld|st|add|sub|mul|div|xch|chs)\w*\b
typedef float v4sf __attribute__((vector_size(16)));
typedef double v2df __attribute__((vector_size(16)));
typedef float v8sf __attribute__((vector_size(32)));
typedef double v4df __attribute__((vector_size(32)));

__attribute__((noinline)) v4sf id_v4sf (v4sf x) { return x; }
__attribute__((noinline)) v4sf sum_v4sf (v4sf a, v4sf b) { return a + b; }
v4sf rt_v4sf (v4sf a, v4sf b) { return sum_v4sf (id_v4sf (a), b); }
v4sf ten_v4sf (v4sf a, v4sf b, v4sf c, v4sf d, v4sf e, v4sf f, v4sf g, v4sf h, v4sf i, v4sf j)
{ return a + b + c + d + e + f + g + h + i + j; }
__attribute__((noinline)) v2df id_v2df (v2df x) { return x; }
__attribute__((noinline)) v2df sum_v2df (v2df a, v2df b) { return a + b; }
v2df rt_v2df (v2df a, v2df b) { return sum_v2df (id_v2df (a), b); }
v2df ten_v2df (v2df a, v2df b, v2df c, v2df d, v2df e, v2df f, v2df g, v2df h, v2df i, v2df j)
{ return a + b + c + d + e + f + g + h + i + j; }
__attribute__((noinline)) v8sf id_v8sf (v8sf x) { return x; }
__attribute__((noinline)) v8sf sum_v8sf (v8sf a, v8sf b) { return a + b; }
v8sf rt_v8sf (v8sf a, v8sf b) { return sum_v8sf (id_v8sf (a), b); }
v8sf ten_v8sf (v8sf a, v8sf b, v8sf c, v8sf d, v8sf e, v8sf f, v8sf g, v8sf h, v8sf i, v8sf j)
{ return a + b + c + d + e + f + g + h + i + j; }
__attribute__((noinline)) v4df id_v4df (v4df x) { return x; }
__attribute__((noinline)) v4df sum_v4df (v4df a, v4df b) { return a + b; }
v4df rt_v4df (v4df a, v4df b) { return sum_v4df (id_v4df (a), b); }
v4df ten_v4df (v4df a, v4df b, v4df c, v4df d, v4df e, v4df f, v4df g, v4df h, v4df i, v4df j)
{ return a + b + c + d + e + f + g + h + i + j; }
