/* S15-71: interpreter state shared by the reduced dispatch loop and its card driver. */
typedef struct { unsigned char *ip; long *slots; } Frame;
struct VM { Frame frames[64]; int count; long n; long stack[256]; long *top; };
extern struct VM vm;
long run_k(void);
long run_g(void);
