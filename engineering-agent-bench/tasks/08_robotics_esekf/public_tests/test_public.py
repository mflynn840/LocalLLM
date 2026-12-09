import math
import unittest
from esekf import boxplus, exp_so3, nis, reset_jacobian
class PublicTests(unittest.TestCase):
 def test_z_rotation(self): self.assertAlmostEqual(exp_so3([0, 0, math.pi / 2])[1][0], 1., places=6)
 def test_retraction(self): self.assertAlmostEqual(boxplus([[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],[0,0,math.pi/2])[1][0],1.,places=6)
 def test_nis(self): self.assertEqual(nis([2.,0.],[[2.,0.],[0.,4.]]),2.)
 def test_reset(self): self.assertAlmostEqual(reset_jacobian([0.,0.,.1])[0][1],-.05)
if __name__ == '__main__': unittest.main()
