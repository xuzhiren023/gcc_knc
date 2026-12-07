// S14-01 / ADR-0014 amendment 1 (T1, compile only, red first): 16- and
// 32-byte GCC generic vectors compute with zmm arithmetic, not element-wise x87.
// Each kernel loads, computes and stores through pointers (the broadcast load
// and the packstore under the object's mask are the ADR's memory forms).
// options: -O2 -march=knc
// scan-asm-func add_v4sf: \bvaddps\s+[^\n]*%zmm\d+
// scan-asm-func add_v4sf: \bvbroadcastf32x4\b
// scan-asm-func add_v4sf: \bvpackstorelps\b
// scan-asm-func mul_v4sf: \bvmulps\s+[^\n]*%zmm\d+
// scan-asm-func fma_v4sf: \bvfmadd\w*ps\s+[^\n]*%zmm\d+
// scan-asm-func swp_v4sf: \{(?:cdab|badc|dacb)\}|\bvperm\w*\s+[^\n]*%zmm\d+
// scan-asm-func add_v2df: \bvaddpd\s+[^\n]*%zmm\d+
// scan-asm-func add_v2df: \bvbroadcastf32x4\b
// scan-asm-func add_v2df: \bvpackstorelpd\b
// scan-asm-func mul_v2df: \bvmulpd\s+[^\n]*%zmm\d+
// scan-asm-func fma_v2df: \bvfmadd\w*pd\s+[^\n]*%zmm\d+
// scan-asm-func swp_v2df: \{(?:cdab|badc|dacb)\}|\bvperm\w*\s+[^\n]*%zmm\d+
// scan-asm-func add_v8sf: \bvaddps\s+[^\n]*%zmm\d+
// scan-asm-func add_v8sf: \bvbroadcastf64x4\b
// scan-asm-func add_v8sf: \bvpackstorelps\b
// scan-asm-func mul_v8sf: \bvmulps\s+[^\n]*%zmm\d+
// scan-asm-func fma_v8sf: \bvfmadd\w*ps\s+[^\n]*%zmm\d+
// scan-asm-func swp_v8sf: \{(?:cdab|badc|dacb)\}|\bvperm\w*\s+[^\n]*%zmm\d+
// scan-asm-func add_v4df: \bvaddpd\s+[^\n]*%zmm\d+
// scan-asm-func add_v4df: \bvbroadcastf64x4\b
// scan-asm-func add_v4df: \bvpackstorelpd\b
// scan-asm-func mul_v4df: \bvmulpd\s+[^\n]*%zmm\d+
// scan-asm-func fma_v4df: \bvfmadd\w*pd\s+[^\n]*%zmm\d+
// scan-asm-func swp_v4df: \{(?:cdab|badc|dacb)\}|\bvperm\w*\s+[^\n]*%zmm\d+
// scan-asm-not: ^\s*f(?:ld|st|add|sub|mul|div|xch|chs)\w*\b
typedef float v4sf __attribute__((vector_size(16)));
typedef double v2df __attribute__((vector_size(16)));
typedef float v8sf __attribute__((vector_size(32)));
typedef double v4df __attribute__((vector_size(32)));
typedef int i4 __attribute__((vector_size(16)));
typedef long long i2 __attribute__((vector_size(16)));
typedef int i8 __attribute__((vector_size(32)));
typedef long long i4l __attribute__((vector_size(32)));

void add_v4sf (v4sf *r, const v4sf *a, const v4sf *b) { *r = *a + *b; }
void mul_v4sf (v4sf *r, const v4sf *a, const v4sf *b) { *r = *a * *b; }
void fma_v4sf (v4sf *r, const v4sf *a, const v4sf *b, const v4sf *c) { *r = *a * *b + *c; }
void swp_v4sf (v4sf *r, const v4sf *a) { *r = __builtin_shuffle (*a, (i4){1,0,3,2}); }
void add_v2df (v2df *r, const v2df *a, const v2df *b) { *r = *a + *b; }
void mul_v2df (v2df *r, const v2df *a, const v2df *b) { *r = *a * *b; }
void fma_v2df (v2df *r, const v2df *a, const v2df *b, const v2df *c) { *r = *a * *b + *c; }
void swp_v2df (v2df *r, const v2df *a) { *r = __builtin_shuffle (*a, (i2){1,0}); }
void add_v8sf (v8sf *r, const v8sf *a, const v8sf *b) { *r = *a + *b; }
void mul_v8sf (v8sf *r, const v8sf *a, const v8sf *b) { *r = *a * *b; }
void fma_v8sf (v8sf *r, const v8sf *a, const v8sf *b, const v8sf *c) { *r = *a * *b + *c; }
void swp_v8sf (v8sf *r, const v8sf *a) { *r = __builtin_shuffle (*a, (i8){1,0,3,2,5,4,7,6}); }
void add_v4df (v4df *r, const v4df *a, const v4df *b) { *r = *a + *b; }
void mul_v4df (v4df *r, const v4df *a, const v4df *b) { *r = *a * *b; }
void fma_v4df (v4df *r, const v4df *a, const v4df *b, const v4df *c) { *r = *a * *b + *c; }
void swp_v4df (v4df *r, const v4df *a) { *r = __builtin_shuffle (*a, (i4l){1,0,3,2}); }
