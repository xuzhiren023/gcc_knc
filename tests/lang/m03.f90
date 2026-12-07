subroutine m03_expl(y, x, b, a, n)
  integer(8), value :: n
  real, value :: a
  real, intent(out) :: y(n)
  real, intent(in) :: x(n), b(n)
  integer(8) :: i
  do i = 1, n
    y(i) = a * x(i) + b(i)
  end do
end subroutine
subroutine m03_assum(y, x, b, a)
  real, value :: a
  real, intent(out) :: y(:)
  real, intent(in) :: x(:), b(:)
  integer(8) :: i
  do i = 1, size(y, kind=8)
    y(i) = a * x(i) + b(i)
  end do
end subroutine
subroutine m03_arr(y, x, b, a)
  real, value :: a
  real, intent(out) :: y(:)
  real, intent(in) :: x(:), b(:)
  y = a * x + b
end subroutine
subroutine m03_ptr(y, x, b, a)
  real, value :: a
  real, pointer, contiguous :: y(:), x(:), b(:)
  integer(8) :: i
  do i = 1, size(y, kind=8)
    y(i) = a * x(i) + b(i)
  end do
end subroutine
subroutine m03_dc(y, x, b, a, n)
  integer(8), value :: n
  real, value :: a
  real, intent(out) :: y(n)
  real, intent(in) :: x(n), b(n)
  integer(8) :: i
  do concurrent (i = 1:n)
    y(i) = a * x(i) + b(i)
  end do
end subroutine
