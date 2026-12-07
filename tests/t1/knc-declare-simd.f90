! S15-05 (ADR-0014 amendment 2): Fortran declare simd under -march=knc gets the
! same single clone family as C (ISA letter k, 16 lanes for default real and
! integer, 8 for double precision).  Scanned by tools/s15_05_checks.py.
module s15_05
  implicit none
contains
  function fpoly (x) result (r)
    !$omp declare simd (fpoly) notinbranch
    !GCC$ ATTRIBUTES NOINLINE :: fpoly
    real, value :: x
    real :: r
    r = x * x + 1.0
  end function fpoly

  function fgate (x) result (r)
    !$omp declare simd (fgate) inbranch
    !GCC$ ATTRIBUTES NOINLINE :: fgate
    real, value :: x
    real :: r
    r = x * 3.0 - 2.0
  end function fgate

  function framp (x, a, i) result (r)
    !$omp declare simd (framp) notinbranch uniform (a) linear (i:1)
    !GCC$ ATTRIBUTES NOINLINE :: framp
    real, value :: x, a
    integer, value :: i
    real :: r
    r = x * a + real (i)
  end function framp

  function fdpoly (x) result (r)
    !$omp declare simd (fdpoly) notinbranch
    !GCC$ ATTRIBUTES NOINLINE :: fdpoly
    double precision, value :: x
    double precision :: r
    r = x * x + 1.0d0
  end function fdpoly

  subroutine call_fpoly (y, x, n)
    integer, intent (in) :: n
    real, intent (in) :: x(n)
    real, intent (out) :: y(n)
    integer :: i
    !$omp simd
    do i = 1, n
      y(i) = fpoly (x(i))
    end do
  end subroutine call_fpoly

  subroutine call_fgate (y, x, n)
    integer, intent (in) :: n
    real, intent (in) :: x(n)
    real, intent (inout) :: y(n)
    integer :: i
    !$omp simd
    do i = 1, n
      if (x(i) > 0.0) y(i) = fgate (x(i))
    end do
  end subroutine call_fgate

  subroutine call_framp (y, x, a, n)
    integer, intent (in) :: n
    real, intent (in) :: x(n), a
    real, intent (out) :: y(n)
    integer :: i
    !$omp simd
    do i = 1, n
      y(i) = framp (x(i), a, i)
    end do
  end subroutine call_framp

  subroutine call_fdpoly (y, x, n)
    integer, intent (in) :: n
    double precision, intent (in) :: x(n)
    double precision, intent (out) :: y(n)
    integer :: i
    !$omp simd
    do i = 1, n
      y(i) = fdpoly (x(i))
    end do
  end subroutine call_fdpoly
end module s15_05
