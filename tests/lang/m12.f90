subroutine m12_expl(h, d, n)
  integer(8), value :: n
  integer, intent(inout) :: h(256)
  integer(1), intent(in) :: d(n)
  integer(8) :: i
  do i = 1, n
    h(iand(int(d(i)), 255) + 1) = h(iand(int(d(i)), 255) + 1) + 1
  end do
end subroutine
subroutine m12_assum(h, d)
  integer, intent(inout) :: h(:)
  integer(1), intent(in) :: d(:)
  integer(8) :: i
  do i = 1, size(d, kind=8)
    h(iand(int(d(i)), 255) + 1) = h(iand(int(d(i)), 255) + 1) + 1
  end do
end subroutine
