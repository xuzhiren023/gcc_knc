subroutine m14_expl(c, ld, rows, cols)
  integer, value :: ld, rows, cols
  real(8), intent(out) :: c(ld, cols)
  integer :: i, j
  do j = 1, cols
    do i = 1, rows
      c(i, j) = dble(j)
    end do
  end do
end subroutine
subroutine m14_assum(c)
  real(8), intent(out) :: c(:, :)
  integer :: i, j
  do j = 1, size(c, 2)
    do i = 1, size(c, 1)
      c(i, j) = dble(j)
    end do
  end do
end subroutine
subroutine m14_arr(c)
  real(8), intent(out) :: c(:, :)
  integer :: j
  do j = 1, size(c, 2)
    c(:, j) = dble(j)
  end do
end subroutine
