! S16-81: Fortran's default disables math errno.
#ifdef AUDIT_MATH
subroutine fortran_exponential(y, x, n)
  implicit none
  integer, intent(in) :: n
  real, intent(in) :: x(n)
  real, intent(out) :: y(n)
  integer :: i

  do i = 1, n
    y(i) = exp(x(i))
  end do
end subroutine fortran_exponential
#elif defined(AUDIT_AUTOPAR)
real function minimum(x, n)
  implicit none
  integer, intent(in) :: n
  real, intent(in) :: x(n)
  integer :: i

  minimum = huge(0.0)
  do i = 1, n
    minimum = min(minimum, x(i))
  end do
end function minimum

real function maximum(x, n)
  implicit none
  integer, intent(in) :: n
  real, intent(in) :: x(n)
  integer :: i

  maximum = -huge(0.0)
  do i = 1, n
    maximum = max(maximum, x(i))
  end do
end function maximum
#endif
