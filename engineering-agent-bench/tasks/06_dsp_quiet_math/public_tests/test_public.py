import math
import unittest
from receiver import cola_normalization, correct_phase, evm_rms

class PublicTests(unittest.TestCase):
    def test_squared_overlap_gain(self): self.assertEqual(cola_normalization([1., 2., 1., 2.], 2), [2., 8.])
    def test_phase_is_removed(self): self.assertAlmostEqual(correct_phase([1j], math.pi / 2)[0].real, 1., places=7)
    def test_zero_error(self): self.assertEqual(evm_rms([1 + 1j], [1 + 1j]), 0.)

if __name__ == "__main__": unittest.main()
