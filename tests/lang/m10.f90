subroutine m10_expl(z, x, y, n)
  integer(8), value :: n
  real, intent(out) :: z(n)
  real, intent(in) :: x(n), y(n)
  integer(8) :: i
  do i = 1, n
    z(i) = max(x(i), y(i))
  end do
end subroutine
subroutine m10_assum(z, x, y)
  real, intent(out) :: z(:)
  real, intent(in) :: x(:), y(:)
  integer(8) :: i
  do i = 1, size(z, kind=8)
    z(i) = max(x(i), y(i))
  end do
end subroutine
subroutine m10_arr(z, x, y)
  real, intent(out) :: z(:)
  real, intent(in) :: x(:), y(:)
  z = max(x, y)
end subroutine
subroutine m10_merge(z, x, y)
  real, intent(out) :: z(:)
  real, intent(in) :: x(:), y(:)
  z = merge(x, y, x > y)
end subroutine
