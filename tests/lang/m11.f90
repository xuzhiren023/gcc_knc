module m11mod
  integer, parameter :: n = 16777216
  real(8) :: a(n), c(n)
end module
subroutine m11_expl()
  use m11mod
  integer :: j
  do j = 1, n
    c(j) = a(j)
  end do
end subroutine
subroutine m11_arr()
  use m11mod
  c = a
end subroutine
subroutine m11_sect()
  use m11mod
  c(1:n) = a(1:n)
end subroutine
