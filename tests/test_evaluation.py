import contextlib
import importlib
import io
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
        + user(2, range(9, 19), [4.0] * 10)                               # held-out likes 17, 18 have too few votes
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
        rows = frame(user(1, range(1, 11), [4.0] * 10, timestamps))
        for order in (rows, rows.iloc[::-1]):  # film 7 before film 3, then after it
            train, test = evaluation.split_user(order)
            # (8, film 3) precedes (8, film 7), so film 3 stays in training whatever the input order.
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


def unit_rows(rows):
    rows = np.asarray(rows, dtype=np.float32)
    return rows / np.linalg.norm(rows, axis=1, keepdims=True)


def small_context():
    # Film 101 is the plot neighbour of film 100; film 102 has no SVD factors.
    genres = np.array([[1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1]], dtype=np.float32)
    return evaluation.EvalContext(
        sbert_embeddings=unit_rows([[1, 0], [.9, .436], [0, 1], [-1, 0], [.6, .8], [.8, .6]]),
        svd_features=unit_rows([[1, 0], [0, 1], [.5, .5], [-1, .2]]),
        svd_rows=np.array([0, 1, -1, 2, 3, -1]),
        genre_matrix=genres,
        genre_counts=genres.sum(axis=1),
        quality=np.array([.1, .2, .3, .4, .5, .6]),
        row_movie_ids=np.array([100, 101, 102, 103, 104, 105]),
        candidate_mask=np.ones(6, dtype=bool),
        popularity=np.array([50, 10, 40, 30, 20, 60]),
    )


WARM = evaluation.EvalCase(1, 100, frozenset({100}), frozenset({101}))
COLD = evaluation.EvalCase(2, 102, frozenset({102, 104}), frozenset({101}))


class EvaluateTests(unittest.TestCase):
    def test_sbert_only_finds_the_plot_neighbour(self):
        results = evaluation.evaluate([WARM], small_context(), k=2)
        self.assertAlmostEqual(results['sbert_only']['precision'], .5)
        self.assertEqual(results['sbert_only']['hit_rate'], 1.0)
        self.assertEqual(results['sbert_only']['users'], 1)
        # Popularity recommends films 105 and 102 (60 and 40 ratings; 100 is the seed).
        self.assertEqual(results['popularity']['hit_rate'], 0.0)
        self.assertAlmostEqual(results['popularity']['coverage'], 2 / 6)

    def test_every_method_is_scored_for_a_cold_start_seed(self):
        results = evaluation.evaluate([WARM, COLD], small_context(), k=2)
        self.assertEqual(tuple(results), evaluation.METHODS)
        for method, metrics in results.items():
            with self.subTest(method=method):
                self.assertEqual(set(metrics), {'precision', 'recall', 'ndcg', 'hit_rate', 'coverage', 'users'})
                self.assertTrue(all(np.isfinite(value) for value in metrics.values()))

    def test_seen_films_and_the_seed_are_never_recommended(self):
        context = small_context()
        context.popularity[:] = [50, 10, 40, 30, 90, 60]  # film 104 is the most popular but already seen
        results = evaluation.evaluate([COLD], context, k=1)
        self.assertEqual(results['popularity']['hit_rate'], 0.0)
        self.assertAlmostEqual(results['popularity']['coverage'], 1 / 6)

    def test_random_baseline_is_reproducible(self):
        first = evaluation.evaluate([WARM, COLD], small_context(), k=2, seed=5)['random']
        again = evaluation.evaluate([WARM, COLD], small_context(), k=2, seed=5)['random']
        self.assertEqual(first, again)

    def test_table_lists_methods_in_order(self):
        results = evaluation.evaluate([WARM], small_context(), k=2)
        lines = evaluation.format_table(results, k=2).splitlines()
        self.assertIn('Precision@2', lines[0])
        self.assertIn('NDCG@2', lines[0])
        self.assertEqual(len(lines), 2 + len(evaluation.METHODS))
        labels = [line.split('|')[1].strip() for line in lines[2:]]
        self.assertEqual(labels, [evaluation.METHOD_LABELS[m] for m in evaluation.METHODS])
        self.assertIn('33.3%', lines[2 + evaluation.METHODS.index('popularity')])


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.cli = importlib.import_module('scripts.evaluate')

    def test_cli_defaults_match_protocol(self):
        args = self.cli.parse_args([])
        self.assertEqual((args.users, args.seed, args.k, args.test_fraction, args.output), (5000, 42, 10, 0.2, None))

    def test_cli_rejects_values_outside_the_protocol(self):
        for argv in (['--users', '0'], ['--k', '-1'], ['--test-fraction', '1'], ['--test-fraction', '0']):
            with self.subTest(argv=argv), self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.cli.parse_args(argv)


if __name__ == '__main__':
    unittest.main()
