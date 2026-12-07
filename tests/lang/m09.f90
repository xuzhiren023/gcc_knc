subroutine m09_expl(y, x, n)
  integer(8), value :: n
  real, intent(out) :: y(n)
  real, intent(in) :: x(n)
  integer(8) :: i
  do i = 1, n
    y(i) = sin(x(i))
  end do
end subroutine
subroutine m09_assum(y, x)
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  integer(8) :: i
  do i = 1, size(y, kind=8)
    y(i) = sin(x(i))
  end do
end subroutine
subroutine m09_arr(y, x)
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  y = sin(x)
end subroutine
