subroutine m06_expl(y, x, idx, n)
  integer(8), value :: n
  real, intent(inout) :: y(*)
  real, intent(in) :: x(n)
  integer, intent(in) :: idx(n)
  integer(8) :: i
  do i = 1, n
    y(idx(i)) = x(i)
  end do
end subroutine
subroutine m06_assum(y, x, idx)
  real, intent(inout) :: y(:)
  real, intent(in) :: x(:)
  integer, intent(in) :: idx(:)
  integer(8) :: i
  do i = 1, size(idx, kind=8)
    y(idx(i)) = x(i)
  end do
end subroutine
subroutine m06_vsub(y, x, idx)
  real, intent(inout) :: y(:)
  real, intent(in) :: x(:)
  integer, intent(in) :: idx(:)
  y(idx) = x
end subroutine
