function m01_expl(data, n) result(cnt)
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
function m01_assum(data) result(cnt)
  integer(1), intent(in) :: data(:)
  integer(8) :: cnt, i
  integer :: state
  state = 0; cnt = 0
  do i = 1, size(data, kind=8)
    if (state /= 0) then
      state = 0
    else if (data(i) == 92) then
      state = 1
    else if (data(i) == 124) then
      cnt = cnt + 1
    end if
  end do
end function
function m01_chr(s) result(cnt)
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
function m01_int4(data, n) result(cnt)
  integer, value :: n
  integer(1), intent(in) :: data(n)
  integer(8) :: cnt
  integer :: state, i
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
function m01_ptr(data) result(cnt)
  integer(1), pointer, contiguous, intent(in) :: data(:)
  integer(8) :: cnt, i
  integer :: state
  state = 0; cnt = 0
  do i = 1, size(data, kind=8)
    if (state /= 0) then
      state = 0
    else if (data(i) == 92) then
      state = 1
    else if (data(i) == 124) then
      cnt = cnt + 1
    end if
  end do
end function
function m01_zero(data, n) result(cnt)
  integer(8), value :: n
  integer(1), intent(in) :: data(0:n-1)
  integer(8) :: cnt, i
  integer :: state
  state = 0; cnt = 0
  do i = 0, n - 1
    if (state /= 0) then
      state = 0
    else if (data(i) == 92) then
      state = 1
    else if (data(i) == 124) then
      cnt = cnt + 1
    end if
  end do
end function
