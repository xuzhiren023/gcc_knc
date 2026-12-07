subroutine m18_expl(b, a)
  integer, parameter :: n = 512
  real(8), intent(inout) :: b(n, n)
  real(8), intent(in) :: a(n, n)
  integer :: t, r, s
  do t = 1, n
    do r = 1, n
      do s = 1, n
        b(s, r) = b(s, r) + a(t, r) * a(t, s)
      end do
    end do
  end do
end subroutine
subroutine m18_assum(b, a)
  real(8), intent(inout) :: b(:, :)
  real(8), intent(in) :: a(:, :)
  integer :: t, r, s
  do t = 1, 512
    do r = 1, 512
      do s = 1, 512
        b(s, r) = b(s, r) + a(t, r) * a(t, s)
      end do
    end do
  end do
end subroutine
