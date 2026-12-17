import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class CacheStoreTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('cache_store'), 'atomic cache helper is missing')
        from cache_store import AtomicJSONCache
        self.Cache = AtomicJSONCache
        self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'cache.json'

    def test_corrupt_json_can_be_recovered_and_unchanged_cache_does_not_write(self):
        self.path.write_text('{invalid', encoding='utf-8')
        cache = self.Cache(self.path)
        self.assertEqual(cache.snapshot(), {})
        self.assertFalse(cache.flush())
        cache.update('movie', {'plot': 'A story'})
        self.assertTrue(cache.flush())
        before = self.path.stat().st_mtime_ns
        self.assertFalse(cache.flush())
        self.assertEqual(self.path.stat().st_mtime_ns, before)
        self.assertEqual(json.loads(self.path.read_text()), {'movie': {'plot': 'A story'}})

    def test_failed_atomic_replace_preserves_file_and_dirty_changes_for_retry(self):
        self.path.write_text('{"old": 1}', encoding='utf-8')
        cache = self.Cache(self.path)
        cache.update('new', 2)
        with patch('cache_store.os.replace', side_effect=OSError('locked')):
            self.assertFalse(cache.flush())
        self.assertEqual(json.loads(self.path.read_text()), {'old': 1})
        self.assertTrue(cache.flush())
        self.assertEqual(json.loads(self.path.read_text()), {'old': 1, 'new': 2})

    def test_transient_read_failure_does_not_overwrite_existing_keys(self):
        self.path.write_text('{"old":1}', encoding='utf-8')
        cache = self.Cache(self.path)
        cache.update('new', 2)
        original_open = Path.open
        def unreadable(path, *args, **kwargs):
            if path == self.path and args and args[0] == 'r':
                raise PermissionError('temporarily unreadable')
            return original_open(path, *args, **kwargs)
        with patch.object(Path, 'open', unreadable):
            self.assertFalse(cache.flush())
        self.assertEqual(json.loads(self.path.read_text()), {'old': 1})
        self.assertTrue(cache.flush())
        self.assertEqual(json.loads(self.path.read_text()), {'old': 1, 'new': 2})

    def test_independent_instances_merge_nested_leaves_and_preserve_deletions(self):
        self.path.write_text('{"plots":{"old":"text"},"queries":{}}', encoding='utf-8')
        first, second = self.Cache(self.path), self.Cache(self.path)
        first.replace({'plots': {'old': 'text', 'tt1': 'Bir'}, 'queries': {}})
        second.replace({'plots': {'tt2': 'Iki'}, 'queries': {'q': ['tt2']}})
        self.assertTrue(first.flush())
        self.assertTrue(second.flush())
        self.assertEqual(json.loads(self.path.read_text()), {
            'plots': {'tt1': 'Bir', 'tt2': 'Iki'}, 'queries': {'q': ['tt2']}})

    def test_processes_merge_concurrent_updates(self):
        script = '''import sys,time
from cache_store import AtomicJSONCache
c=AtomicJSONCache(sys.argv[1])
time.sleep(.08)
for n in range(8): c.update_path(('plots', sys.argv[2]+str(n)), n)
assert c.flush()
'''
        children = [subprocess.Popen([sys.executable, '-B', '-c', script, str(self.path), str(n)],
                                     cwd=Path(__file__).resolve().parents[1]) for n in range(4)]
        for child in children:
            self.assertEqual(child.wait(timeout=10), 0)
        stored = json.loads(self.path.read_text())['plots']
        self.assertEqual(len(stored), 32)
        self.assertEqual(stored['37'], 7)


if __name__ == '__main__':
    unittest.main()
