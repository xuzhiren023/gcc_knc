subroutine m07_expl(z, x, y, n)
  integer(8), value :: n
  real, intent(out) :: z(n)
  real, intent(in) :: x(n), y(n)
  integer(8) :: i
  do i = 1, n
    z(i) = x(i) + y(i)
  end do
end subroutine
subroutine m07_assum(z, x, y)
  real, intent(out) :: z(:)
  real, intent(in) :: x(:), y(:)
  integer(8) :: i
  do i = 1, size(z, kind=8)
    z(i) = x(i) + y(i)
  end do
end subroutine
subroutine m07_arr(z, x, y)
  real, intent(out) :: z(:)
  real, intent(in) :: x(:), y(:)
  z = x + y
end subroutine
subroutine m07_ptr(z, x, y)
  real, pointer, contiguous :: z(:), x(:), y(:)
  integer(8) :: i
  do i = 1, size(z, kind=8)
    z(i) = x(i) + y(i)
  end do
end subroutine
