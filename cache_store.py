"""Atomic JSON persistence with per-leaf merging between threads and processes."""

from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import threading
import time

_MISSING = object()
_PATH_LOCKS = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _read(path, *, strict_io=False):
    try:
        with path.open('r', encoding='utf-8') as stream:
            value = json.load(stream)
        return value if isinstance(value, dict) else {}
    except FileNotFoundError:
        return {}
    except OSError:
        if strict_io:
            raise
        return {}
    except (ValueError, TypeError):
        return {}


def _changes(before, after, path=()):
    if isinstance(after, dict) and (isinstance(before, dict) or before is _MISSING):
        previous = before if isinstance(before, dict) else {}
        for key in previous.keys() | after.keys():
            yield from _changes(previous.get(key, _MISSING), after.get(key, _MISSING), path + (key,))
        if not after and before is _MISSING:
            yield path, {}
    elif before is _MISSING or after is _MISSING or before != after:
        yield path, deepcopy(after) if after is not _MISSING else _MISSING


def _apply(target, path, value):
    current = target
    for key in path[:-1]:
        if not isinstance(current.get(key), dict):
            current[key] = {}
        current = current[key]
    if value is _MISSING:
        current.pop(path[-1], None)
    else:
        current[path[-1]] = deepcopy(value)


@contextmanager
def _process_lock(path, timeout=.25):
    """Lock a stable sidecar while the JSON file is atomically replaced."""
    with path.open('a+b') as stream:
        if stream.seek(0, os.SEEK_END) == 0:
            stream.write(b'\0')
            stream.flush()
        deadline = time.monotonic() + timeout
        while True:
            try:
                stream.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Cache is busy')
                time.sleep(.005)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class AtomicJSONCache:
    """Merge changed leaves into the latest disk snapshot on flush.

    `update` replaces a local top-level value; `replace` replaces the local
    snapshot. Both preserve unrelated writes from another cache instance.
    Failed writes retain pending changes for a later flush.
    """

    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._data = _read(self.path)
        self._baseline = deepcopy(self._data)
        self._dirty = {}
        identity = os.path.normcase(str(self.path.resolve()))
        with _PATH_LOCKS_GUARD:
            self._path_lock = _PATH_LOCKS.setdefault(identity, threading.Lock())

    def snapshot(self):
        with self._lock:
            return deepcopy(self._data)

    def _track_key(self, key):
        self._dirty = {p: v for p, v in self._dirty.items() if p[0] != key}
        self._dirty.update(_changes(self._baseline.get(key, _MISSING),
                                    self._data.get(key, _MISSING), (key,)))

    def update(self, key, value):
        with self._lock:
            self._data[key] = deepcopy(value)
            self._track_key(key)

    def update_path(self, path, value):
        if not path:
            raise ValueError('A cache path must contain at least one key')
        with self._lock:
            _apply(self._data, tuple(path), value)
            self._track_key(path[0])

    def replace(self, value):
        if not isinstance(value, dict):
            raise TypeError('A cache snapshot must be a dictionary')
        with self._lock:
            self._data = deepcopy(value)
            self._dirty = dict(_changes(self._baseline, self._data))

    def flush(self):
        """True after a write; False when unchanged or unable to write."""
        with self._lock:
            if not self._dirty:
                return False
            temporary = None
            acquired = self._path_lock.acquire(timeout=.25)
            if not acquired:
                return False
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with _process_lock(self.path.with_name(self.path.name + '.lock')):
                    merged = _read(self.path, strict_io=True)
                    for path, value in self._dirty.items():
                        _apply(merged, path, value)
                    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                                     dir=self.path.parent, prefix=self.path.name + '.',
                                                     suffix='.tmp', delete=False) as stream:
                        temporary = stream.name
                        json.dump(merged, stream, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary, self.path)
                    temporary = None
                    self._data = merged
                    self._baseline = deepcopy(merged)
                    self._dirty.clear()
                    return True
            except (OSError, ValueError, TypeError):
                return False
            finally:
                self._path_lock.release()
                if temporary is not None:
                    try:
                        os.unlink(temporary)
                    except OSError:
                        pass
