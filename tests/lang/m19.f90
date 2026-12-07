subroutine m19_expl(a, b, c)
  real, intent(in) :: a(4, 4), b(4, 4)
  real, intent(out) :: c(4, 4)
  integer :: i, j, k
  real :: s
  do j = 1, 4
    do i = 1, 4
      s = 0
      do k = 1, 4
        s = s + a(i, k) * b(k, j)
      end do
      c(i, j) = s
    end do
  end do
end subroutine
subroutine m19_matmul(a, b, c)
  real, intent(in) :: a(4, 4), b(4, 4)
  real, intent(out) :: c(4, 4)
  c = matmul(a, b)
end subroutine
