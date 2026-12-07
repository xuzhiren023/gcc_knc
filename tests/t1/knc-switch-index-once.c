/* S15-74 (from S15-71): the switch-dispatch head of a bytecode interpreter
   (the shape of clox run()).  The opcode byte is a single-use load that TER
   forwards into the switch; on KNC it must be read once, into a register
   that both the range check and the jump-table index use, as GCC 5.1.1
   does.  Reading it twice (cmpb $10, -1(%rax); ja; movzbl -1(%rax), ...;
   jmp *) cost 4.03 TSC ticks per dispatch on the card (S15-71 probe).  */
// options: -O2 -march=knc
// scan-asm-func run: \A(?![\s\S]*\bcmpb\s+\$\d+, [^%\n]*\()
// scan-asm-func run: \bmovzbl\s+-?\d*\(%\w+\), %\w+\n(?:[^\n]*\n){0,2}?\s*cmp\w*\s+\$10, %\w+\n\s*ja\s+\S+\n\s*jmp\s+\*

typedef struct { unsigned char *ip; long *slots; } Frame;
struct VM { Frame frames[64]; int count; long n; long stack[256]; long *top; };
extern struct VM vm;

long
run (void)
{
  Frame *f = &vm.frames[vm.count - 1];
  for (;;)
    {
      switch (*f->ip++)
	{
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
