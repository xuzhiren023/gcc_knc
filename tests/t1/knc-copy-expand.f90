! S17C-05: Fortran array assignment c = a and c(1:n) = a(1:n) reach the middle
! end as a memcpy or memmove of the whole array, and the k1om glibc routine is
! a scalar 8-byte copy without prefetch (S15-08).  From
! --param=knc-copy-loop-min bytes (64 on KNC) the copy becomes the word loop
! the vectorizer expands, as the explicit do loop does (S15-66).
! options: -O2 -march=knc
! scan-asm-func ce_whole_: \A(?![\s\S]*\b(?:memcpy|memmove)\b)[\s\S]*(?:vmov\w*pd|vpackstorelq)\s+%zmm\d+,
! scan-asm-func ce_section_: \A(?![\s\S]*\b(?:memcpy|memmove)\b)[\s\S]*(?:vmov\w*pd|vpackstorelq)\s+%zmm\d+,
! scan-asm-func ce_small_: \A(?![\s\S]*%zmm)(?![\s\S]*\b(?:memcpy|memmove)\b)
module ce_mod
  integer, parameter :: n = 16777216
  real(8) :: a(n), c(n)
  real(8) :: ta(4), tc(4)
end module

subroutine ce_whole ()
  use ce_mod
  c = a
end subroutine

subroutine ce_section ()
  use ce_mod
  c(1:n) = a(1:n)
end subroutine

subroutine ce_small ()
  use ce_mod
  tc = ta
end subroutine
