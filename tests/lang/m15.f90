module m15mod
  integer(1) :: s8(1024)
  integer :: i32(1024)
  real :: f(1024)
end module
subroutine m15_expl()
  use m15mod
  integer :: i
  do i = 1, 1024
    f(i) = real(s8(i))
  end do
end subroutine
subroutine m15_int()
  use m15mod
  integer :: i
  do i = 1, 1024
    i32(i) = s8(i)
  end do
end subroutine
subroutine m15_arr()
  use m15mod
  f = real(s8)
end subroutine
