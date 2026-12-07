subroutine m08_expl(y, x, a, n)
  integer(8), value :: n
  real, value :: a
  real, intent(out) :: y(n)
  real, intent(in) :: x(n)
  integer(8) :: i
  do i = 1, n
    y(i) = a * x(i)
  end do
end subroutine
subroutine m08_assum(y, x, a)
  real, value :: a
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  integer(8) :: i
  do i = 1, size(y, kind=8)
    y(i) = a * x(i)
  end do
end subroutine
subroutine m08_arr(y, x, a)
  real, value :: a
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  y = a * x
end subroutine
subroutine m08_ptr(y, x, a)
  real, value :: a
  real, pointer, contiguous :: y(:), x(:)
  integer(8) :: i
  do i = 1, size(y, kind=8)
    y(i) = a * x(i)
  end do
end subroutine
