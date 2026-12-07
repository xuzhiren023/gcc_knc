! S15-62 QUADPACK latency driver (project code). Times one QUADPACK call per sample and prints its full status.
! Usage: quad_time CASE SAMPLES
!   case 1: QAGS, f(x) = x**(-1/2) on [0,1], exact 2
!   case 2: QAG key 6, f(x) = 2/(2 + sin(10 pi x)) on [0,1], exact 2/sqrt(3)
! Requested accuracy epsabs = 0, epsrel = 1e-10, limit 100. One line per sample:
!   S62Q case=C result=R abserr=A neval=N ier=I ns=T     (ier /= 0 is printed, exit code stays 0)
module s62_integrands
  implicit none
contains
  double precision function invsqrt(x)
    double precision, intent(in) :: x
    invsqrt = 1.0d0/sqrt(x)
  end function
  double precision function oscill(x)
    double precision, intent(in) :: x
    oscill = 2.0d0/(2.0d0 + sin(10.0d0*acos(-1.0d0)*x))
  end function
end module s62_integrands

program quad_time
  use iso_c_binding, only: c_long_long
  use quadpack_double, only: dqags, dqag
  use s62_integrands, only: invsqrt, oscill
  implicit none
  interface
    function s62_now_ns() bind(c, name='s62_now_ns')
      import :: c_long_long
      integer(c_long_long) :: s62_now_ns
    end function
  end interface
  integer, parameter :: limit = 100, lenw = 4*limit
  integer :: icase, samples, s, neval, ier, last, iwork(limit)
  double precision :: result, abserr, work(lenw)
  integer(c_long_long) :: t0, t1
  character(len=32) :: arg
  call get_command_argument(1, arg); read (arg, *) icase
  call get_command_argument(2, arg); read (arg, *) samples
  do s = 1, samples
    t0 = s62_now_ns()
    if (icase == 1) then
      call dqags(invsqrt, 0.0d0, 1.0d0, 0.0d0, 1.0d-10, result, abserr, neval, ier, limit, lenw, last, iwork, work)
    else
      call dqag(oscill, 0.0d0, 1.0d0, 0.0d0, 1.0d-10, 6, result, abserr, neval, ier, limit, lenw, last, iwork, work)
    end if
    t1 = s62_now_ns()
    write (*, '(a,i0,a,es24.17,a,es24.17,a,i0,a,i0,a,i0)') 'S62Q case=', icase, ' result=', result, &
      ' abserr=', abserr, ' neval=', neval, ' ier=', ier, ' ns=', t1 - t0
  end do
end program
