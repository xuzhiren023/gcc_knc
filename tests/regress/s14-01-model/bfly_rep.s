# Low-lane (replicated) zmm form of the same butterfly, as ADR-0014
# amendment 1 would have the compiler emit it: broadcast loads build the
# replicated home, dup-even/dup-odd by vpermd, flip by the {cdab} swizzle,
# stores by vpackstorelps under mask 0xf (exactly 16 bytes).
	.text
	.globl	bfly
	.type	bfly, @function
bfly:
	vmovaps	.LCtr(%rip), %zmm4
	vmovaps	.LCti(%rip), %zmm5
	vmovaps	.LCsg(%rip), %zmm8
	movl	$15, %eax
	kmov	%eax, %k1
	movl	$8, %r10d
.Lrep:
	xorl	%eax, %eax
	movslq	%r9d, %r11
	salq	$4, %r11
.Lloop:
	vbroadcastf32x4	(%rdx,%rax), %zmm1
	vbroadcastf32x4	(%rcx,%rax), %zmm2
	vbroadcastf32x4	(%r8,%rax), %zmm3
	vpermd	%zmm3, %zmm4, %zmm6
	vpermd	%zmm3, %zmm5, %zmm7
	vmulps	%zmm2{cdab}, %zmm8, %zmm9
	vmulps	%zmm6, %zmm2, %zmm10
	vfmadd231ps	%zmm7, %zmm9, %zmm10
	vaddps	%zmm10, %zmm1, %zmm11
	vsubps	%zmm10, %zmm1, %zmm12
	vpackstorelps	%zmm11, (%rdi,%rax){%k1}
	vpackstorelps	%zmm12, (%rsi,%rax){%k1}
	addq	$16, %rax
	cmpq	%r11, %rax
	jne	.Lloop
	decl	%r10d
	jne	.Lrep
	ret
	.size	bfly, .-bfly
	.section .rodata
	.align	64
.LCtr:	.long 0,0,2,2,0,0,2,2,0,0,2,2,0,0,2,2
.LCti:	.long 1,1,3,3,1,1,3,3,1,1,3,3,1,1,3,3
.LCsg:	.float -1.0,1.0,-1.0,1.0,-1.0,1.0,-1.0,1.0,-1.0,1.0,-1.0,1.0,-1.0,1.0,-1.0,1.0
