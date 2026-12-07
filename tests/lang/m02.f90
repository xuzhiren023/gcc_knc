subroutine m02_expl(out, n, seed)
  integer, value :: n, seed
  integer, intent(out) :: out(n)
  integer :: i
  do i = 1, n
    out(i) = ieor(seed, 3 * (i - 1))
  end do
end subroutine
subroutine m02_assum(out, seed)
  integer, value :: seed
  integer, intent(out) :: out(:)
  integer :: i
  do i = 1, size(out)
    out(i) = ieor(seed, 3 * (i - 1))
  end do
end subroutine
subroutine m02_dc(out, n, seed)
  integer, value :: n, seed
  integer, intent(out) :: out(n)
  integer :: i
  do concurrent (i = 1:n)
    out(i) = ieor(seed, 3 * (i - 1))
  end do
end subroutine
subroutine m02_ptr(out, seed)
  integer, value :: seed
  integer, pointer, contiguous :: out(:)
  integer :: i
  do i = 1, size(out)
    out(i) = ieor(seed, 3 * (i - 1))
  end do
end subroutine
