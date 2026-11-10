"""Offline checks for SCL control accounting and the active-batch guard."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('_compile_v1_tia_qualify', Path(__file__).with_name('qualify.py'))
qualify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qualify)


class QualificationTests(unittest.TestCase):
    def test_guard_blocks_tia_without_modifying_records_and_can_exclude_itself(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batch = root / 'evaluation/batches/active'
            path = batch / 'manifest.json'
            qualify.write_json(path, dict(status='running', platform='tia-portal', pid=123))
            before = path.read_bytes()
            with self.assertRaisesRegex(RuntimeError, 'after it finishes'):
                qualify.assert_tia_idle(root)
            self.assertEqual(path.read_bytes(), before)
            qualify.assert_tia_idle(root, exclude=batch)

    def test_guard_recognizes_native_paths_and_ignores_completed_tia_and_running_codesys(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batches = root / 'evaluation/batches'
            qualify.write_json(batches / 'codesys-initial/manifest.json', dict(status='running', platform='codesys'))
            qualify.write_json(batches / 'tia-complete/manifest.json', dict(status='completed', platform='tia-portal'))
            qualify.assert_tia_idle(root)
            qualify.write_json(batches / 'opaque/manifest.json', dict(status='running', jobs=[
                dict(source='evaluation/results/model/tia-portal/generation')]))
            with self.assertRaises(RuntimeError):
                qualify.assert_tia_idle(root)

    def test_guard_rejects_unreadable_or_conflicting_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'evaluation/batches/tia-stale/manifest.json'
            qualify.write_json(path, dict(status='completed', platform='tia-portal'))
            qualify.write_json(path.with_name('status.json'), dict(status='running'))
            with self.assertRaises(RuntimeError):
                qualify.assert_tia_idle(root)
            path.write_text('{', encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'Cannot establish idle TIA state'):
                qualify.assert_tia_idle(root)

    def test_blocked_qualification_creates_no_results_or_native_calls(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / 'controls'
            with patch.object(qualify, 'assert_tia_idle', side_effect=RuntimeError('Active batch')), \
                    patch.object(qualify, 'compile_solution') as compiler:
                with self.assertRaisesRegex(RuntimeError, 'Active batch'):
                    qualify.qualify('unused.json', output)
            compiler.assert_not_called()
            self.assertFalse(output.exists())

    def test_all_controls_required_and_infrastructure_failure_cannot_pass(self):
        for stop in (False, True):
            with self.subTest(stop=stop), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                config = dict(platform='tia', tia_template='template.ap21')
                qualify.write_json(root / 'config.json', config)
                (root / 'template.ap21').write_bytes(b'template')
                controls = qualify.fixtures()
                calls = []
                def compile_solution(path, output, config):
                    expected = controls[len(calls)][2]
                    calls.append(path)
                    result = dict(status='infrastructure_error' if stop else expected)
                    qualify.write_json(output / 'result.json', result)
                    return result
                with patch.object(qualify, 'ROOT', root), \
                        patch.object(qualify, 'assert_tia_idle'), \
                        patch.object(qualify, 'compile_solution', side_effect=compile_solution):
                    if stop:
                        with self.assertRaisesRegex(RuntimeError, 'SCL qualification failed'):
                            qualify.qualify('config.json', Path('controls'))
                    else:
                        qualify.qualify('config.json', Path('controls'))
                record = qualify.read_json(root / 'controls/qualification.json')
                self.assertEqual(record['status'], 'fail' if stop else 'pass')
                self.assertEqual(len(calls), 1 if stop else 7)
                self.assertEqual(record['template_sha256'], qualify.sha256(root / 'template.ap21'))
                self.assertTrue(all('result_sha256' in row for row in record['outcomes'].values()))

    def test_native_exception_finalizes_failed_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            qualify.write_json(root / 'config.json', dict(platform='tia', tia_template='template.ap21'))
            (root / 'template.ap21').write_bytes(b'template')
            with patch.object(qualify, 'ROOT', root), patch.object(qualify, 'assert_tia_idle'), \
                    patch.object(qualify, 'compile_solution', side_effect=OSError('Native probe unavailable')):
                with self.assertRaises(OSError):
                    qualify.qualify('config.json', Path('controls'))
            record = qualify.read_json(root / 'controls/qualification.json')
            self.assertEqual(record['status'], 'fail')
            self.assertIn('finished_at', record)


if __name__ == '__main__':
    unittest.main()
