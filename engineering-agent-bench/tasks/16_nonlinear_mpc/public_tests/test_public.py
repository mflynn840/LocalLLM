import unittest
from mpc import project_controls, step
class PublicTests(unittest.TestCase):
 def test_slew_starts_at_previous_control(self): self.assertEqual(project_controls([(2.,-2.)],(0.,0.),3.,.5),[(.5,-.5)])
 def test_discrete_heading_uses_dt(self): self.assertEqual(step((0.,0.,0.),(1.,2.),.1)[2],.2)
if __name__ == '__main__': unittest.main()
