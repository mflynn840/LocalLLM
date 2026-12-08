import unittest
import torch
from biquad import iir_filter
class PublicTests(unittest.TestCase):
 def test_gradcheck(self):
  signal=torch.tensor([.2,-.1,.3],dtype=torch.float64,requires_grad=True); coefficient=torch.tensor(.25,dtype=torch.float64,requires_grad=True)
  self.assertTrue(torch.autograd.gradcheck(iir_filter,(signal,coefficient)))
if __name__ == '__main__': unittest.main()
