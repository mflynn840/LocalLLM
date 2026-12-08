import unittest
from int8_kernel import conv2d_nchw, requantize

class PublicTests(unittest.TestCase):
    def test_signed_requantization(self): self.assertEqual(requantize(-9, 1073741824, 0, -3), -8)
    def test_single_kernel(self): self.assertEqual(conv2d_nchw([[[[3, 5], [7, 11]]]], [[[[2, -1], [0, 3]]]], [1], 0, 0), [[[[35]]]])

if __name__ == "__main__": unittest.main()
