! S15-62 DLSODA latency driver (project code). Times one complete DLSODA integration per sample: the same
! problem, jt, tolerances and output times as the ODEPACK DLSODA demonstration run, so the counts must equal
! the demo's for that jt. Usage: dlsoda_time PROBLEM JT SAMPLES. One line per sample:
!   S62D prob=P jt=J istate=I nst=N nfe=N nje=N err=E ns=T
! err is the largest |x| at the known roots (problem 1) or the largest analytic error divided by atol (problem 2).
program dlsoda_time
  use iso_c_binding, only: c_long_long
  implicit none
  interface
    function s62_now_ns() bind(c, name='s62_now_ns')
      import :: c_long_long
      integer(c_long_long) :: s62_now_ns
    end function
  end interface
  external fvdp, jvdp, fadv, jadv
  integer :: problem, jt, samples, s, istate, iwork(45), iout
  double precision :: y(25), rwork(522), t, tout, err, atol
  integer(c_long_long) :: t0, t1
  character(len=32) :: arg
  call get_command_argument(1, arg); read (arg, *) problem
  call get_command_argument(2, arg); read (arg, *) jt
  call get_command_argument(3, arg); read (arg, *) samples
  do s = 1, samples
    iwork = 0
    rwork = 0.0d0
    y = 0.0d0
    err = 0.0d0
    istate = 1
    t = 0.0d0
    t0 = s62_now_ns()
    if (problem == 1) then
      atol = 1.0d-8
      y(1) = 2.0d0
      tout = 0.5d0*16.921743d0
      do iout = 1, 4
        call dlsoda(fvdp, 2, y, t, tout, 1, 0.0d0, atol, 1, istate, 0, rwork, 522, iwork, 45, jvdp, jt)
        if (istate < 0) exit
        if (mod(iout, 2) == 0) err = max(err, abs(y(1)))
        if (iout == 1) then
          tout = tout + 0.5d0*16.921743d0
        else
          tout = tout + 0.5d0*17.341162d0
        end if
      end do
    else
      atol = 1.0d-6
      y(1) = 1.0d0
      iwork(1) = 5
      iwork(2) = 0
      tout = 0.01d0
      do iout = 1, 5
        call dlsoda(fadv, 25, y, t, tout, 1, 0.0d0, atol, 1, istate, 0, rwork, 522, iwork, 45, jadv, jt)
        if (istate < 0) exit
        err = max(err, adv_error(y, t)/atol)
        tout = tout*10.0d0
      end do
    end if
    t1 = s62_now_ns()
    write (*, '(a,i0,a,i0,a,i0,a,i0,a,i0,a,i0,a,es24.17,a,i0)') 'S62D prob=', problem, ' jt=', jt, &
      ' istate=', istate, ' nst=', iwork(11), ' nfe=', iwork(12), ' nje=', iwork(13), ' err=', err, ' ns=', t1 - t0
  end do
contains
  ! largest |y - exact| for the 5x5 advection system; exact y_ij = t**(i+j-2) exp(-2t) / ((i-1)! (j-1)!)
  double precision function adv_error(y, t)
    double precision, intent(in) :: y(25), t
    integer :: i, j
    double precision :: fi, fj, ex
    ex = 0.0d0
    if (t <= 30.0d0) ex = exp(-2.0d0*t)
    adv_error = 0.0d0
    fj = 1.0d0
    do j = 1, 5
      fi = 1.0d0
      do i = 1, 5
        adv_error = max(adv_error, abs(y(i + 5*(j - 1)) - t**(i + j - 2)*ex*fi*fj))
        fi = fi/i
      end do
      fj = fj/j
    end do
  end function
end program

subroutine fvdp(neq, t, y, ydot)
  integer neq
  double precision t, y(neq), ydot(neq)
  ydot(1) = y(2)
  ydot(2) = 20.0d0*(1.0d0 - y(1)*y(1))*y(2) - y(1)
end subroutine

subroutine jvdp(neq, t, y, ml, mu, pd, nrowpd)
  integer neq, ml, mu, nrowpd
  double precision t, y(neq), pd(nrowpd, neq)
  pd(1, 1) = 0.0d0
  pd(1, 2) = 1.0d0
  pd(2, 1) = -40.0d0*y(1)*y(2) - 1.0d0
  pd(2, 2) = 20.0d0*(1.0d0 - y(1)*y(1))
end subroutine

subroutine fadv(neq, t, y, ydot)
  integer neq, i, j, k
  double precision t, y(neq), ydot(neq), d
  do j = 1, 5
    do i = 1, 5
      k = i + 5*(j - 1)
      d = -2.0d0*y(k)
      if (i /= 1) d = d + y(k - 1)
      if (j /= 1) d = d + y(k - 5)
      ydot(k) = d
    end do
  end do
end subroutine

subroutine jadv(neq, t, y, ml, mu, pd, nrowpd)
  integer neq, ml, mu, nrowpd, j
  double precision t, y(neq), pd(nrowpd, neq)
  do j = 1, neq
    pd(mu + 1, j) = -2.0d0
    pd(mu + 2, j) = 1.0d0
    pd(ml + mu + 1, j) = 1.0d0
  end do
  do j = 5, neq, 5
    pd(mu + 2, j) = 0.0d0
  end do
end subroutine
