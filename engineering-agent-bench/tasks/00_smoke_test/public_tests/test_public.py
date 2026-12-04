import unittest
from report import calculate

class PublicTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(calculate([10, 20], 0.1), 27)
