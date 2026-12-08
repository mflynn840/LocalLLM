import unittest
import torch
from training import normalize, per_example_loss
class PublicTests(unittest.TestCase):
 def test_loss_is_one_value_per_example(self): self.assertEqual(per_example_loss(torch.ones(3,1), torch.zeros(3,1)).shape, (3,))
 def test_validation_does_not_shift_training_normalization(self):
  train, valid = normalize(torch.tensor([0.,2.]), torch.tensor([100.])); self.assertAlmostEqual(train.mean().item(), 0.)
if __name__ == '__main__': unittest.main()
