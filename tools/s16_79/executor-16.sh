#!/bin/sh
set -eu
cd "$(dirname "$0")"

# s1 prepares the same core places as the 104-cubed run. Set the smaller
# team size in the child, after s15_launch has configured its environment.
env_program=$(command -v env)
./s15_launch 1 150 s1 "$env_program" OMP_NUM_THREADS=15 ./symgs-executor |
  awk '{
    print
    if (/ PAIR side=16 mode=scheduled / && / workers=15 /) team = 1
    if (/^S15RUN / && / status=0$/) child_ok = 1
  }
  END { exit !(team && child_ok) }'
