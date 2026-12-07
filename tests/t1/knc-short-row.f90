! S16-271: short-row promotion in Fortran.  The T1 kernel
! dest(r,i) += rhs(c,i) * lhs(r,c) (tests/t1/knc-short-row.c), written in
! Fortran's column-major order so that the short index i is contiguous, with
! a run-time n <= 16: explicit-shape (fc_expl) and assumed-shape (fc_asum)
! dummies.  The c loop keeps the row in a register (one FMA, no store, no
! scatter, at most one gather per c).
! options: -O3 -march=knc -fopt-info-vec-loop
! options: -O2 -march=knc -mphinix -fopt-info-vec-loop
! scan-asm-func fc_expl_: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
! scan-asm-func fc_asum_: (?m)^(\.L\d+):[^\n]*\n(?:(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?(?:[^\n]*\bvgatherdps\b[^\n]*\n(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?)?[^\n]*\bvfmadd\d+ps\b[^\n]*\n)+(?:(?![^\n]*\b(?:vgather\w+|vscatter\w+|vpackstore\w+|vfmadd\w+)\b|[^\n]*\bv\w+\s+%zmm\d+,\s*[^\n%]*\()[^\n]*\n)*?\s*j\w+\s+\1\s*$
! scan-output: knc-short-row\.f90:(?:18|19|20|21):\d+: optimized: short row kept in a register
! scan-output: knc-short-row\.f90:(?:31|32|33|34):\d+: optimized: short row kept in a register
subroutine fc_expl (dest, lhs, rhs, n, nk, nr)
  integer, intent(in) :: n, nk, nr
  real, intent(inout) :: dest(n, nr)
  real, intent(in) :: lhs(nk, nr), rhs(n, nk)
  integer :: r, c, i
  do r = 1, nr
    do c = 1, nk
      do i = 1, n
        dest(i, r) = dest(i, r) + rhs(i, c) * lhs(c, r)
      end do
    end do
  end do
end subroutine fc_expl

subroutine fc_asum (dest, lhs, rhs)
  real, intent(inout) :: dest(:, :)
  real, intent(in) :: lhs(:, :), rhs(:, :)
  integer :: r, c, i
  do r = 1, size (dest, 2)
    do c = 1, size (lhs, 1)
      do i = 1, size (dest, 1)
        dest(i, r) = dest(i, r) + rhs(i, c) * lhs(c, r)
      end do
    end do
  end do
end subroutine fc_asum
