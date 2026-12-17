import ast
import json
import importlib.util
from pathlib import Path
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd

# Loading definitions keeps module-level singleton startup out of isolated fixtures.
SOURCE = Path(__file__).resolve().parents[1] / 'recommender.py'
spec = importlib.util.spec_from_file_location('engine_under_test', SOURCE)
engine = importlib.util.module_from_spec(spec)
tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
tree.body = [node for node in tree.body if not (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'recommender' for t in node.targets))]
exec(compile(tree, str(SOURCE), 'exec'), engine.__dict__)


class RecommenderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=SOURCE.parent / "tests")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        titles = ['I.T.', 'It', 'Same', 'Same', 'Tiny']
        self.catalog = pd.DataFrame({
            'id': [340677, 82283, 10, 11, 12], 'movieId': [1, 2, 3, 4, 5],
            'title': titles, 'overview': ['An English story.'] * 5,
            'genres': ['Drama', 'Comedy', 'Drama, Comedy', '', 'Drama'],
            'director': ['Director'] * 5, 'cast': ['Actor'] * 5,
            'keywords': ['story'] * 5, 'release_date': ['2016-01-01', '1927-01-01', '1998-01-01', '2012-01-01', '2020-01-01'],
            'vote_count': [1000, 100, 700, 900, 2], 'vote_average': [6., 7., 8., 9., 1.],
            'popularity': [1.] * 5,
        })
        self.catalog.to_csv(self.folder / 'movies.csv', index=False)
        self.catalog[['id', 'movieId']].to_csv(self.folder / 'sbert_metadata.csv', index=False)
        index = pd.DataFrame({'movieId': [1, 2, 3, 4], 'svd_idx': [0, 1, 2, 3]})
        index.to_csv(self.folder / 'svd_index.csv', index=False)
        index.to_csv(self.folder / 'svd_reference.csv', index=False)
        vectors = np.zeros((5, 384), dtype=np.float32)
        vectors[:, 0] = [1., .9, .8, .7, .6]
        np.save(self.folder / 'sbert.npy', vectors)
        np.save(self.folder / 'svd.npy', np.ones((4, 50), dtype=np.float32) / np.sqrt(50))
        names = {
            'CACHE_DIR': str(self.folder), 'MOVIES_PATH': str(self.folder / 'movies.csv'),
            'LINKS_PATH': str(self.folder / 'absent.csv'), 'TR_CACHE_PATH': str(self.folder / 'tr.json'),
            'SBERT_CACHE_PATH': str(self.folder / 'sbert.npy'), 'SVD_CACHE_PATH': str(self.folder / 'svd.npy'),
            'SVD_INDEX_CACHE_PATH': str(self.folder / 'svd_index.csv'),
            'SBERT_METADATA_PATH': str(self.folder / 'sbert_metadata.csv'),
            'SVD_METADATA_PATH': str(self.folder / 'svd_reference.csv'),
            'MODEL_MANIFEST_PATH': str(self.folder / 'manifest.json'),
            'MATRIX_CACHE_PATH': str(self.folder / 'count.npz'),
        }
        self.constants = patch.multiple(engine, create=True, **names)
        self.constants.start()
        self.addCleanup(self.constants.stop)
        self.rec = engine.HybridRecommender()

    def test_movie_by_id_returns_selected_catalog_details(self):
        movie = self.rec.get_movie_by_id(10, lang='en')
        self.assertEqual((movie['id'], movie['year'], movie['genres']), (10, '1998', 'Drama, Comedy'))
        self.assertEqual(movie['overview_en'], 'An English story.')
        self.assertIsNone(self.rec.get_movie_by_id(99999))

    def test_translation_batch_returns_within_budget_without_late_movie_mutation(self):
        class Response:
            status_code = 200
            def json(self):
                return [[['Türkçe özet.', None]]]
        def slow_request(*args, **kwargs):
            time.sleep(.12)
            return Response()
        movies = [{'id': 1000 + n, 'overview': f'English story {n}'} for n in range(20)]
        with patch.object(engine, 'TRANSLATION_BUDGET_SECONDS', .03, create=True):
            with patch.object(engine.requests, 'get', side_effect=slow_request):
                start = time.monotonic()
                result = self.rec.localize_movies_tr(movies)
                elapsed = time.monotonic() - start
                snapshot = [dict(movie) for movie in result]
                time.sleep(.15)
        self.assertLess(elapsed, .1)
        self.assertEqual(result, snapshot)
        self.assertTrue(all(movie.get('overview_tr', '') == '' for movie in result))

    def test_failed_translation_keeps_english_as_fallback_without_claiming_turkish(self):
        with patch.object(engine.requests, 'get', side_effect=engine.requests.Timeout()):
            result = self.rec.localize_movies_tr([{'id': 88, 'overview': 'Uncached English story'}])
        self.assertEqual(result[0]['overview'], 'Uncached English story')
        self.assertEqual(result[0].get('overview_tr', ''), '')
        self.assertNotIn('88', self.rec.tr_cache['plots'])

    def test_malformed_translation_json_falls_back_without_cache_and_retries(self):
        class Response:
            status_code = 200
            def __init__(self, payload):
                self.payload = payload
            def json(self):
                return self.payload
        malformed = [
            {'error': 'temporary provider error'},
            [{'error': 'temporary provider error'}],
            [[{'text': 'unexpected segment object'}]],
            [['unexpected string segment']],
            [[['Türkçe başlangıç.'], {'error': 'broken remainder'}]],
            [[[17]]],
            [[['   ']]],
            [[[]]],
            None,
            [],
        ]
        for index, payload in enumerate(malformed):
            with self.subTest(payload=payload):
                movie_id = 9000 + index
                english = 'An English plot with no cached translation.'
                with patch.object(engine.requests, 'get', side_effect=[Response(payload), Response([[['Türkçe özet.', None]]])]):
                    result = self.rec.localize_movies_tr([{'id': movie_id, 'overview': english}])
                    self.assertEqual(result[0]['overview'], english)
                    self.assertEqual(result[0]['overview_tr'], '')
                    self.assertNotIn(str(movie_id), self.rec.tr_cache['plots'])
                    retried = self.rec.localize_movies_tr([{'id': movie_id, 'overview': english}])
                self.assertEqual(retried[0]['overview'], 'Türkçe özet.')
                self.assertEqual(self.rec.tr_cache['plots'][str(movie_id)], 'Türkçe özet.')

    def test_english_localization_keeps_longer_enrichment_plot(self):
        movie = {'id': 123, 'overview_en': 'Short overview.', 'plot': 'A much longer enriched plot supplied by OMDb.'}
        self.rec.localize_movies_tr([movie], lang='en')
        self.assertEqual(movie['overview'], 'A much longer enriched plot supplied by OMDb.')

    def test_translation_concurrency_is_bounded_across_requests(self):
        lock = threading.Lock()
        active = maximum = 0
        timeouts = []
        class Response:
            status_code = 200
            def json(self):
                return [[['Türkçe özet.', None]]]
        def request(*args, **kwargs):
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
                timeouts.append(kwargs['timeout'])
            time.sleep(.02)
            with lock:
                active -= 1
            return Response()
        def localize(batch):
            return self.rec.localize_movies_tr([{'id': batch * 10 + n, 'overview': f'English story {n}'} for n in range(8)])
        with patch.object(engine.requests, 'get', side_effect=request):
            with ThreadPoolExecutor(max_workers=3) as pool:
                batches = list(pool.map(localize, range(3)))
        self.assertTrue(any(movie['overview'] == 'Türkçe özet.' for batch in batches for movie in batch))
        self.assertTrue(all(movie['overview'] == 'Türkçe özet.' or movie['overview'].startswith('English story') for batch in batches for movie in batch))
        self.assertLessEqual(maximum, 5)
        self.assertTrue(all(max(t) <= 3 if isinstance(t, tuple) else t <= 3 for t in timeouts))

    def test_min_votes_is_strict_even_when_fewer_candidates_qualify(self):
        target, results = self.rec.get_recommendations('I.T.', min_votes=850, top_n=30)
        self.assertEqual([item['id'] for item in results], [11])
        self.assertNotIn(target['id'], [item['id'] for item in results])
        self.assertEqual(self.rec.get_recommendations('I.T.', min_votes=10**9)[1], [])

    def test_target_never_reappears_when_all_catalog_candidates_requested(self):
        target, results = self.rec.get_recommendations('I.T.', min_votes=0, top_n=100)
        self.assertEqual(len(results), 4)
        self.assertNotIn(target['id'], [item['id'] for item in results])

    def test_literal_title_has_priority_over_compact_alias(self):
        target, _ = self.rec.get_recommendations('It')
        self.assertEqual(target['id'], 82283)
        self.assertEqual(self.rec.search_movies('It', lang='en')[0]['id'], 82283)

    def test_search_preserves_identity_and_word_rules_without_scanning_dataframe(self):
        accessor = type(self.rec.df['search_titles'].str)
        with patch.object(accessor, 'contains', side_effect=AssertionError('Full catalog regex scan')):
            for query, expected in [('It', [82283, 340677]), ('I.T.', [340677, 82283]),
                                    ('sam', [11, 10]), ('sa', []), ('tiny', [12]), ('(a+)+$', [])]:
                with self.subTest(query=query):
                    self.assertEqual([m['id'] for m in self.rec.search_movies(query, lang='en')], expected)

    def test_translation_rate_limit_respects_retry_after_and_recovers(self):
        class Limited:
            status_code = 429
            headers = {'Retry-After': '120'}
        class Success:
            status_code = 200
            def json(self): return [[['Türkçe özet.', None]]]
        with patch.object(engine.time, 'monotonic', return_value=100.0) as clock:
            with patch.object(engine.requests, 'get', side_effect=[Limited(), Success()]) as get:
                self.assertEqual(self.rec.translate_text_tr('English story', 'rate-a'), 'English story')
                self.assertEqual(self.rec.translate_text_tr('Another story', 'rate-b'), 'Another story')
                self.assertEqual(get.call_count, 1)
                self.rec.tr_cache['plots']['cached'] = 'Önbellekteki özet.'
                self.assertEqual(self.rec.translate_text_tr('Cached story', 'cached'), 'Önbellekteki özet.')
                clock.return_value = 221.0
                self.assertEqual(self.rec.translate_text_tr('Another story', 'rate-b'), 'Türkçe özet.')
                self.assertEqual(get.call_count, 2)
        self.assertNotIn('rate-a', self.rec.tr_cache['plots'])

    def test_translation_cooldown_allows_only_one_recovery_probe(self):
        class Limited:
            status_code = 429
            headers = {'Retry-After': '1'}
        started, release = threading.Event(), threading.Event()
        def request(*args, **kwargs):
            started.set()
            release.wait(timeout=2)
            return Limited()
        with patch.object(engine.time, 'monotonic', return_value=100.0) as clock:
            with patch.object(engine.requests, 'get', return_value=Limited()):
                self.rec.translate_text_tr('First story', 'first')
            clock.return_value = 102.0
            with patch.object(engine.requests, 'get', side_effect=request) as get:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    pending = pool.submit(self.rec.translate_text_tr, 'Probe story', 'probe')
                    self.assertTrue(started.wait(timeout=1))
                    try:
                        self.assertEqual(self.rec.translate_text_tr('Other story', 'other'), 'Other story')
                        self.assertEqual(get.call_count, 1)
                    finally:
                        release.set()
                    pending.result(timeout=2)

    def test_translation_backoff_is_bounded_for_bad_headers_and_provider_errors(self):
        for status, header, expected in [(429, 'nonsense', 60), (429, 'NaN', 60),
                                         (429, 'Infinity', 60), (429, '-5', 1),
                                         (429, '9999999', 3600), (503, '', 15),
                                         (429, 'Thu, 01 Jan 1970 00:03:40 GMT', 120)]:
            class Response:
                status_code = status
                headers = {'Retry-After': header}
            with self.subTest(status=status, header=header):
                self.rec._translation_retry_at = 0
                with patch.object(engine.time, 'monotonic', return_value=100), patch.object(engine.time, 'time', return_value=100):
                    with patch.object(engine.requests, 'get', return_value=Response()):
                        self.assertEqual(self.rec.translate_text_tr('Original story', 'missing'), 'Original story')
                self.assertEqual(self.rec._translation_retry_at, 100 + expected)
                self.assertNotIn('missing', self.rec.tr_cache['plots'])

    def test_unsuccessful_recovery_probe_rearms_cooldown(self):
        class Invalid:
            status_code = 200
            def json(self): return {'invalid': True}
        for response in [engine.requests.Timeout(), Invalid()]:
            self.rec._translation_retry_at = 1
            with self.subTest(response=type(response).__name__), patch.object(engine.time, 'monotonic', return_value=100):
                kwargs = {'side_effect': response} if isinstance(response, Exception) else {'return_value': response}
                with patch.object(engine.requests, 'get', **kwargs) as get:
                    self.assertEqual(self.rec.translate_text_tr('Original story', 'probe-fail'), 'Original story')
                    self.assertEqual(self.rec.translate_text_tr('Second story', 'probe-fail-2'), 'Second story')
                    self.assertEqual(get.call_count, 1)
                self.assertGreater(self.rec._translation_retry_at, 100)

    def test_successful_probe_preserves_newer_provider_cooldown(self):
        class Limited:
            status_code = 429
            headers = {'Retry-After': '120'}
        class Success:
            status_code = 200
            def json(self): return [[['Türkçe özet.', None]]]
        def recovery(*args, **kwargs):
            self.rec._defer_translation(Limited())
            return Success()
        self.rec._translation_retry_at = 1
        with patch.object(engine.time, 'monotonic', return_value=100):
            with patch.object(engine.requests, 'get', side_effect=recovery):
                self.assertEqual(self.rec.translate_text_tr('Original story', 'probe-race'), 'Türkçe özet.')
            self.assertEqual(self.rec._translation_retry_at, 220)

    def test_selected_id_disambiguates_duplicate_title(self):
        target, _ = self.rec.get_recommendations('Same', movie_id=10)
        self.assertEqual(target['year'], '1998')
        self.assertEqual(target['id'], 10)
        self.assertEqual(self.rec.get_recommendations('Same', movie_id=999999), (None, None))

    def test_invalid_search_bounds_and_language_are_rejected(self):
        for limit in [-1, 0, 51, 100000]:
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.rec.search_movies('it', limit=limit)
        with self.assertRaises(ValueError):
            self.rec.search_movies('it', lang='invalid')
        with self.assertRaises(ValueError):
            self.rec.localize_movies_tr([], lang='invalid')

    def test_invalid_recommendation_mode_and_language_are_rejected(self):
        for kwargs in [{'mode': 'invalid'}, {'lang': 'invalid'}, {'alpha': float('nan')}, {'alpha': 1.1}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.rec.get_recommendations('Same', **kwargs)

    def test_effective_weights_include_genre_and_cold_start_transfer(self):
        target, _ = self.rec.get_recommendations('Tiny', mode='sadece_svd', alpha=.85)
        for key, value in {'sbert': .7225, 'svd': 0., 'imdb': .1275, 'genre': .15}.items():
            self.assertAlmostEqual(target['recommendation_weights'][key], value)
        for mode in ['dengeli', 'konu_odakli', 'izleyici_odakli', 'imdb_odakli', 'sadece_sbert', 'sadece_svd']:
            weights = self.rec.compute_weights(mode, alpha=None, has_svd=True)
            self.assertAlmostEqual(sum(weights.values()), 1.)

    def test_english_localization_does_not_depend_on_translation_service(self):
        movies = [{'id': 77, 'overview': 'Uncached English text', 'genres': 'Drama'}]
        with patch.object(engine.requests, 'get', side_effect=AssertionError('English requested network')):
            localized = self.rec.localize_movies_tr(movies, lang='en')
        self.assertEqual(localized[0]['overview'], 'Uncached English text')
        self.assertFalse((self.folder / 'tr.json').exists())

    def test_read_only_localization_does_not_rewrite_cache(self):
        self.rec.tr_cache['plots']['77'] = 'Türkçe özet.'
        self.rec._save_tr_cache()
        path = self.folder / 'tr.json'
        before = path.stat().st_mtime_ns
        self.rec.localize_movies_tr([{'id': 77, 'overview': 'English text'}], lang='tr')
        self.assertEqual(path.stat().st_mtime_ns, before)

    def test_localization_preserves_other_process_entries_across_later_writes(self):
        other = engine.HybridRecommender()
        self.rec._cache_translation('plots', 'first', 'İlk özet.')
        self.rec._save_tr_cache()
        other._cache_translation('plots', 'second', 'İkinci özet.')
        other._save_tr_cache()
        other._cache_translation('plots', 'third', 'Üçüncü özet.')
        other._save_tr_cache()
        saved = json.loads((self.folder / 'tr.json').read_text(encoding='utf-8'))
        self.assertEqual(set(saved['plots']), {'first', 'second', 'third'})

    def test_cache_resync_does_not_reenable_invalid_legacy_translations(self):
        (self.folder / 'tr.json').write_text(json.dumps({'plots': {'bad': 'The hero and his future.'}, 'queries': {}}), encoding='utf-8')
        other = engine.HybridRecommender()
        other._save_tr_cache()
        self.assertNotIn('bad', other.tr_cache['plots'])

    def test_language_switch_does_not_copy_turkish_plot_into_english(self):
        movie = {'id': 21, 'overview_en': 'Short English.', 'overview_tr': 'Önceden çevrilmiş daha uzun bir Türkçe özet.', 'plot': 'Önceden çevrilmiş daha uzun bir Türkçe özet.'}
        self.rec.localize_movies_tr([movie], lang='en')
        self.assertEqual(movie['overview'], 'Short English.')

    def test_reordered_catalog_fails_instead_of_using_wrong_embedding(self):
        self.catalog.iloc[::-1].to_csv(self.folder / 'movies.csv', index=False)
        with self.assertRaisesRegex(RuntimeError, '(?i)(sbert|catalog|katalog)'):
            engine.HybridRecommender()

    def test_invalid_svd_index_is_rejected(self):
        pd.DataFrame({'movieId': [1, 2, 3, 4], 'svd_idx': [0, 1, 2, 999]}).to_csv(self.folder / 'svd_index.csv', index=False)
        with self.assertRaisesRegex(RuntimeError, '(?i)svd'):
            engine.HybridRecommender()

    def test_nonfinite_model_values_are_rejected(self):
        matrix = np.load(self.folder / 'sbert.npy')
        matrix[0, 0] = np.nan
        np.save(self.folder / 'sbert.npy', matrix)
        with self.assertRaisesRegex(RuntimeError, '(?i)(sbert|finite|sonlu)'):
            engine.HybridRecommender()

    def test_missing_models_fail_without_implicit_training(self):
        (self.folder / 'svd.npy').unlink()
        with patch.object(engine.HybridRecommender, '_train_svd_model', side_effect=AssertionError('Unexpected huge training')):
            with self.assertRaises(RuntimeError):
                engine.HybridRecommender()

    def test_valid_manifest_skips_metadata_reparse_but_detects_changed_reference(self):
        path = self.folder / 'manifest.json'
        self.assertTrue(path.exists())
        first = path.stat().st_mtime_ns
        engine.HybridRecommender()
        self.assertEqual(path.stat().st_mtime_ns, first)
        self.catalog[['id', 'movieId']].iloc[::-1].to_csv(self.folder / 'sbert_metadata.csv', index=False)
        with self.assertRaises(RuntimeError):
            engine.HybridRecommender()

    def test_changed_model_fingerprint_is_rejected_until_explicit_rebuild(self):
        matrix = np.load(self.folder / 'sbert.npy')
        matrix[0, 1] = .25
        np.save(self.folder / 'sbert.npy', matrix)
        with self.assertRaisesRegex(RuntimeError, '(?i)(fingerprint|sb[e]?rt)'):
            engine.HybridRecommender()

    def test_changed_catalog_content_is_not_silently_bound_to_old_vectors(self):
        self.catalog.loc[0, 'overview'] = 'A newly edited plot changes model input.'
        self.catalog.to_csv(self.folder / 'movies.csv', index=False)
        with self.assertRaises(RuntimeError):
            engine.HybridRecommender()

    def test_genre_jaccard_contributes_to_final_score(self):
        _, results = self.rec.get_recommendations('I.T.', min_votes=0, top_n=4, alpha=0)
        by_id = {r['id']: r for r in results}
        # Alpha=0 leaves .85 IMDb and .15 genre; two-genre candidate gets Jaccard=.5.
        self.assertAlmostEqual(by_id[10]['hybrid_score'], round((.85 * self.rec.df.iloc[2]['norm_wr'] + .075) * 100, 1))

    def use_fixed_vectors(self):
        def vectors(rows, dims):
            grid = np.arange(rows * dims, dtype=np.float64).reshape(rows, dims)
            values = ((grid * 17 + 11) % 101 - 50).astype(np.float32)
            return values / np.linalg.norm(values, axis=1, keepdims=True)

        self.rec.sbert_embeddings = vectors(5, 384)
        self.rec.svd_features = vectors(4, 50)

    def test_offline_evaluation_ranks_modes_like_the_app(self):
        # The evaluation must measure the app itself: same candidates, scores and tie order.
        import evaluation
        self.use_fixed_vectors()
        df = self.rec.df
        context = evaluation.EvalContext(
            sbert_embeddings=self.rec.sbert_embeddings, svd_features=self.rec.svd_features,
            svd_rows=self.rec.svd_rows, genre_matrix=self.rec.genre_matrix, genre_counts=self.rec.genre_counts,
            quality=df['norm_wr'].to_numpy(), row_movie_ids=df['movieId_int'].to_numpy(),
            candidate_mask=np.ones(len(df), dtype=bool), popularity=np.zeros(len(df)))
        tmdb_ids = df['id'].to_numpy()
        for movie_id in (340677, 10, 12):  # film 12 has no SVD factors
            seed = int(df.loc[df['id'] == movie_id, 'movieId_int'].iloc[0])
            case = evaluation.EvalCase(0, seed, frozenset({seed}), frozenset())
            rows, _, top = evaluation.rank_case(case, context, 4, np.random.default_rng(0))
            for mode, alpha in evaluation.UI_MODES.items():
                with self.subTest(movie_id=movie_id, mode=mode):
                    _, results = self.rec.get_recommendations(
                        '', top_n=4, alpha=alpha, mode=mode, min_votes=0, lang='en', movie_id=movie_id)
                    self.assertEqual(tmdb_ids[rows[top[mode]]].tolist(), [r['id'] for r in results])

    def test_scores_are_unchanged_by_scoring_refactor(self):
        # Scores captured from the inline formula before it moved to scoring.py;
        # movie 12 has no SVD factors, so it also pins the cold-start path.
        self.use_fixed_vectors()
        expected = {
            (340677, 'dengeli'): [(11, 56.1, 73.2, 41.0), (10, 50.7, 42.0, 57.4), (12, 26.7, 25.4, None), (82283, 23.3, 30.2, 25.9)],
            (340677, 'konu_odakli'): [(11, 60.4, 73.2, 41.0), (10, 47.1, 42.0, 57.4), (12, 31.8, 25.4, None), (82283, 24.4, 30.2, 25.9)],
            (340677, 'izleyici_odakli'): [(10, 54.0, 42.0, 57.4), (11, 49.2, 73.2, 41.0), (82283, 22.4, 30.2, 25.9), (12, 21.3, 25.4, None)],
            (340677, 'imdb_odakli'): [(11, 64.5, 73.2, 41.0), (10, 54.3, 42.0, 57.4), (12, 24.8, 25.4, None), (82283, 21.8, 30.2, 25.9)],
            (10, 'dengeli'): [(340677, 42.4, 42.0, 57.4), (11, 33.5, 30.7, 25.9), (82283, 31.5, 30.1, 28.4), (12, 25.5, 40.3, None)],
            (10, 'konu_odakli'): [(340677, 41.6, 42.0, 57.4), (12, 33.8, 40.3, None), (82283, 32.1, 30.1, 28.4), (11, 31.4, 30.7, 25.9)],
            (10, 'izleyici_odakli'): [(340677, 45.7, 42.0, 57.4), (11, 32.5, 30.7, 25.9), (82283, 31.1, 30.1, 28.4), (12, 16.9, 40.3, None)],
            (10, 'imdb_odakli'): [(11, 48.6, 30.7, 25.9), (340677, 32.2, 42.0, 57.4), (82283, 29.8, 30.1, 28.4), (12, 21.8, 40.3, None)],
            (12, 'dengeli'): [(82283, 56.2, 74.0, None), (10, 44.9, 40.3, None), (11, 34.7, 30.4, None), (340677, 33.4, 25.4, None)],
            (12, 'konu_odakli'): [(82283, 58.4, 74.0, None), (10, 43.9, 40.3, None), (340677, 34.4, 25.4, None), (11, 31.7, 30.4, None)],
            (12, 'izleyici_odakli'): [(82283, 56.2, 74.0, None), (10, 44.9, 40.3, None), (11, 34.7, 30.4, None), (340677, 33.4, 25.4, None)],
            (12, 'imdb_odakli'): [(10, 50.2, 40.3, None), (11, 49.5, 30.4, None), (82283, 45.1, 74.0, None), (340677, 28.0, 25.4, None)],
        }
        alphas = {'dengeli': .85, 'konu_odakli': .90, 'izleyici_odakli': .85, 'imdb_odakli': .60}
        for (movie_id, mode), rows in expected.items():
            with self.subTest(movie_id=movie_id, mode=mode):
                _, results = self.rec.get_recommendations(
                    '', top_n=4, alpha=alphas[mode], mode=mode, min_votes=0, lang='en', movie_id=movie_id)
                actual = [(r['id'], r['hybrid_score'], r['sbert_score'], r['svd_score']) for r in results]
                self.assertEqual(actual, rows)

    def test_popular_pool_is_reused_for_pagination(self):
        first, more, total = self.rec.get_popular_movies(limit=1)
        with patch.object(pd.DataFrame, 'sort_values', side_effect=AssertionError('Sorted each request')):
            second, _, total2 = self.rec.get_popular_movies(limit=1, offset=1)
        self.assertTrue(more)
        self.assertEqual(total, total2)
        self.assertNotEqual(first[0]['id'], second[0]['id'])


    def test_newly_built_cache_does_not_need_legacy_reference_metadata(self):
        self.catalog[['id', 'movieId']].to_csv(self.folder / 'sbert_movie_index.csv', index=False)
        (self.folder / 'sbert_metadata.csv').unlink()
        (self.folder / 'svd_reference.csv').unlink()
        (self.folder / 'manifest.json').unlink()
        loaded = engine.HybridRecommender()
        self.assertEqual(loaded.get_movie_by_id(82283)['title'], 'It')

    def test_rebuild_help_does_not_load_missing_production_assets(self):
        import subprocess, sys, os
        env = dict(os.environ, CINEMATCH_DATA_DIR=str(self.folder / 'missing'))
        result = subprocess.run([sys.executable, str(SOURCE), '--help'], cwd=self.folder,
                                env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--rebuild', result.stdout)

    def test_environment_data_paths_load_an_independent_catalog(self):
        from tests.fixture_assets import build_fixture_assets
        import os
        data, cache = build_fixture_assets(self.folder / 'portable')
        fresh = importlib.util.module_from_spec(spec)
        fresh.__name__ = 'portable_engine'
        with patch.dict(os.environ, {'CINEMATCH_DATA_DIR': str(data), 'CINEMATCH_CACHE_DIR': str(cache),
                                    'CINEMATCH_MODEL_DIR': str(self.folder / 'optional-model')}):
            exec(compile(tree, str(SOURCE), 'exec'), fresh.__dict__)
        loaded = fresh.HybridRecommender()
        self.assertEqual(len(loaded.df), 28)
        self.assertEqual(Path(fresh.LOCAL_MODEL_DIR), self.folder / 'optional-model')


if __name__ == '__main__':
    unittest.main()

