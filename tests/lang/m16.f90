module m16mod
  integer, parameter :: n = 1048576
  real :: sa(n), sb(n)
end module
subroutine m16_expl()
  use m16mod
  integer :: i
  do i = 1, n
    sb(i) = 2.0 * sa(i)
  end do
end subroutine
subroutine m16_arr()
  use m16mod
  sb = 2.0 * sa
end subroutine
subroutine m16_dummy(y, x, a, n)
  integer(8), value :: n
  real, value :: a
  real, intent(out) :: y(n)
  real, intent(in) :: x(n)
  integer(8) :: i
  do i = 1, n
    y(i) = a * x(i)
  end do
end subroutine
