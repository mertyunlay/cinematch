import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd


SOURCE = Path(__file__).resolve().parents[1] / "preprocessing.py"


def load_preprocessing():
    spec = importlib.util.spec_from_file_location("preprocessing_under_test", SOURCE)
    module = importlib.util.module_from_spec(spec)
    # Import must never access the real dataset, even before this regression is fixed.
    with patch.object(pd, "read_csv", side_effect=AssertionError("import read a dataset")):
        spec.loader.exec_module(module)
    return module


def write_raw_fixture(folder):
    movies = [
        {"id": "20", "title": "First", "original_title": "First", "original_language": "en",
         "overview": None, "genres": json.dumps([{"name": "Drama", "selected": True}]),
         "production_companies": json.dumps([{"name": "Small Studio"}]),
         "release_date": "2001-02-03", "runtime": "100", "budget": "bad",
         "revenue": "200", "popularity": "bad", "vote_average": "bad", "vote_count": "bad"},
        {"id": "10", "title": "Second", "original_title": None, "original_language": None,
         "overview": "A story", "genres": "[{'name': 'Comedy'}]", "production_companies": None,
         "release_date": "1999-12-31", "runtime": None, "budget": "400",
         "revenue": "bad", "popularity": "3.5", "vote_average": "8.2", "vote_count": "25"},
    ]
    movies += [dict(movies[0], title="Later duplicate", runtime="120"),
               dict(movies[0], id="invalid", title="Invalid ID"),
               dict(movies[0], id="30", title="Invalid date", release_date="not-a-date"),
               dict(movies[0], id="40", title=None)]
    pd.DataFrame(movies).to_csv(folder / "movies_metadata.csv", index=False)
    pd.DataFrame([
        {"id": 20, "cast": json.dumps([{"name": "First Actor"}, {"name": "Second Actor"}]),
         "crew": json.dumps([{"job": "Writer", "name": "Writer"}, {"job": "Director", "name": "First Director"}])},
        {"id": 20, "cast": "[{'name': 'Duplicate Actor'}]", "crew": "[]"},
    ]).to_csv(folder / "credits.csv", index=False)
    pd.DataFrame([
        {"id": 20, "keywords": "[{'name': 'friendship'}]"},
        {"id": 20, "keywords": "[{'name': 'wrong duplicate'}]"},
    ]).to_csv(folder / "keywords.csv", index=False)
    pd.DataFrame([
        {"movieId": 2, "tmdbId": 20}, {"movieId": 999, "tmdbId": 20},
        {"movieId": 1, "tmdbId": 10}, {"movieId": 3, "tmdbId": None},
    ]).to_csv(folder / "links.csv", index=False)


class PreprocessingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=SOURCE.parent / "tests")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def test_import_does_not_read_or_write_dataset(self):
        with patch.object(pd.DataFrame, "to_csv", side_effect=AssertionError("import wrote a dataset")):
            load_preprocessing()

    def test_preprocess_cleans_merges_and_preserves_first_catalog_order(self):
        module = load_preprocessing()
        write_raw_fixture(self.folder)
        result = module.preprocess(self.folder)
        self.assertEqual(result.columns.tolist(), [
            "id", "movieId", "title", "original_title", "original_language",
            "overview", "genres", "keywords", "cast", "director", "production_companies",
            "release_date", "runtime", "budget", "revenue", "popularity", "vote_average", "vote_count",
        ])
        self.assertEqual(result["id"].tolist(), [20, 10])
        self.assertEqual(result["title"].tolist(), ["First", "Second"])
        self.assertEqual(result["movieId"].tolist(), [2, 1])
        self.assertEqual(result["cast"].tolist(), ["First Actor, Second Actor", ""])
        self.assertEqual(result["director"].tolist(), ["First Director", ""])
        self.assertEqual(result["keywords"].tolist(), ["friendship", ""])
        self.assertEqual(result["genres"].tolist(), ["Drama", "Comedy"])
        self.assertEqual(result["production_companies"].tolist(), ["Small Studio", ""])
        self.assertEqual(result["overview"].tolist(), ["", "A story"])
        self.assertEqual(result["budget"].tolist(), [0, 400])
        self.assertEqual(result["revenue"].tolist(), [200, 0])
        self.assertEqual(result["popularity"].tolist(), [0.0, 3.5])
        self.assertEqual(result["vote_count"].tolist(), [0, 25])
        self.assertEqual(result["vote_average"].tolist(), [0.0, 8.2])
        self.assertEqual(result["runtime"].tolist(), [100.0, 100.0])
        self.assertEqual(result["release_date"].dt.strftime("%Y-%m-%d").tolist(), ["2001-02-03", "1999-12-31"])
        self.assertTrue(pd.isna(result.iloc[1]["original_title"]))
        written = pd.read_csv(self.folder / "cleaned_movies.csv", keep_default_na=False)
        self.assertEqual(written["id"].tolist(), [20, 10])
        self.assertEqual(written["release_date"].tolist(), ["2001-02-03", "1999-12-31"])

    def test_preprocess_reports_all_missing_required_files_before_writing(self):
        module = load_preprocessing()
        with self.assertRaises(FileNotFoundError) as caught:
            module.preprocess(self.folder)
        for name in ["movies_metadata.csv", "credits.csv", "keywords.csv", "links.csv"]:
            self.assertIn(name, str(caught.exception))
        self.assertFalse((self.folder / "cleaned_movies.csv").exists())

    def test_cli_accepts_data_dir_and_output_from_another_working_directory(self):
        load_preprocessing()
        data = self.folder / "raw"
        data.mkdir()
        write_raw_fixture(data)
        output = self.folder / "custom.csv"
        completed = subprocess.run(
            [sys.executable, "-B", str(SOURCE), "--data-dir", str(data), "--output", str(output)],
            cwd=self.folder, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(pd.read_csv(output)["id"].tolist(), [20, 10])
        self.assertFalse((data / "cleaned_movies.csv").exists())

    def test_main_uses_environment_data_directory(self):
        module = load_preprocessing()
        write_raw_fixture(self.folder)
        with patch.dict(os.environ, {"CINEMATCH_DATA_DIR": str(self.folder)}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main([]), 0)
        self.assertEqual(pd.read_csv(self.folder / "cleaned_movies.csv")["id"].tolist(), [20, 10])

    def test_cli_default_data_directory_is_beside_script_from_another_cwd(self):
        load_preprocessing()
        project = self.folder / "project"
        data = project / "dataset"
        data.mkdir(parents=True)
        write_raw_fixture(data)
        script = project / "preprocessing.py"
        script.write_bytes(SOURCE.read_bytes())
        environment = dict(os.environ)
        environment.pop("CINEMATCH_DATA_DIR", None)
        completed = subprocess.run(
            [sys.executable, "-B", str(script)], cwd=self.folder, env=environment,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(pd.read_csv(data / "cleaned_movies.csv")["id"].tolist(), [20, 10])

    def test_cli_missing_input_returns_readable_error_without_traceback(self):
        load_preprocessing()
        completed = subprocess.run(
            [sys.executable, "-B", str(SOURCE), "--data-dir", str(self.folder)],
            cwd=self.folder, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("movies_metadata.csv", completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)


if __name__ == "__main__":
    unittest.main()
