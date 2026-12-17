"""Optional OMDb enrichment with bounded network work and durable success caches."""

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import os
import threading
import time
from urllib.parse import urlsplit

import requests

from cache_store import AtomicJSONCache

CACHE_FILE = os.path.join(os.environ.get('CINEMATCH_CACHE_DIR') or
                          os.path.join(os.path.dirname(__file__), 'cache'), 'omdb_cache.json')
CACHE_TTL_SECONDS = 7 * 24 * 60 * 60
BATCH_BUDGET_SECONDS = 3.25
_EXECUTOR = ThreadPoolExecutor(max_workers=6, thread_name_prefix='omdb')
_NETWORK_SLOTS = threading.BoundedSemaphore(6)
_CACHE_LOCK = threading.RLock()
_memory_cache = {}
_store = None
_legacy_cached_at = 0
_EMPTY = {'poster': None, 'imdb_rating': 'N/A', 'imdb_votes': 'N/A',
          'actors': '', 'plot': '', 'awards': '', 'rated': '', 'box_office': ''}
_POSTER_HOSTS = {'m.media-amazon.com', 'ia.media-imdb.com', 'images-na.ssl-images-amazon.com'}


def upgrade_poster_quality(poster_url):
    """Accept only known HTTPS poster CDNs and improve Amazon image resolution."""
    if not isinstance(poster_url, str) or not poster_url or any(c.isspace() for c in poster_url):
        return None
    try:
        parts = urlsplit(poster_url)
        if (parts.scheme != 'https' or parts.hostname not in _POSTER_HOSTS or
                parts.username or parts.password or parts.port not in (None, 443)):
            return None
    except ValueError:
        return None
    if parts.hostname == 'm.media-amazon.com' and '._V1_' in poster_url:
        return poster_url.split('._V1_')[0] + '._V1_SX800.jpg'
    return poster_url


def _useful(value):
    return isinstance(value, dict) and any(v not in (None, '', 'N/A') for v in _public(value).values())


def _public(value):
    result = {key: value[key] if isinstance(value.get(key), str) else default
              for key, default in _EMPTY.items()}
    result['poster'] = upgrade_poster_quality(result['poster'])
    return result


def load_cache():
    global _memory_cache, _store, _legacy_cached_at
    with _CACHE_LOCK:
        _store = AtomicJSONCache(CACHE_FILE)
        try:
            _legacy_cached_at = os.path.getmtime(CACHE_FILE)
        except OSError:
            _legacy_cached_at = time.time()
        # Old transient fallbacks are ignored in memory; loading never rewrites disk.
        _memory_cache = {key: value for key, value in _store.snapshot().items() if _useful(value)}


def save_cache():
    with _CACHE_LOCK:
        return _store.flush()


def _key(imdb_id, title, year):
    return imdb_id if imdb_id else f'{title}_{year}'


def _cached(cache_key):
    with _CACHE_LOCK:
        value = _memory_cache.get(cache_key)
        if not _useful(value):
            return None, False
        try:
            timestamp = float(value.get('_cached_at', _legacy_cached_at))
        except (ValueError, TypeError):
            timestamp = 0
        return _public(value), 0 <= time.time() - timestamp < CACHE_TTL_SECONDS


def _fetch(imdb_id=None, title=None, year=None):
    cache_key = _key(imdb_id, title, year)
    cached, fresh = _cached(cache_key)
    key = os.environ.get('OMDB_API_KEY', '').strip()
    if fresh or not key:
        return cached or dict(_EMPTY)
    params = {'apikey': key}
    if imdb_id and str(imdb_id).startswith('tt'):
        params['i'] = str(imdb_id)
    elif title:
        params['t'] = str(title)
        if year:
            params['y'] = str(year)[:4]
    else:
        return cached or {}
    try:
        response = requests.get('https://www.omdbapi.com/', params=params,
                                timeout=(1.0, 2.0), allow_redirects=False)
        if response.status_code == 200:
            data = response.json()
            if isinstance(data, dict) and data.get('Response') == 'True':
                result = {'poster': upgrade_poster_quality(data.get('Poster')),
                          'imdb_rating': data.get('imdbRating', 'N/A'),
                          'imdb_votes': data.get('imdbVotes', 'N/A'),
                          'actors': data.get('Actors', ''), 'plot': data.get('Plot', ''),
                          'awards': data.get('Awards', ''), 'rated': data.get('Rated', ''),
                          'box_office': data.get('BoxOffice', '')}
                result = _public(result)
                if _useful(result):
                    stored = dict(result, _cached_at=time.time())
                    with _CACHE_LOCK:
                        _memory_cache[cache_key] = stored
                        _store.update(cache_key, stored)
                return result
    except (requests.RequestException, ValueError, TypeError):
        pass
    # Timeouts, malformed responses and API errors must be retried on a later call.
    return cached or dict(_EMPTY)


def get_movie_omdb(imdb_id=None, title=None, year=None):
    """Return enrichment or fallback without admitting unbounded external work."""
    cached, fresh = _cached(_key(imdb_id, title, year))
    if fresh or not os.environ.get('OMDB_API_KEY', '').strip():
        return cached or dict(_EMPTY)
    if not _NETWORK_SLOTS.acquire(blocking=False):
        return cached or dict(_EMPTY)
    try:
        return _fetch(imdb_id, title, year)
    finally:
        _NETWORK_SLOTS.release()


def _run_admitted(movie):
    try:
        return _fetch(movie.get('imdb_id'), movie.get('title'), movie.get('year'))
    finally:
        _NETWORK_SLOTS.release()


def _enrich(movie, data):
    movie['poster'] = data.get('poster')
    movie['omdb_rating'] = data.get('imdb_rating', 'N/A')
    if data.get('actors'):
        movie['actors'] = data['actors']
    overview = movie.get('overview') or ''
    movie['plot'] = data['plot'] if data.get('plot') and len(data['plot']) > len(overview) else overview
    if len(movie['plot']) > len(movie.get('overview_en') or ''):
        movie['overview_en'] = movie['plot']
    return movie


def enrich_movies_parallel(movies_list):
    """Enrich in input order within one deadline; unfinished work stays bounded.

    The shared semaphore permits at most six submitted/running requests across
    all callers. A timed-out batch returns catalog/stale data immediately; its
    bounded running requests may finish and warm the cache for the next call.
    """
    deadline = time.monotonic() + BATCH_BUDGET_SECONDS
    movies = list(movies_list)
    result, pending = [], []
    for index, movie in enumerate(movies):
        data, fresh = _cached(_key(movie.get('imdb_id'), movie.get('title'), movie.get('year')))
        result.append(_enrich(movie, data or dict(_EMPTY)))
        if not fresh and os.environ.get('OMDB_API_KEY', '').strip():
            pending.append(index)
    active = {}
    cursor = 0
    while time.monotonic() < deadline:
        while cursor < len(pending) and time.monotonic() < deadline:
            if not _NETWORK_SLOTS.acquire(blocking=False):
                break
            index = pending[cursor]
            cursor += 1
            try:
                future = _EXECUTOR.submit(_run_admitted, movies[index])
            except RuntimeError:
                _NETWORK_SLOTS.release()
                break
            active[future] = index
        if not active:
            break
        done, _ = wait(active, timeout=max(0, deadline - time.monotonic()), return_when=FIRST_COMPLETED)
        if not done:
            break
        for future in done:
            index = active.pop(future)
            try:
                _enrich(result[index], future.result())
            except (requests.RequestException, ValueError, TypeError):
                pass
    # Never wait for an executor shutdown at the end of a request.
    save_cache()
    return result


load_cache()
