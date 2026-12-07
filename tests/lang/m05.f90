subroutine m05_expl(y, x, idx, n)
  integer(8), value :: n
  real, intent(out) :: y(n)
  real, intent(in) :: x(*)
  integer, intent(in) :: idx(n)
  integer(8) :: i
  do i = 1, n
    y(i) = x(idx(i))
  end do
end subroutine
subroutine m05_assum(y, x, idx)
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  integer, intent(in) :: idx(:)
  integer(8) :: i
  do i = 1, size(idx, kind=8)
    y(i) = x(idx(i))
  end do
end subroutine
subroutine m05_vsub(y, x, idx)
  real, intent(out) :: y(:)
  real, intent(in) :: x(:)
  integer, intent(in) :: idx(:)
  y = x(idx)
end subroutine
