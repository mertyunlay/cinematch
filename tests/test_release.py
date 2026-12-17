import importlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((ROOT/'scripts'/'prepare_release.py').exists(),'release preparation script is missing')
        self.module=importlib.import_module('scripts.prepare_release')
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'tests');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for filename in ('README.md','LICENSE','THIRD_PARTY_NOTICES.md','requirements.lock','.gitignore','.env.example','main.py'):
            (self.root/filename).write_text('# original source\n',encoding='utf8')
    def write(self,name,value):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(value,encoding='utf8');return path
    def test_archive_contains_source_and_ci_but_no_private_assets(self):
        self.write('static/js/app.js','console.log("ok");')
        self.write('.github/workflows/tests.yml','name: tests')
        for filename in ('.env','.env.local','dataset/ratings.csv','cache/sbert_embeddings.npy','tests/__pycache__/x.pyc','tests/performance-results.json','tests/tmp-private/x.py','unrelated-secret.txt'):
            self.write(filename,'private')
        archive=self.root/'release.zip'
        self.module.create_archive(self.root,archive)
        with zipfile.ZipFile(archive) as packed:
            names=set(packed.namelist())
            self.assertIn('cinematch/main.py',names)
            self.assertIn('cinematch/.github/workflows/tests.yml',names)
            self.assertIn('cinematch/.env.example',names)
            self.assertFalse(any(name.endswith(('.csv','.npy','.pyc')) or '/tmp-private/' in name for name in names))
            self.assertNotIn('cinematch/.env',names)
            self.assertNotIn('cinematch/unrelated-secret.txt',names)
    def test_literal_credentials_and_personal_paths_stop_archive_creation(self):
        bad=self.write('unsafe.py',"OMDB_API_KEY = 'real-looking-key'\n")
        destination=self.root/'unsafe.zip'
        with self.assertRaisesRegex(ValueError,'secret|credential'):
            self.module.create_archive(self.root,destination)
        self.assertFalse(destination.exists())
        bad.write_text('TRAINING_PATH = '+repr('C:'+chr(92)+'Users'+chr(92)+'Someone'+chr(92)+'model')+'\n',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'personal|machine'):
            self.module.create_archive(self.root,destination)
    def notebook(self,source):
        return json.dumps({'nbformat':4,'nbformat_minor':5,'metadata':{},'cells':[{'cell_type':'code','execution_count':1,'metadata':{},'source':[source],'outputs':[{'output_type':'stream','text':'result'}]}]})
    def test_research_notebooks_keep_outputs_and_local_paths(self):
        # Research notebooks are published exactly as they were run.
        self.write('notebooks/example.ipynb',self.notebook('BASE_PATH = r"C:'+chr(92)+'Users'+chr(92)+'Someone'+chr(92)+'data"'))
        self.assertEqual(self.module.validate_release(self.root),[])
    def test_notebook_secrets_still_block(self):
        self.write('notebooks/example.ipynb',self.notebook("OMDB_API_KEY = 'real-looking-key'"))
        self.assertTrue(any('secret' in item.lower() for item in self.module.validate_release(self.root)))
    def test_internal_planning_notes_stay_out_of_release(self):
        # docs/internal/ is git-ignored local planning space.
        self.write('docs/internal/plans/plan.md','Notes from C:'+chr(92)+'Users'+chr(92)+'Someone'+chr(92)+'x\n')
        self.write('docs/GUIDE.md','# Guide\n')
        names=[path.relative_to(self.root).as_posix() for path in self.module.release_files(self.root)]
        self.assertIn('docs/GUIDE.md',names)
        self.assertNotIn('docs/internal/plans/plan.md',names)
        self.assertEqual(self.module.validate_release(self.root),[])
    def test_readme_screenshots_ship_in_release(self):
        (self.root/'docs'/'images').mkdir(parents=True)
        (self.root/'docs'/'images'/'home-en.jpg').write_bytes(b'\xff\xd8\xff\xe0jpeg')
        names=[path.relative_to(self.root).as_posix() for path in self.module.release_files(self.root)]
        self.assertIn('docs/images/home-en.jpg',names)
        self.assertEqual(self.module.validate_release(self.root),[])
    def test_archive_includes_turkish_readme(self):
        self.write('README.tr.md','# Türkçe\n')
        archive=self.root/'release.zip'
        self.module.create_archive(self.root,archive)
        with zipfile.ZipFile(archive) as packed:
            self.assertIn('cinematch/README.tr.md',packed.namelist())
if __name__=='__main__':unittest.main()
