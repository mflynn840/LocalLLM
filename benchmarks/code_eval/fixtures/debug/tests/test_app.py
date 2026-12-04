import tempfile
import threading
import unittest
from pathlib import Path
from app import Counter, add_tag, column_means, last_window, read_number

class ExistingTests(unittest.TestCase):
    def test_window(self):
        self.assertEqual(last_window([1, 2, 3], 2), [2, 3])
    def test_tags(self):
        self.assertEqual(add_tag('a'), ['a'])
        self.assertEqual(add_tag('b'), ['b'])
    def test_columns(self):
        self.assertEqual(column_means([[1, 2, 3], [3, 4, 5]]), [2, 3, 4])
    def test_concurrency(self):
        c = Counter()
        threads = [threading.Thread(target=lambda: [c.increment() for _ in range(50)]) for _ in range(8)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(c.value, 400)
    def test_invalid_number(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'n'; p.write_text('bad')
            with self.assertRaises(ValueError): read_number(p)
