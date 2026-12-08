import unittest

import torch

from craig import assignment_weights, greedy_facility_location, last_layer_gradient_embeddings, pairwise_squared_distances


class PublicTests(unittest.TestCase):
    def test_cross_entropy_logit_gradient(self):
        logits = torch.tensor([[0.0, 0.0], [0.0, 1.0986123]])
        targets = torch.tensor([0, 1])
        expected = torch.tensor([[-0.5, 0.5], [0.25, -0.25]])
        torch.testing.assert_close(last_layer_gradient_embeddings(logits, targets), expected)

    def test_greedy_coverage_and_assignment_counts(self):
        embeddings = torch.tensor([[0.0, 0.0], [0.0, 1.0], [10.0, 10.0]])
        distances = pairwise_squared_distances(embeddings)
        selected = greedy_facility_location(distances, 2)
        self.assertEqual(selected.tolist(), [1, 2])
        self.assertEqual(assignment_weights(distances, selected).tolist(), [2, 1])


if __name__ == "__main__":
    unittest.main()
