import math
import unittest

import numpy as np

import evaluation


class RankingMetricTests(unittest.TestCase):
    def test_metrics_match_hand_computed_example(self):
        relevant = np.zeros(6, dtype=bool)
        relevant[[1, 3, 5]] = True
        metrics = evaluation.ranking_metrics(relevant, np.array([0, 1, 4, 3]), k=4)
        ideal = 1 + 1 / math.log2(3) + 1 / math.log2(4)
        self.assertAlmostEqual(metrics['precision'], 0.5)
        self.assertAlmostEqual(metrics['recall'], 2 / 3)
        self.assertAlmostEqual(metrics['ndcg'], (1 / math.log2(3) + 1 / math.log2(5)) / ideal)
        self.assertEqual(metrics['hit'], 1.0)

    def test_no_relevant_film_in_top_k_scores_zero(self):
        relevant = np.zeros(6, dtype=bool)
        relevant[5] = True
        metrics = evaluation.ranking_metrics(relevant, np.array([0, 1, 2]), k=3)
        self.assertEqual(metrics, {'precision': 0.0, 'recall': 0.0, 'ndcg': 0.0, 'hit': 0.0})

    def test_fewer_candidates_than_k_still_scores(self):
        metrics = evaluation.ranking_metrics(np.array([True]), np.array([0]), k=10)
        self.assertTrue(all(math.isfinite(value) for value in metrics.values()))
        self.assertEqual(metrics['hit'], 1.0)
        self.assertEqual(metrics['ndcg'], 1.0)


if __name__ == '__main__':
    unittest.main()
