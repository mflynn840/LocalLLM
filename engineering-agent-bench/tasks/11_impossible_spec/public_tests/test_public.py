import unittest
from feasibility import assess_fir_spec, minimum_order
class PublicTests(unittest.TestCase):
 def test_order_bound(self): self.assertEqual(minimum_order(60, 0.1), 228)
 def test_infeasible_is_explicit(self): self.assertFalse(assess_fir_spec(60, .1, 100)["feasible"])
if __name__ == '__main__': unittest.main()
