// S15-118: 32-bit vector shifts, NOT and AND-NOT are IMCI instructions
// (Intel 327364-001 VPSLLD p.538, VPSLLVD p.541, VPSRAD p.544, VPSRAVD p.547,
// VPSRLD p.550, VPSRLVD p.553, VPANDND p.444, VPANDNQ p.447, VPXORD p.571,
// VPXORQ p.574), and loops using them vectorize.  IMCI has no 64-bit shift,
// so V8DI shifts are not tested here (the card check covers their scalar code).
// options: -O3
// scan-asm-func shl_imm: \bvpslld\s+\$1,\s*%zmm\d+,\s*%zmm\d+
// scan-asm-func lshr_imm: \bvpsrld\s+\$5,\s*%zmm\d+,\s*%zmm\d+
// scan-asm-func ashr_imm: \bvpsrad\s+\$31,\s*%zmm\d+,\s*%zmm\d+
// scan-asm-func shl_var: \bvpsllvd\s[^\n]*%zmm\d+
// scan-asm-func lshr_var: \bvpsrlvd\s[^\n]*%zmm\d+
// scan-asm-func ashr_var: \bvpsravd\s[^\n]*%zmm\d+
// scan-asm-func shl_scalar: \bvpsllvd\s[^\n]*%zmm\d+
// scan-asm-func not_v16si: \A(?![\s\S]*\bvpxord\b[\s\S]*\bvpxord\b)[\s\S]*\bvpxord\s[^\n]*%zmm\d+
// scan-asm-func not_v8di: \A(?![\s\S]*\bvpxorq\b[\s\S]*\bvpxorq\b)[\s\S]*\bvpxorq\s[^\n]*%zmm\d+
// scan-asm-func andn_v16si: \A(?![\s\S]*\bvpxor)[\s\S]*\bvpandnd\s[^\n]*%zmm\d+
// scan-asm-func andn_v8di: \A(?![\s\S]*\bvpxor)[\s\S]*\bvpandnq\s[^\n]*%zmm\d+
// scan-asm-func xorand_v16si: \A(?![\s\S]*\bvpxor)[\s\S]*\bvpandnd\s[^\n]*%zmm\d+
// scan-asm-func loop_shl3: \A(?![\s\S]*\bvpsllvd\b)[\s\S]*\bvpslld\s+\$3,\s*%zmm\d+,\s*%zmm\d+
// scan-asm-func loop_andn: \bvpandnd\s[^\n]*%zmm\d+
// scan-asm-func loop_lshr: \bvpsrlvd\s[^\n]*%zmm\d+
// scan-asm-func loop_ashr: \bvpsravd\s[^\n]*%zmm\d+
// scan-asm-func loop_west: \A(?![\s\S]*\bvps(?:ll|rl)vd\b)[\s\S]*\bvpslld\s+\$1,[\s\S]*\bvpsrld\s+\$31,
// scan-asm-func loop_shlv: \bvpsllvd\s[^\n]*%zmm\d+
// scan-asm-not: \bnot[lq]\b|\bs[ah][lr][lq]?\b|%(?:xmm|ymm)\d

typedef unsigned v16su __attribute__ ((vector_size (64)));
typedef int v16si __attribute__ ((vector_size (64)));
typedef long long v8di __attribute__ ((vector_size (64)));

void shl_imm (v16su *r, const v16su *a) { *r = *a << 1; }
void lshr_imm (v16su *r, const v16su *a) { *r = *a >> 5; }
void ashr_imm (v16si *r, const v16si *a) { *r = *a >> 31; }
void shl_var (v16su *r, const v16su *a, const v16su *b) { *r = *a << *b; }
void lshr_var (v16su *r, const v16su *a, const v16su *b) { *r = *a >> *b; }
void ashr_var (v16si *r, const v16si *a, const v16si *b) { *r = *a >> *b; }
void shl_scalar (v16su *r, const v16su *a, int n) { *r = *a << n; }
void not_v16si (v16si *r, const v16si *a) { *r = ~*a; }
void not_v8di (v8di *r, const v8di *a) { *r = ~*a; }
void andn_v16si (v16si *r, const v16si *a, const v16si *b) { *r = *a & ~*b; }
void andn_v8di (v8di *r, const v8di *a, const v8di *b) { *r = ~*a & *b; }
void xorand_v16si (v16si *r, const v16si *a, const v16si *b) { *r = *a ^ (*a & *b); }

#define N 1024
unsigned ux[N], uy[N], um[N];
int sx[N], sy[N];

void loop_shl3 (void) { for (int i = 0; i < N; i++) uy[i] = ux[i] << 3; }
void loop_andn (void) { for (int i = 0; i < N; i++) uy[i] = ~ux[i] & um[i]; }
void loop_lshr (int s) { for (int i = 0; i < N; i++) uy[i] = ux[i] >> s; }
void loop_ashr (int s) { for (int i = 0; i < N; i++) sy[i] = sx[i] >> s; }
void loop_west (void) { for (int i = 1; i < N; i++) uy[i] = (ux[i] << 1) | (ux[i - 1] >> 31); }
void loop_shlv (void) { for (int i = 0; i < N; i++) uy[i] = ux[i] << (um[i] & 31); }
