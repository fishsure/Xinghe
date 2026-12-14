"""Ensure public archives never absorb local state and remain reproducible."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location('release', Path(__file__).resolve().parents[1]/'scripts/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTests(unittest.TestCase):
    def tree(self, root):
        for name in ['README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'SECURITY.md', 'package-lock.json']:
            (root/name).write_text('fixture\n')
        (root/'package.json').write_text(json.dumps({'version': '0.9.0-rc.1'}))
        (root/'ai4ai').mkdir()
        (root/'ai4ai/example.py').write_text('value = 1\n')

    def test_runtime_config_and_models_never_enter_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.tree(root)
            for name in ['state/control-token', 'harness-home/credentials.json', 'runs/private/model.safetensors', 'configs/local.json', '.env']:
                p = root/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('private')
            archives = release.build(root, root/'dist')
            with zipfile.ZipFile(archives[0]) as archive:
                names = archive.namelist()
                self.assertFalse(any(any(s in n for s in ['control-token', 'credentials', 'safetensors', 'local.json', '.env']) for n in names))
                manifest = json.loads(archive.read('AI4AI-0.9.0-rc.1/SOURCE_MANIFEST.json'))
                self.assertIn('ai4ai/example.py', manifest['files'])
            original = [p.read_bytes() for p in archives]
            self.assertEqual(original, [p.read_bytes() for p in release.build(root, root/'dist')])

    def test_leaked_key_path_and_symlink_block_release_without_echoing_secret(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.tree(root)
            secret = 'sk-' + 'Z'*30
            (root/'ai4ai/leak.py').write_text('key = '+repr(secret)+'\npath = '+repr('/root/'+'private/model')+'\n')
            errors = release.audit(root)[1]
            self.assertTrue(any('API credential' in e for e in errors))
            self.assertTrue(any('host user path' in e for e in errors))
            self.assertFalse(any(secret in e for e in errors))
            (root/'ai4ai/link.py').symlink_to(root/'README.md')
            self.assertTrue(any('symlinks' in e for e in release.audit(root)[1]))
            with self.assertRaises(ValueError): release.build(root)
