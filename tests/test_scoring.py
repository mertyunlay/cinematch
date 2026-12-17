import unittest

import numpy as np
import pandas as pd

import scoring


class WeightTests(unittest.TestCase):
    def test_weights_match_app_presets(self):
        weights = scoring.compute_weights('imdb_odakli', 0.60)
        expected = {'sbert': .85 * .35, 'svd': .85 * .25, 'imdb': .85 * .40, 'genre': .15}
        self.assertEqual(set(weights), set(expected))
        for key, value in expected.items():
            self.assertAlmostEqual(weights[key], value)
        for bad in ({'mode': 'unknown'}, {'alpha': 1.5}, {'alpha': True}, {'alpha': float('nan')}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                scoring.compute_weights(**{'mode': 'dengeli', 'alpha': .85, **bad})

    def test_cold_start_moves_svd_weight_to_sbert(self):
        warm = scoring.compute_weights('dengeli', .85, has_svd=True)
        cold = scoring.compute_weights('dengeli', .85, has_svd=False)
        self.assertEqual(cold['svd'], 0.0)
        self.assertAlmostEqual(cold['sbert'], warm['sbert'] + warm['svd'])
        self.assertAlmostEqual(cold['imdb'], warm['imdb'])


class ComponentTests(unittest.TestCase):
    def setUp(self):
        self.sbert = np.array([[1, 0], [0, 1], [.6, .8]], dtype=np.float32)
        self.svd = np.array([[1, 0], [0, 1]], dtype=np.float32)
        self.svd_rows = np.array([0, -1, 1])

    def test_components_skip_rows_without_factors(self):
        parts = scoring.similarity_components(self.sbert, 0, self.svd, self.svd_rows)
        np.testing.assert_allclose(parts['sbert'], [1.0, .5, .8], rtol=1e-6)
        np.testing.assert_allclose(parts['svd'], [1.0, 0.0, .5], rtol=1e-6)
        self.assertTrue(parts['has_svd'])

    def test_components_without_target_svd_are_zero(self):
        parts = scoring.similarity_components(self.sbert, 1, self.svd, self.svd_rows)
        self.assertFalse(parts['has_svd'])
        np.testing.assert_array_equal(parts['svd'], np.zeros(3, dtype=np.float32))
        self.assertTrue(np.isfinite(parts['sbert']).all())

    def test_jaccard_handles_empty_genres(self):
        genres = np.array([[1, 1, 0], [1, 0, 0], [0, 0, 0]], dtype=np.float32)
        counts = genres.sum(axis=1)
        np.testing.assert_allclose(scoring.genre_jaccard(genres, counts, 0), [1.0, .5, 0.0])
        empty = scoring.genre_jaccard(genres, counts, 2)
        np.testing.assert_array_equal(empty, [0.0, 0.0, 0.0])

    def test_combine_scores_is_weighted_sum(self):
        parts = {'sbert': np.array([1.0, .5, .8]), 'svd': np.array([1.0, 0.0, .5]), 'has_svd': True}
        genre = np.array([1.0, .5, 0.0])
        quality = np.array([.2, .4, .6])
        weights = {'sbert': .4, 'svd': .3, 'imdb': .15, 'genre': .15}
        expected = [.4 + .3 + .03 + .15, .2 + 0 + .06 + .075, .32 + .15 + .09 + 0]
        np.testing.assert_allclose(scoring.combine_scores(parts, genre, quality, weights), expected)


class SvdTrainingTests(unittest.TestCase):
    def setUp(self):
        rows = [(u, m, float(1 + (u * m) % 5)) for u in range(30) for m in range(12) if (u + m) % 3]
        rows += [(0, 99, 4.0), (500, 1, 5.0)]  # film 99 and user 500 have one rating each
        self.ratings = pd.DataFrame(rows, columns=['userId', 'movieId', 'rating']).astype(
            {'userId': 'int32', 'movieId': 'int32', 'rating': 'float32'})
        self.catalog = set(range(11)) | {99}  # film 11 is not in the catalogue

    def train(self, ratings):
        return scoring.train_svd_item_factors(
            ratings, self.catalog, k=3, min_movie_ratings=2, min_user_ratings=2, random_state=7)

    def test_svd_filters_sparse_films_and_users(self):
        factors, movie_ids = self.train(self.ratings)
        self.assertNotIn(99, set(movie_ids))
        self.assertNotIn(11, set(movie_ids))
        without_sparse_user = self.ratings[self.ratings['userId'] != 500]
        np.testing.assert_array_equal(self.train(without_sparse_user)[0], factors)

    def test_svd_rows_are_unit_norm_and_ids_align(self):
        factors, movie_ids = self.train(self.ratings)
        self.assertEqual(factors.shape, (len(movie_ids), 3))
        self.assertEqual(factors.dtype, np.float32)
        np.testing.assert_allclose(np.linalg.norm(factors, axis=1), 1.0, rtol=1e-5)
        self.assertTrue(set(movie_ids) <= self.catalog)
        self.assertEqual(len(set(movie_ids)), len(movie_ids))

    def test_svd_is_deterministic_with_random_state(self):
        first, ids_first = self.train(self.ratings)
        second, ids_second = self.train(self.ratings)
        np.testing.assert_array_equal(first, second)
        np.testing.assert_array_equal(ids_first, ids_second)


if __name__ == '__main__':
    unittest.main()
