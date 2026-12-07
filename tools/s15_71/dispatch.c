/* S15-71: reduced switch-dispatch head of a bytecode interpreter (the shape of clox run()).
   The frame's ip lives in memory and is bumped before the switch; the opcode byte indexes a jump table.
   GCC-KNC 16 -O2 (and x86-64 GCC 14) emit  cmpb $10,-1(%rax); ja; movzbl -1(%rax),%esi; jmp *tbl(,%rsi,8):
   the byte is loaded twice and the jump index comes from the load just before the jump. GCC 5.1.1 emits
   movzbl -1(%rdx),%eax; cmpb $10,%al; ja; jmp *tbl(,%rax,8). Build with -DRUN=<name>. */
#include "dispatch.h"

long RUN(void)
{
  Frame *f = &vm.frames[vm.count - 1];
  for (;;) {
    switch (*f->ip++) {
    case 0: *vm.top++ = f->slots[*f->ip++]; break;
    case 1: *vm.top++ = 1; break;
    case 2: *vm.top++ = 2; break;
    case 3: *vm.top++ = 3; break;
    case 4: vm.top--; break;
    case 5: vm.top[-2] = vm.top[-2] == vm.top[-1]; vm.top--; break;
    case 6: vm.top[-2] += vm.top[-1]; vm.top--; break;
    case 7: vm.top[-2] -= vm.top[-1]; vm.top--; break;
    case 8: if (vm.top[-1]) f->ip++; else f->ip += *f->ip; break;
    case 9: if (--vm.n) f->ip -= *f->ip; else return 0; break;
    case 10: return *--vm.top;
    }
  }
}
