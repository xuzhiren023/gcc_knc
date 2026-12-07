function m04_expl(x, n) result(s)
  integer(8), value :: n
  real, intent(in) :: x(n)
  real :: s
  integer(8) :: i
  s = 0
  do i = 1, n
    s = s + x(i)
  end do
end function
function m04_assum(x) result(s)
  real, intent(in) :: x(:)
  real :: s
  integer(8) :: i
  s = 0
  do i = 1, size(x, kind=8)
    s = s + x(i)
  end do
end function
function m04_sum(x) result(s)
  real, intent(in) :: x(:)
  real :: s
  s = sum(x)
end function
function m04_ptr(x) result(s)
  real, pointer, contiguous :: x(:)
  real :: s
  integer(8) :: i
  s = 0
  do i = 1, size(x, kind=8)
    s = s + x(i)
  end do
end function
