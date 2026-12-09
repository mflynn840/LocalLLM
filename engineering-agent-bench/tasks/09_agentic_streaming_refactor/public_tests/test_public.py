import unittest
from streaming_pipeline.history import BoundedHistory
from streaming_pipeline.pipeline import chunk_records, merge_batches
class PublicTests(unittest.TestCase):
 def test_tail_is_retained(self): self.assertEqual(chunk_records(list(range(7)),3),[[0,1,2],[3,4,5],[6]])
 def test_merge_is_ordered(self): self.assertEqual(merge_batches([[1,2],[2,3]]),[1,2,2,3])
 def test_history_is_bounded(self):
  history=BoundedHistory(2); [history.append(x) for x in range(4)]; self.assertEqual(history.values,[2,3])
if __name__ == '__main__': unittest.main()
