"""Adversarial binary64 tree test with an exact rational reference."""

import argparse
from fractions import Fraction
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
DRIVER = r"""
#include <stddef.h>
#include <stdio.h>

#ifdef ORDERED_CONTROL
static double s16_80_pairwise(double *values, size_t count)
{
    double sum = 0;
    for (size_t i = 0; i < count; ++i)
        sum += values[i];
    return sum;
}
#else
#include "reduction.h"
#endif

int main(void)
{
    double values[256];
    size_t count;
    while (scanf("%zu", &count) == 1) {
        if (count > sizeof values / sizeof *values)
            return 2;
        for (size_t i = 0; i < count; ++i)
            if (scanf("%la", &values[i]) != 1)
                return 2;
        printf("%a\n", s16_80_pairwise(values, count));
    }
    return ferror(stdin) != 0;
}
"""


def rounded(exact):
    try:
        return float(exact)
    except OverflowError:
        return -math.inf if exact < 0 else math.inf


def reference_add(left, right):
    if math.isfinite(left) and math.isfinite(right):
        return rounded(Fraction(left) + Fraction(right))
    if math.isnan(left) or math.isnan(right) or left == -right:
        return math.nan
    return left if math.isinf(left) else right


def reference_tree(values):
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    # The rightmost unpaired node passes through without a rounding step.
    split = 1 << ((len(values) - 1).bit_length() - 1)
    return reference_add(reference_tree(values[:split]), reference_tree(values[split:]))


class AdversarialTree(unittest.TestCase):
    compiler = os.environ.get('CC', 'gcc')
    ordered_control = False

    def test_against_exact_reference(self):
        tiny = math.ulp(0.0)
        largest = float.fromhex('0x1.fffffffffffffp+1023')
        cases = {
            'cancellation': [1.0, 2.0, 2.0**60, -(2.0**60), 4.0],
            'mixed magnitudes': [2.0**53, 1.0, 1.0, 1.0, 0.125],
            'positive infinity': [1.0, math.inf, -9.0],
            'opposite infinities': [1.0, math.inf, -math.inf, 4.0],
            'NaN': [math.inf, math.nan, 1.0],
            'subnormals': [tiny, tiny, -tiny, 2 * tiny, -tiny],
            'overflow with finite exact sum': [largest, largest, -largest, -largest],
        }
        scratch = ROOT / '.scratch'
        scratch.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temporary.cleanup)
        source = Path(temporary.name) / 'driver.c'
        executable = source.with_suffix('.exe')
        source.write_text(DRIVER, encoding='ascii')
        control = ['-DORDERED_CONTROL'] if self.ordered_control else []
        subprocess.run([self.compiler, '-std=c99', '-O2', '-fno-fast-math',
                        '-ffp-contract=off', *control, '-I', 'tools/s16_80',
                        source.relative_to(ROOT).as_posix(), '-o', executable.relative_to(ROOT).as_posix()],
                       cwd=ROOT, check=True)
        inputs = ''.join(f'{len(values)} {" ".join(v.hex() for v in values)}\n'
                         for values in cases.values())
        result = subprocess.run([str(executable)], input=inputs, text=True,
                                capture_output=True, check=True)
        outputs = result.stdout.splitlines()
        self.assertEqual(len(outputs), len(cases))
        for (name, values), output in zip(cases.items(), outputs):
            with self.subTest(name=name):
                actual = float.fromhex(output)
                expected = reference_tree(values)
                if math.isnan(expected):
                    self.assertTrue(math.isnan(actual), output)
                else:
                    self.assertEqual(actual.hex(), expected.hex())

                if all(map(math.isfinite, values)):
                    leaves = list(map(Fraction, values))
                    exact = sum(leaves)
                    if name in ('cancellation', 'subnormals'):
                        self.assertEqual(Fraction(actual), exact)
                    if name in ('cancellation', 'mixed magnitudes'):
                        depth = (len(values) - 1).bit_length()
                        ku = Fraction(depth, 2**53)
                        self.assertLessEqual(abs(Fraction(actual) - exact),
                                             ku / (1 - ku) * sum(map(abs, leaves)))
                    if name == 'overflow with finite exact sum':
                        self.assertEqual(exact, 0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', default=AdversarialTree.compiler)
    parser.add_argument('--ordered-control', action='store_true')
    options = parser.parse_args()
    AdversarialTree.compiler = options.cc
    AdversarialTree.ordered_control = options.ordered_control
    unittest.main(argv=[__file__])
