"""Check platform routing and failure isolation in the ordered queue."""
import json
import builtins
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import batch
import layout


class BatchTests(unittest.TestCase):
    def test_tia_runs_all_generation_before_partial_functional_evaluation(self):
        original = batch.ROOT
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def write(name, data):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data), encoding='utf-8')
            # Use real configuration and source fingerprints, with no native calls.
            import shutil
            for name in ['evaluation/batch.py', 'evaluation/run.py', 'evaluation/functional.py',
                         'evaluation/functional_cases.py', 'evaluation/report.py',
                         'datasets/EXECUTION_CONTRACT.md', 'datasets/FORMAL_SPECIFICATIONS.md',
                         'datasets/curation/additional_cases.py', 'datasets/curation/formal_errata.py',
                         'evaluation/tia/adapter.py', 'evaluation/tia/Bridge.cs',
                         'evaluation/tia/functional.py', 'evaluation/tia/StandardBridge.cs',
                         'evaluation/tia/harness.py', 'evaluation/tia/snapshot.py']:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original / name, target)
            template = root / 'template.ap21'
            template.write_bytes(b'template')
            bridge = root / 'bridge.exe'
            bridge.write_bytes(b'qualified bridge')
            credentials = root / 'credentials.dpapi'
            credentials.write_bytes(b'private fixture')
            for name in batch.CONFIGS:
                name = name.replace('config.codesys.', 'config.tia-portal.')
                config = batch.read_json(original / name)
                config.update(collections=['fixture'], tia_template='template.ap21')
                write(name, config)
            write('datasets/fixture/tasks.json', [{'id': 'CP-001'}])
            write('compiler/qualification.json', dict(status='pass', template_sha256=batch.sha256(template)))
            write('functional/qualification.json', dict(status='pass', bridge_sha256=batch.sha256(bridge),
                  bridge_source_sha256=batch.sha256(root / 'evaluation/tia/StandardBridge.cs')))
            calls = []
            def stage(folder, job, kind, arguments):
                calls.append((job['id'], kind, arguments))
                failed = kind == 'generation' and job['id'] == 'hidden-deepseek-v4-pro'
                if kind == 'generation':
                    write(job['source'] + '/manifest.json', dict(status='failed' if failed else 'completed'))
                return dict(status='failed' if failed else 'completed', exit_code=1 if failed else 0)
            with patch.object(batch, 'ROOT', root), patch.object(layout, 'ROOT', root), patch.object(batch, 'run_stage', stage):
                folder = batch.prepare('tia-queue', 'compiler', 'functional', platform='tia-portal',
                                       bridge=bridge, credentials_file=credentials)
                manifest = batch.read_json(folder / 'manifest.json')
                self.assertEqual([j['id'] for j in manifest['jobs']], [
                    'hidden-gpt-6.1-sol', 'hidden-deepseek-v4-pro', 'hidden-kimi-k3.1-pro',
                    'visible-gpt-6.1-sol', 'visible-deepseek-v4-pro', 'visible-kimi-k3.1-pro'])
                self.assertTrue(all('/tia-portal/' in j['source'] for j in manifest['jobs']))
                batch.run_batch(folder)
                self.assertEqual([kind for _, kind, _ in calls[:6]], ['generation'] * 6)
                functional = [args for _, kind, args in calls if kind == 'functional']
                self.assertEqual(len(functional), 6)
                self.assertTrue(all('evaluation/tia/functional.py' in args[2].replace('\\', '/') for args in functional))
                self.assertTrue(all('--allow-partial' in args and '--qualification' in args for args in functional))
                self.assertTrue(all('--keep-going' in args for args in functional))
                self.assertEqual(batch.read_json(folder / 'manifest.json')['status'], 'completed_with_errors')

    def test_codesys_main_does_not_import_tia(self):
        original_import = builtins.__import__
        def import_without_tia(name, *args, **kwargs):
            if name == 'tia' or name.startswith('tia.'):
                raise AssertionError('CODESYS main imported TIA')
            return original_import(name, *args, **kwargs)
        for manifest in ({'platform': 'codesys'}, {}):
            with self.subTest(manifest=manifest), patch.object(batch, 'read_json', return_value=manifest), \
                    patch.object(batch, 'run_batch') as run, \
                    patch('sys.argv', ['batch.py', '--batch', 'fixture']), \
                    patch('builtins.__import__', side_effect=import_without_tia):
                batch.main()
            run.assert_called_once_with(Path('fixture'))

    def test_codesys_functional_arguments_remain_platform_specific(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / 'batch'
            folder.mkdir()
            (root / 'template.project').write_bytes(b'Fixture')
            batch.write_json(root / 'config.json', dict(codesys_template='template.project'))
            job = dict(id='codesys', config='config.json', config_sha256=batch.sha256(root / 'config.json'),
                       source='generation', functional='functional', run_id='generation')
            batch.write_json(folder / 'manifest.json', dict(status='prepared', platform='codesys',
                             files={}, qualifications={}, jobs=[job], task_filter=None))
            calls = []
            def stage(folder, job, kind, arguments):
                if kind == 'generation':
                    batch.write_json(root / 'generation/manifest.json', dict(status='completed'))
                if kind == 'functional':
                    calls.append(arguments)
                return dict(status='completed', exit_code=0)
            with patch.object(batch, 'ROOT', root), patch.object(batch, 'run_stage', side_effect=stage), \
                    patch.object(batch, 'summarize_batch'):
                batch.run_batch(folder)
            self.assertEqual(len(calls), 1)
            self.assertNotIn('--keep-going', calls[0])
            self.assertTrue(calls[0][2].replace('\\', '/').endswith('evaluation/functional.py'))


if __name__ == '__main__':
    unittest.main()
