function m13_expl(x, n) result(s)
  integer(8), value :: n
  integer, intent(in) :: x(n)
  integer :: s
  integer(8) :: i
  s = 0
  do i = 1, n
    s = s + x(i)
  end do
end function
function m13_assum(x) result(s)
  integer, intent(in) :: x(:)
  integer :: s
  integer(8) :: i
  s = 0
  do i = 1, size(x, kind=8)
    s = s + x(i)
  end do
end function
function m13_sum(x) result(s)
  integer, intent(in) :: x(:)
  integer :: s
  s = sum(x)
end function
