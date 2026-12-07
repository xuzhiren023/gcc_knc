unsigned char u8[1024] __attribute__((aligned(64)));
signed char s8[1024] __attribute__((aligned(64)));
int i32[1024] __attribute__((aligned(64)));
float f[1024] __attribute__((aligned(64)));
void m15_c(void) { for (int i = 0; i < 1024; ++i) f[i] = u8[i]; }
void m15_c_s8(void) { for (int i = 0; i < 1024; ++i) i32[i] = s8[i]; }
