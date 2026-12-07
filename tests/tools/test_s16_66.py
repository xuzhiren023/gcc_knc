"""LUD reports its kernel time without comparing timing or verify text."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import s15_90 as panel  # noqa: E402


class LudOracle(unittest.TestCase):
    def test_records_per_arm_kernel_time_and_still_checks_verification(self):
        stream, mode, pattern, check, files = panel.oracle('rodinia.lud', {'outputs': ['stdout']})
        outputs = ' '.join(files)
        scratch = panel.W.ROOT / '.scratch'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            job = Path(folder)
            (job / 'claude-program').write_bytes((panel.HERE / 'driver.sh').read_bytes())
            panel.W.write_lf(job / 'plan', f"""source={stream}
mode={mode}
pattern='{pattern}'
check='{check}'
outputs='{outputs}'
lud_timer=1
run one 1 30 one 1.250000 verify
run phinix_par60 60 30 one 0.500000 verify
run missing_verify 60 30 one 0.750000 skip
""")
            panel.W.write_lf(job / 'launch', """#!/bin/sh
if [ "$1" = filter ]; then
  if [ "$2" = drop ]; then exec grep -Ev -- "$3" "$4"; fi
  exec grep -E -- "$3" "$4"
fi
{
  printf 'After LUD\nTime consumed(ms): %s\n' "$8"
  if [ "$9" = verify ]; then printf '>>>Verify<<<<\n'; fi
} > "$5"
: > "$6"
echo 'wall_seconds=1 cpu_seconds=1 peak_memory_kib=1024 workers=1 exit=0 timeout=0'
""")
            (job / 'launch').chmod(0o700)
            output = subprocess.check_output(
                [str(panel.W.CYGWIN_BIN / 'sh.exe'), './claude-program', 'plan'],
                cwd=job, env=panel.T.F.env(), text=True,
            )
            rows = [dict(field.split('=', 1) for field in line.split()[1:])
                    for line in output.splitlines() if line.startswith('S90 arm=')]
            self.assertEqual(
                [(row['arm'], row.get('kernel_ms'), row['output_status']) for row in rows],
                [('one', '1.250000', 'exact'), ('phinix_par60', '0.500000', 'exact'),
                 ('missing_verify', '0.750000', 'unverified')],
            )
            self.assertEqual((job / 'ref.result').read_bytes(), b'After LUD\n')
