program normalize
  use iso_fortran_env, only: real64, int64
  implicit none
  integer :: rows, n
  real(real64) :: denominator, initial
  real(real64), allocatable :: particle(:,:)

  read (*,*) rows, n, denominator, initial
  allocate(particle(rows,n))
  particle(4,:) = initial
  particle(4,:) = particle(4,:) * (1.0_real64 / denominator)
  print '(Z16.16)', transfer(particle(4,n), 0_int64)
end program
