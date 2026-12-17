import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import requests
import omdb_client as omdb


class Response:
    status_code = 200

    def __init__(self, data=None):
        self.data = data or {'Response': 'True', 'Poster': 'https://m.media-amazon.com/images/M/test._V1_QL75.jpg',
                             'imdbRating': '8.5', 'imdbVotes': '10,000', 'Actors': 'Actor',
                             'Plot': 'A successful movie story.', 'Awards': '', 'Rated': 'PG', 'BoxOffice': 'N/A'}

    def json(self):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class OmdbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'omdb.json'
        self.patches = [patch.object(omdb, 'CACHE_FILE', str(self.path)),
                        patch.dict(os.environ, {'OMDB_API_KEY': 'test-key'})]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        omdb._memory_cache = {}
        omdb.load_cache()

    def test_cache_directory_environment_override(self):
        env = dict(os.environ, CINEMATCH_CACHE_DIR=self.tmp.name)
        process = subprocess.run([sys.executable, '-B', '-c', 'import omdb_client; print(omdb_client.CACHE_FILE)'],
                                 env=env, capture_output=True, text=True, check=True)
        self.assertEqual(Path(process.stdout.strip()), Path(self.tmp.name) / 'omdb_cache.json')

    def test_longer_omdb_plot_updates_english_overview_for_localization(self):
        with patch.object(omdb.requests, 'get', return_value=Response()):
            result = omdb.enrich_movies_parallel([{'imdb_id': 'ttplot', 'overview': 'Short.', 'overview_en': 'Short.'}])
        self.assertEqual(result[0]['overview_en'], 'A successful movie story.')

    def test_malformed_cached_fields_are_ignored_and_success_fields_are_strings(self):
        self.path.write_text(json.dumps({'ttshape': {'poster': ['bad'], 'plot': 42, 'imdb_rating': {'bad': True}}}))
        omdb.load_cache()
        with patch.object(omdb.requests, 'get', return_value=Response()):
            self.assertEqual(omdb.get_movie_omdb(imdb_id='ttshape')['imdb_rating'], '8.5')
        with patch.object(omdb.requests, 'get', return_value=Response({'Response': 'True', 'Plot': ['bad'], 'Actors': 23})):
            result = omdb.enrich_movies_parallel([{'imdb_id': 'ttshape2', 'overview': 'Catalog plot'}])
        self.assertEqual(result[0]['plot'], 'Catalog plot')

    def test_transient_failure_is_not_persisted_and_next_call_recovers(self):
        with patch.object(omdb.requests, 'get', side_effect=[requests.Timeout(), Response()]):
            self.assertIsNone(omdb.get_movie_omdb(imdb_id='tt1')['poster'])
            omdb.save_cache()
            if self.path.exists():
                self.assertNotIn('tt1', json.loads(self.path.read_text()))
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt1')['imdb_rating'], '8.5')

    def test_invalid_json_is_retried_instead_of_poisoning_cache(self):
        with patch.object(omdb.requests, 'get', side_effect=[Response(ValueError('bad json')), Response()]):
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt2')['imdb_rating'], 'N/A')
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt2')['imdb_rating'], '8.5')

    def test_requests_use_env_key_https_bounded_timeout_and_no_redirects(self):
        def request(url, **kwargs):
            self.assertEqual(url, 'https://www.omdbapi.com/')
            self.assertEqual(kwargs['params']['apikey'], 'test-key')
            self.assertEqual(kwargs['timeout'], (1.0, 2.0))
            self.assertFalse(kwargs['allow_redirects'])
            return Response()
        with patch.object(omdb.requests, 'get', side_effect=request):
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt3')['imdb_rating'], '8.5')

    def test_without_key_cached_data_works_and_network_is_skipped(self):
        self.path.write_text(json.dumps({'tt4': {'poster': None, 'imdb_rating': '7.0', 'plot': 'story'}}))
        omdb.load_cache()
        with patch.dict(os.environ, {}, clear=True), patch.object(omdb.requests, 'get', return_value=Response()):
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt4')['imdb_rating'], '7.0')
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt5')['imdb_rating'], 'N/A')

    def test_legacy_empty_entries_are_ignored_without_rewriting_disk(self):
        old = {'tt6': {'poster': None, 'imdb_rating': 'N/A', 'imdb_votes': 'N/A', 'plot': '', 'actors': ''}}
        self.path.write_text(json.dumps(old))
        omdb.load_cache()
        omdb.save_cache()
        self.assertEqual(json.loads(self.path.read_text()), old)
        with patch.object(omdb.requests, 'get', return_value=Response()):
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt6')['imdb_rating'], '8.5')

    def test_unsafe_poster_urls_are_rejected(self):
        unsafe = ['javascript:alert(1)', 'http://m.media-amazon.com/a.jpg',
                  'https://m.media-amazon.com.evil.test/a.jpg', 'https://localhost/a.jpg',
                  'https://user:pass@m.media-amazon.com/a.jpg']
        for i, url in enumerate(unsafe):
            with self.subTest(url=url), patch.object(omdb.requests, 'get', return_value=Response({'Response': 'True', 'Poster': url, 'imdbRating': '7'})):
                self.assertIsNone(omdb.get_movie_omdb(imdb_id=f'ttbad{i}')['poster'])

    def test_expired_success_is_refreshed_and_unchanged_reads_do_not_dump_cache(self):
        self.path.write_text(json.dumps({'tt7': {'poster': None, 'imdb_rating': '7.0', 'plot': 'old', '_cached_at': 1}}))
        omdb.load_cache()
        with patch.object(omdb.requests, 'get', return_value=Response()):
            self.assertEqual(omdb.get_movie_omdb(imdb_id='tt7')['imdb_rating'], '8.5')
        omdb.save_cache()
        stamp = self.path.stat().st_mtime_ns
        omdb.get_movie_omdb(imdb_id='tt7')
        omdb.save_cache()
        self.assertEqual(self.path.stat().st_mtime_ns, stamp)

    def test_many_uncached_movies_return_at_batch_deadline(self):
        release = threading.Event()
        started_requests = []
        timer = threading.Timer(.45, release.set)
        timer.start()
        def slow(*args, **kwargs):
            started_requests.append(1)
            release.wait(1)
            return Response()
        movies = [{'imdb_id': f'tt{i}', 'overview': 'catalog story'} for i in range(100)]
        try:
            with patch.object(omdb, 'BATCH_BUDGET_SECONDS', .08, create=True), patch.object(omdb.requests, 'get', side_effect=slow):
                started = time.monotonic()
                result = omdb.enrich_movies_parallel(movies)
                elapsed = time.monotonic() - started
                self.assertLess(elapsed, .25)
                self.assertEqual(len(result), 100)
                self.assertEqual(result[-1]['plot'], 'catalog story')
        finally:
            release.set()
            timer.cancel()
            time.sleep(.04)
        self.assertGreater(len(started_requests), 0)
        self.assertLessEqual(len(started_requests), 6, 'Expired batches must not leave queued requests')

    def test_concurrent_batches_share_six_network_slots(self):
        lock = threading.Lock()
        active = maximum = 0
        def slow(*args, **kwargs):
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            time.sleep(.04)
            with lock:
                active -= 1
            return Response()
        with patch.object(omdb.requests, 'get', side_effect=slow):
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
                futures = [executor.submit(omdb.enrich_movies_parallel,
                    [{'imdb_id': f'tt{batch}_{i}'} for i in range(12)]) for batch in range(3)]
                for f in futures:
                    self.assertEqual(len(f.result(timeout=2)), 12)
        self.assertLessEqual(maximum, 6)


if __name__ == '__main__':
    unittest.main()
