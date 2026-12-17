"""Regression assets are original synthetic data, never model-quality evidence."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from tests.fixture_assets import build_fixture_assets, fixture_application


class FixtureAssetTests(unittest.TestCase):
    def test_assets_have_matching_identities_and_deterministic_vectors(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as first, tempfile.TemporaryDirectory(dir=Path(__file__).parent) as second:
            data, cache = build_fixture_assets(Path(first))
            other_data, other_cache = build_fixture_assets(Path(second))
            catalog = pd.read_csv(data / 'cleaned_movies.csv')
            self.assertEqual(len(catalog), 28)
            self.assertTrue(catalog['id'].is_unique)
            self.assertTrue(catalog['movieId'].is_unique)
            pd.testing.assert_frame_equal(catalog[['id', 'movieId']], pd.read_csv(data / 'sbert_movies_metadata.csv'))
            index = pd.read_csv(cache / 'svd_movie_index.csv')
            pd.testing.assert_frame_equal(index, pd.read_csv(data / 'svd_movie_index.csv'))
            np.testing.assert_array_equal(index['svd_idx'], np.arange(27))
            dark_tower = catalog.loc[catalog['title'] == 'The Dark Tower', 'movieId'].iloc[0]
            self.assertNotIn(dark_tower, set(index['movieId']))
            for filename, shape in [('sbert_embeddings.npy', (28, 384)), ('svd_features.npy', (27, 50))]:
                vectors = np.load(cache / filename, allow_pickle=False)
                self.assertEqual(vectors.shape, shape)
                self.assertEqual(vectors.dtype, np.dtype('float32'))
                self.assertTrue(np.isfinite(vectors).all())
                np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1., atol=1e-6)
                np.testing.assert_array_equal(vectors, np.load(other_cache / filename, allow_pickle=False))
            self.assertEqual((data / 'cleaned_movies.csv').read_bytes(), (other_data / 'cleaned_movies.csv').read_bytes())
            self.assertTrue(pd.read_csv(data / 'links.csv').empty)

    def test_application_uses_temporary_assets_and_restores_import_state(self):
        before = {name: sys.modules.get(name) for name in ('main', 'recommender', 'omdb_client')}
        with patch.dict(os.environ, {'CINEMATCH_TEST_REAL_DATA': '0'}):
            old_data = os.environ.get('CINEMATCH_DATA_DIR')
            old_cache = os.environ.get('CINEMATCH_CACHE_DIR')
            with fixture_application() as main:
                import recommender
                folder = Path(recommender.CACHE_DIR).parent
                self.assertEqual(len(main.recommender.df), 28)
                self.assertEqual(Path(recommender.BASE_DATA_DIR), folder / 'dataset')
                self.assertTrue(folder.is_dir())
                self.assertTrue(main.model_state()['model_ready'])
            self.assertFalse(folder.exists())
            self.assertEqual(os.environ.get('CINEMATCH_DATA_DIR'), old_data)
            self.assertEqual(os.environ.get('CINEMATCH_CACHE_DIR'), old_cache)
            for name, module in before.items():
                self.assertIs(sys.modules.get(name), module)


if __name__ == '__main__':
    unittest.main()
