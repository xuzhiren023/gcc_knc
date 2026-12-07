"""S15-120: the vector-math census parser classifies sample -fopt-info-vec-missed lines and objdump call lines."""
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / 'tools')]
import s15_120 as T  # noqa: E402

# Lines as gcc-knc-16.2.0 -O2 -march=knc -fopt-info-vec-missed prints them (errno build: expf is in the set).
ERRNO = '''t.c:4:46: missed: couldn't vectorize loop
t.c:4:58: missed: statement clobbers memory: _6 = expf (_4);
t.c:5:46: missed: couldn't vectorize loop
t.c:5:58: missed: statement clobbers memory: _6 = tgamma (_4);
t.c:5:58: missed: statement clobbers memory: _6 = tgamma (_4);
t.c:7:46: missed: couldn't vectorize loop
t.c:7:46: missed: not vectorized: unsupported control flow in loop.
t.c:7:59: missed: statement clobbers memory: _22 = sin (_4);
t.c:9:56: missed: couldn't vectorize loop
t.c:9:68: missed: statement clobbers memory: _6 = expl (_4);
t.c:11:56: missed: couldn't vectorize loop
t.c:11:70: missed: statement clobbers memory: _6 = foo (_4);
'''

OBJDUMP = '''
0000000000400540 <kernel>:
  400540:	push   %rbp
  400561:	callq  400520 <sinf@plt>
  400570:	callq  401800 <__knc_vmath_sinf_16>
  400580:	jne    400561 <kernel+0x21>
  400590:	callq  400500 <tgamma@plt>
  4005a0:	callq  400510 <cexp@plt>
  4005a8:	callq  400511 <expl@plt>
  4005b0:	callq  400512 <fmod@plt>
  4005b8:	callq  400513 <puts@plt>
  4005c0:	retq
'''


class OptInfo(unittest.TestCase):
    def test_reasons(self):
        rows = {(r['line'], r['func']): r for r in T.classify_optinfo(ERRNO, errno=True)}
        self.assertEqual(rows[(4, 'expf')]['reason'], 'errno')
        self.assertEqual(rows[(5, 'tgamma')]['reason'], 'not in set')
        self.assertEqual(rows[(7, "sin")]['reason'], 'other refusal in loop')
        self.assertEqual(rows[(9, 'expl')]['reason'], 'not in set')
        self.assertNotIn((11, 'foo'), rows)  # not a math function
        self.assertEqual(len([r for r in T.classify_optinfo(ERRNO, errno=True) if r['func'] == 'tgamma']), 1)

    def test_without_errno_a_set_function_is_not_errno(self):
        rows = T.classify_optinfo(ERRNO.replace('4:58', '4:58'), errno=False)
        self.assertEqual([r['reason'] for r in rows if r['func'] == 'expf'], ['other'])


class Objdump(unittest.TestCase):
    def test_calls(self):
        rows = {r['callee']: r for r in T.classify_objdump(OBJDUMP)}
        self.assertEqual(rows['sinf'], dict(rows['sinf'], kind='libm-set', in_loop=True, caller='kernel'))
        self.assertEqual(rows['__knc_vmath_sinf_16']['kind'], 'vmath')
        self.assertEqual(rows['tgamma']['kind'], 'libm-other')
        self.assertFalse(rows['tgamma']['in_loop'])
        self.assertEqual(rows['cexp']['kind'], 'complex')
        self.assertEqual(rows['expl']['kind'], 'long-double')
        self.assertEqual(rows['fmod']['kind'], 'libm-other')
        self.assertNotIn('puts', rows)


class Names(unittest.TestCase):
    def test_kinds(self):
        for name, kind in [('exp', 'libm-set'), ('erff', 'libm-set'), ('exp10f', 'libm-set'), ('sincos', 'libm-set'),
                           ('acosh', 'libm-set'), ('lgamma', 'libm-other'), ('j0', 'libm-other'), ('powl', 'long-double'),
                           ('csin', 'complex'), ('printf', None), ('erfl', 'long-double')]:
            self.assertEqual(T.kind_of(name), kind, name)

    def test_entry_points(self):
        # libknc_vmath (S10-02/03, S10-07, S10-08) has no double atan, no acosh/asinh/atanh and no sincos entry point
        for name, bound in [('atanf', True), ('atan', False), ('atan2', True), ('acosh', False), ('asinhf', False),
                            ('sincosf', False), ('erfc', True), ('exp10f', True)]:
            self.assertEqual(T.bound(name), bound, name)


if __name__ == '__main__':
    unittest.main()
