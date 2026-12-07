subroutine m17_expl(y, x, n)
  integer(8), value :: n
  real, intent(out) :: y(n)
  real, intent(in) :: x(n)
  integer(8) :: i
  do i = 1, n
    y(i) = x(n + 1 - i)
  end do
end subroutine
subroutine m17_assum(y, x)
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  integer(8) :: i, n
  n = size(x, kind=8)
  do i = 1, n
    y(i) = x(n + 1 - i)
  end do
end subroutine
subroutine m17_sect(y, x)
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  y = x(size(x):1:-1)
end subroutine
