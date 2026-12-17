"""Original tiny assets for offline regression tests, never production models.

Vectors are deterministic arithmetic test inputs, not learned embeddings. Movie
names needed for identity regressions are labels; all descriptions and other
metadata are invented. No MovieLens or Hugging Face downloads are required.
"""
from contextlib import contextmanager, ExitStack
import importlib
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import numpy as np
import pandas as pd
import requests


def _vectors(rows, dimensions):
    """Generate repeatable nonzero unit vectors without RNG/version dependence."""
    grid = np.arange(rows * dimensions, dtype=np.float64).reshape(rows, dimensions)
    values = ((grid * 17 + 11) % 101 - 50).astype(np.float32)
    values /= np.linalg.norm(values, axis=1, keepdims=True)
    return values


def build_fixture_assets(root):
    """Write a 28-row catalog plus identity-bound matrices under ``root``."""
    root = Path(root)
    data, cache = root / 'dataset', root / 'cache'
    data.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    identities = [
        (340677, 'I.T.', '2016-01-01'),
        (82283, 'It', '1927-01-01'),
        (9320, 'The Avengers', '1998-01-01'),
        (24428, 'The Avengers', '2012-01-01'),
        (238, 'The Godfather', '1972-01-01'),
        (353491, 'The Dark Tower', '2017-01-01'),
        (27205, 'Inception', '2010-01-01'),
    ] + [(9_000_000 + i, f'Fixture Lantern {i:02d}', f'{2000 + i:04d}-01-01') for i in range(21)]
    genres = ['Drama, Crime', 'Comedy', 'Action, Adventure', 'Science Fiction', 'Drama']
    rows = []
    for i, (movie_id, title, release_date) in enumerate(identities):
        rows.append({
            'id': movie_id, 'movieId': 50_001 + i, 'title': title,
            'overview': f'Original test vignette {i}: a lantern keeper solves a paper maze beside an imaginary harbor.',
            'genres': genres[i % len(genres)], 'director': f'Fixture Director {i % 4}',
            'cast': f'Fixture Performer {i % 6}, Fixture Performer {(i + 1) % 6}',
            'keywords': 'lantern, maze, harbor', 'release_date': release_date,
            'vote_count': 600 + i * 73, 'vote_average': 5.0 + (i % 9) * 0.4,
            'popularity': float(i + 1),
        })
    catalog = pd.DataFrame(rows)
    catalog.to_csv(data / 'cleaned_movies.csv', index=False)
    catalog[['id', 'movieId']].to_csv(data / 'sbert_movies_metadata.csv', index=False)
    pd.DataFrame(columns=['movieId', 'imdbId']).to_csv(data / 'links.csv', index=False)
    svd_ids = catalog.loc[catalog['title'] != 'The Dark Tower', 'movieId'].to_numpy()
    mapping = pd.DataFrame({'movieId': svd_ids, 'svd_idx': np.arange(len(svd_ids))})
    mapping.to_csv(data / 'svd_movie_index.csv', index=False)
    mapping.to_csv(cache / 'svd_movie_index.csv', index=False)
    np.save(cache / 'sbert_embeddings.npy', _vectors(len(catalog), 384))
    np.save(cache / 'svd_features.npy', _vectors(len(svd_ids), 50))
    return data, cache


@contextmanager
def fixture_application():
    """Import the app against isolated assets, then restore modules and env.

    ``CINEMATCH_TEST_REAL_DATA=1`` explicitly selects the existing catalog and
    configured cache paths. Missing real assets fail normally; no test is skipped.
    Network access remains mocked in either mode. Classes receive a fresh app so
    rate limiter state and a previous import cannot affect another test class.
    """
    module_names = ('main', 'recommender', 'omdb_client')
    previous = {name: sys.modules.get(name) for name in module_names}
    with ExitStack() as stack:
        if os.environ.get('CINEMATCH_TEST_REAL_DATA') != '1':
            folder = stack.enter_context(tempfile.TemporaryDirectory(prefix='fixture-', dir=Path(__file__).parent))
            data, cache = build_fixture_assets(Path(folder))
            stack.enter_context(patch.dict(os.environ, {
                'CINEMATCH_DATA_DIR': str(data), 'CINEMATCH_CACHE_DIR': str(cache),
                'OMDB_API_KEY': '',
            }))
        stack.enter_context(patch.object(requests, 'get', side_effect=requests.ConnectionError('offline regression test')))
        for name in module_names:
            sys.modules.pop(name, None)
        try:
            main = importlib.import_module('main')
            stack.enter_context(patch.object(main.recommender, '_save_tr_cache', return_value=None))
            omdb = sys.modules['omdb_client']
            stack.enter_context(patch.object(omdb, 'save_cache', return_value=None))
            yield main
        finally:
            # Ensure no test worker can use temporary files after their cleanup.
            for name, executor in [('recommender', '_TRANSLATION_EXECUTOR'), ('omdb_client', '_EXECUTOR')]:
                module = sys.modules.get(name)
                if module is not None and hasattr(module, executor):
                    getattr(module, executor).shutdown(wait=True, cancel_futures=True)
            for name, module in previous.items():
                sys.modules.pop(name, None)
                if module is not None:
                    sys.modules[name] = module
