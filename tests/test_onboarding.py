import io
import json
from pathlib import Path
import socket
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from ai4ai import onboarding as ob


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'configs').mkdir()
        self.example = {'training_python': 'python3', 'custom': {'keep': True},
                        'models': {'qwen3-0.6b': {'path': 'missing'}},
                        'teachers': {'qwen3-4b': {'path': 'missing-teacher'}}}
        (self.root / 'configs/platform.example.json').write_text(json.dumps(self.example))

    def test_platform_mapping_and_unsupported_platform(self):
        self.assertEqual(ob.node_platform('Linux', 'aarch64'), 'linux-arm64')
        self.assertEqual(ob.node_platform('Darwin', 'x86_64'), 'darwin-x64')
        with self.assertRaises(ValueError):
            ob.node_platform('Windows', 'amd64')

    def test_existing_config_is_preserved_byte_for_byte(self):
        path = self.root / 'configs/local.json'
        raw = json.dumps(self.example, indent=4) + '\n'
        path.write_text(raw)
        with patch.object(ob, 'discover_training_python', side_effect=AssertionError('must preserve')):
            self.assertFalse(ob.update_config(self.root))
        self.assertEqual(path.read_text(), raw)
        self.assertFalse((self.root / 'runtime').exists())

    def test_registration_preserves_fields_and_backs_up_original(self):
        path = self.root / 'configs/local.json'
        path.write_text(json.dumps(self.example))
        model = self.root / 'assets/student'
        model.mkdir(parents=True)
        (model / 'config.json').write_text('{}')
        raw = path.read_bytes()
        self.assertTrue(ob.update_config(self.root, training_python=sys.executable, model_path='assets/student'))
        config = json.loads(path.read_text())
        self.assertEqual(config['custom'], self.example['custom'])
        self.assertEqual(config['models']['qwen3-0.6b']['path'], 'assets/student')
        backup, = list((self.root / 'runtime/config-backups').glob('*.json'))
        self.assertEqual(backup.read_bytes(), raw)
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_failed_registration_does_not_touch_config(self):
        path = self.root / 'configs/local.json'
        raw = json.dumps(self.example)
        path.write_text(raw)
        with self.assertRaises(ValueError):
            ob.update_config(self.root, model_path='missing')
        self.assertEqual(path.read_text(), raw)
        self.assertFalse((self.root / 'runtime').exists())

    def test_doctor_is_read_only_and_does_not_import_training_stack(self):
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob('*'))
        result = ob.doctor(self.root)
        self.assertFalse(result['ui_configured'])
        self.assertEqual(set(result['training_packages']), set(ob.PACKAGES))
        self.assertEqual(before, sorted(str(p.relative_to(self.root)) for p in self.root.rglob('*')))
        self.assertIn('actual training', result['scope'])

    def test_no_download_fails_without_installing(self):
        with patch.object(ob, 'node_version', return_value=(0, 0, 0)), patch.object(ob, 'download_node') as download:
            with self.assertRaisesRegex(ValueError, 'no-download'):
                ob.ensure_node(self.root, allow_download=False)
            download.assert_not_called()
        self.assertFalse((self.root / 'runtime').exists())

    def test_occupied_port_is_left_running(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            port = listener.getsockname()[1]
            with self.assertRaisesRegex(ValueError, str(port)):
                ob.require_free_ports([port])
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                pass

    def archive(self, name, link=None):
        archive = self.root / 'node.tar.gz'
        with tarfile.open(archive, 'w:gz') as out:
            info = tarfile.TarInfo(name)
            if link:
                info.type = tarfile.SYMTYPE
                info.linkname = link
                out.addfile(info)
            else:
                info.size = 4
                out.addfile(info, io.BytesIO(b'node'))
        return archive

    def test_extract_safe_node_file(self):
        archive = self.archive('node-test/bin/node')
        ob.extract_node(archive, self.root / 'unpack', 'node-test')
        self.assertEqual((self.root / 'unpack/node-test/bin/node').read_bytes(), b'node')

    def test_extract_rejects_traversal_and_external_links(self):
        for name, link in [('node-test/../../escape', None), ('other/bin/node', None),
                           ('node-test/bin/npm', '../../../escape')]:
            with self.subTest(name=name, link=link):
                archive = self.archive(name, link)
                with self.assertRaises(ValueError):
                    ob.extract_node(archive, self.root / 'unpack', 'node-test')
        self.assertFalse((self.root / 'escape').exists())

    def test_setup_reuses_locked_install_and_existing_profile(self):
        import hashlib
        for name in ['package.json', 'package-lock.json']:
            (self.root / name).write_text('{}')
        (self.root / 'runtime').mkdir()
        stamp = hashlib.sha256(b'{}{}').hexdigest()
        (self.root / 'runtime/harness-install.sha256').write_text(stamp)
        for name in ['harness-runtime/node_modules/@deepseek-ai/dsh/lib/bin.js',
                     'harness-home/profiles/web/cordis.patch.yml', '.venv/bin/python']:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('original')
        node = self.root / 'node/bin/node'
        npm = node.parent / 'npm'
        with patch.object(ob, 'ensure_node', return_value=(node, npm)), \
             patch.object(ob, 'ensure_npm', return_value=npm), \
             patch.object(ob.subprocess, 'run', return_value=type('Result', (), {'returncode': 0})()), \
             patch.object(ob, 'update_config', return_value=False), \
             patch.object(ob, 'checked_run') as run:
            env = ob.setup(self.root, allow_download=False, emit=lambda _: None)
        self.assertEqual(run.call_count, 1)
        self.assertIn('configure-harness.py', str(run.call_args.args[0][-1]))
        self.assertEqual(env['DSH_HOME'], str((self.root / 'harness-home').resolve()))
        self.assertEqual((self.root / 'harness-home/profiles/web/cordis.patch.yml').read_text(), 'original')

    def test_new_profile_is_initialized_without_starting_service(self):
        node = self.root / 'node/bin/node'
        npm = node.parent / 'npm'
        for name in ['package.json', 'package-lock.json']:
            (self.root / name).write_text('{}')
        (self.root / '.venv/bin').mkdir(parents=True)
        (self.root / '.venv/bin/python').touch()
        calls = []
        def run(argv, *_args, **_kwargs):
            calls.append([str(x) for x in argv])
            if '--dump-default-config' in argv:
                profile = self.root / 'harness-home/profiles/web/cordis.patch.yml'
                profile.parent.mkdir(parents=True)
                profile.write_text('[]')
        with patch.object(ob, 'ensure_node', return_value=(node, npm)), \
             patch.object(ob, 'ensure_npm', return_value=npm), \
             patch.object(ob.subprocess, 'run', return_value=type('Result', (), {'returncode': 0})()), \
             patch.object(ob, 'update_config'), patch.object(ob, 'checked_run', side_effect=run):
            ob.setup(self.root, emit=lambda _: None)
        init = next(call for call in calls if '--dump-default-config' in call)
        self.assertEqual(init[-3:], ['--profile', 'web', '--dump-default-config'])
        self.assertFalse(any('serve' in call for call in calls))
        self.assertTrue((self.root / 'runtime/harness-install.sha256').is_file())

    def test_service_start_failure_cleans_up_only_its_own_child(self):
        import importlib.util
        import signal
        from unittest.mock import Mock
        spec = importlib.util.spec_from_file_location('xinghe_quickstart', Path(__file__).resolve().parents[1] / 'scripts/quickstart.py')
        entry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(entry)
        child = Mock(pid=12345)
        child.poll.return_value = None
        with patch.object(entry, 'require_free_ports'), \
             patch.object(entry.time, 'sleep'), \
             patch.object(entry.signal, 'signal', return_value=signal.SIG_DFL) as handler, \
             patch.object(entry.subprocess, 'Popen', side_effect=[child, OSError('cannot start Web')]), \
             patch.object(entry.os, 'killpg') as kill, patch('builtins.print'):
            with self.assertRaises(OSError):
                entry.serve(self.root, {}, 3080)
        kill.assert_called_once_with(12345, signal.SIGINT)
        child.wait.assert_called_once_with(timeout=40)
        self.assertEqual(handler.call_count, 4)


if __name__ == '__main__':
    unittest.main()
