import math
import unittest

import numpy as np
import pandas as pd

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


def frame(rows):
    return pd.DataFrame(rows, columns=['userId', 'movieId', 'rating', 'timestamp'])


def user(uid, movies, ratings, timestamps=None):
    timestamps = timestamps or list(range(1, len(movies) + 1))
    return [(uid, m, r, t) for m, r, t in zip(movies, ratings, timestamps)]


CATALOG = set(range(1, 19))     # films 19 and 20 have no catalogue row
CANDIDATES = set(range(1, 16))  # films 16-18 have too few votes to be recommended


def sample_ratings():
    return frame(
        user(1, range(1, 11), [4.5] * 10)                                 # accepted: seed 8, relevant {9, 10}
        + user(2, range(11, 21), [4.0] * 10)                              # held-out likes are not candidates
        + user(3, range(1, 6), [5.0] * 5)                                 # too few ratings to sample
        + user(4, range(1, 11), [2.0] * 8 + [5.0, 5.0])                   # no liked film before the split
        + user(5, [1, 2, 3, 4, 12, 19, 5, 6, 7, 8],
               [3.0, 3.0, 3.0, 3.0, 4.0, 5.0, 2.0, 3.0, 4.5, 4.0])         # seed 12: film 19 is not in the catalogue
    )


def build(ratings, n_users=10, seed=42):
    return evaluation.build_cases(ratings, CATALOG, CANDIDATES, n_users=n_users, seed=seed)


class SplitTests(unittest.TestCase):
    def test_split_is_temporal_with_movie_tiebreak(self):
        timestamps = [5, 1, 8, 3, 2, 6, 8, 4, 9, 7]
        rows = frame(user(1, range(1, 11), [4.0] * 10, timestamps)).sample(frac=1, random_state=3)
        train, test = evaluation.split_user(rows)
        # (8, film 3) precedes (8, film 7), so film 3 stays in training.
        self.assertEqual(test['movieId'].tolist(), [7, 9])
        self.assertEqual(sorted(train['movieId']), [1, 2, 3, 4, 5, 6, 8, 10])

    def test_split_rounds_the_test_share_up(self):
        for n, expected in ((10, 2), (11, 3), (15, 3)):
            with self.subTest(n=n):
                _, test = evaluation.split_user(frame(user(1, range(1, n + 1), [4.0] * n)))
                self.assertEqual(len(test), expected)


class CaseTests(unittest.TestCase):
    def test_only_users_with_a_seed_and_a_relevant_film_are_sampled(self):
        cases, _ = build(sample_ratings())
        self.assertEqual(sorted(case.user_id for case in cases), [1, 5])
        first = next(case for case in cases if case.user_id == 1)
        self.assertEqual(first.seed_movie, 8)
        self.assertEqual(first.seen, frozenset(range(1, 9)))
        self.assertEqual(first.relevant, frozenset({9, 10}))

    def test_seed_is_latest_liked_catalogue_film(self):
        cases, _ = build(sample_ratings())
        fifth = next(case for case in cases if case.user_id == 5)
        self.assertEqual(fifth.seed_movie, 12)
        self.assertEqual(fifth.relevant, frozenset({7, 8}))

    def test_training_frame_has_no_held_out_pairs(self):
        ratings = sample_ratings()
        cases, train = build(ratings)
        pairs = set(zip(train['userId'], train['movieId']))
        for case in cases:
            for movie in case.relevant:
                self.assertNotIn((case.user_id, movie), pairs)
        for uid in (2, 3, 4):
            self.assertEqual((train['userId'] == uid).sum(), (ratings['userId'] == uid).sum())
        self.assertEqual(len(train), len(ratings) - 2 * len(cases))
        self.assertEqual(list(train.columns), list(ratings.columns))

    def test_case_sampling_is_reproducible(self):
        ratings = frame([row for uid in range(1, 41) for row in user(uid, range(1, 11), [4.5] * 10)])
        first, _ = build(ratings, n_users=5, seed=42)
        again, _ = build(ratings, n_users=5, seed=42)
        other, _ = build(ratings, n_users=5, seed=7)
        self.assertEqual(len(first), 5)
        self.assertEqual(first, again)
        self.assertNotEqual([c.user_id for c in first], [c.user_id for c in other])


if __name__ == '__main__':
    unittest.main()
