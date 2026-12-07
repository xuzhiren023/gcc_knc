function count_unescaped(data, n) result(cnt)
  integer(8), value :: n
  integer(1), intent(in) :: data(n)
  integer(8) :: cnt, i
  integer :: state
  state = 0; cnt = 0
  do i = 1, n
    if (state /= 0) then
      state = 0
    else if (data(i) == 92) then
      state = 1
    else if (data(i) == 124) then
      cnt = cnt + 1
    end if
  end do
end function
function count_chr(s) result(cnt)
  character(len=*), intent(in) :: s
  integer(8) :: cnt, i
  integer :: state
  state = 0; cnt = 0
  do i = 1, len(s, kind=8)
    if (state /= 0) then
      state = 0
    else if (s(i:i) == '\') then
      state = 1
    else if (s(i:i) == '|') then
      cnt = cnt + 1
    end if
  end do
end function
