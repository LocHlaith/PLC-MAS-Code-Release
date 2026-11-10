"""Exercise archival resume and failure isolation using synthetic native results."""
from argparse import Namespace
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from run import read_json, sha256, write_json
from tia import functional as native
from tia import functional_report


class FunctionalResumeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'repo'
        self.root.mkdir()
        self.source = self.root / 'evaluation/results/model/tia-portal/generation'
        self.output = self.source.with_name('functional')
        self.output.mkdir(parents=True)
        self.archive = self.root.parent / 'log/original/functional'
        self.ids = ['A', 'B', 'C', 'D', 'E', 'F']
        self.names = ['evaluation/functional.py', 'evaluation/functional_cases.py', 'evaluation/tia/adapter.py',
                      'evaluation/tia/harness.py', 'evaluation/tia/snapshot.py', 'evaluation/tia/functional.py',
                      'evaluation/tia/StandardBridge.cs', 'evaluation/run.py', 'datasets/curation/additional_cases.py',
                      'datasets/curation/formal_errata.py', 'evaluation/tia/resume.py']
        files = {}
        for name in self.names:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(native.ROOT / name, target)
            if name != 'evaluation/tia/resume.py':
                old = self.output / 'sources' / name
                old.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(target, old)
                if name == 'evaluation/tia/harness.py':
                    old.write_text('# Original synthetic host version', encoding='utf-8')
                files[name] = sha256(old)
        self.bridge = self.root.parent / 'log/Bridge.exe'
        self.bridge.parent.mkdir(parents=True)
        self.bridge.write_bytes(b'Unit fixture; never executed')
        self.credentials = self.bridge.with_name('credentials.dpapi')
        self.credentials.write_bytes(b'Unit private credential fixture')
        self.qualification = self.root / 'evaluation/qualification/functional/qualification.json'
        qualification = dict(status='pass', bridge_sha256=sha256(self.bridge),
                             bridge_source_sha256=sha256(self.root / 'evaluation/tia/StandardBridge.cs'))
        write_json(self.qualification, dict(qualification, edition='current'))
        write_json(self.output / 'qualification.json', dict(qualification, edition='original'))
        config = dict(platform='tia', collections=['fixture'], compiler_timeout_seconds=1,
                      tia_api_directory='not-used', tia_template='not-used.ap21')
        write_json(self.root / 'datasets/fixture/tasks.json', [dict(id=task_id) for task_id in self.ids])
        write_json(self.source / 'manifest.json', dict(status='completed', task_ids=self.ids, config=config))
        for task_id in self.ids:
            candidate = self.source / task_id / 'attempt-00/solution.json'
            attempts = []
            if task_id != 'C':
                write_json(candidate, dict(fixture=task_id, executable=False))
                attempts = [dict(attempt=0, compile=dict(status='pass', solution_sha256=sha256(candidate)))]
            write_json(self.source / task_id / 'result.json', dict(collection='fixture', difficulty='easy',
                       tests=[dict(id='T01')], attempts=attempts))
            if task_id != 'D':
                status = {'A': 'completed', 'B': 'completed', 'C': 'no_compiled_candidate',
                          'E': 'harness_compile_error', 'F': 'infrastructure_error'}[task_id]
                result = dict(status=status, checks=[], cases=[dict(id='T01', status=(
                    'pass' if task_id == 'A' else 'fail' if task_id == 'B' else 'not_assessed'))])
                if task_id != 'C':
                    result['solution_sha256'] = sha256(candidate)
                write_json(self.output / task_id / 'result.json', result)
        write_json(self.output / 'manifest.json', dict(status='interrupted', started_at='original-start',
                   source_run=self.source.relative_to(self.root).as_posix(), task_ids=self.ids, config=config,
                   generation_manifest_sha256=sha256(self.source / 'manifest.json'), contract_profile='current',
                   bridge_sha256=sha256(self.bridge), qualification_sha256=sha256(self.output / 'qualification.json'),
                   files=files))
        (self.output / 'report.md').write_text('Old report fixture', encoding='utf-8')
        write_json(self.output / 'tasks.json', [dict(fixture='Old export')])
        self.original = {p.relative_to(self.output).as_posix(): p.read_bytes()
                         for p in self.output.rglob('*') if p.is_file()}
        self.args = Namespace(run=self.source, output=self.output, bridge=self.bridge,
                              credentials_file=self.credentials, qualification=self.qualification,
                              tasks=None, allow_partial=False, contract_profile='current', role='evaluation',
                              resume=True, archive=self.archive, keep_going=True)

    def run_resume(self, *, all_pass=False, native_exception=False):
        seen = []
        def build(task_id, solution, **kwargs):
            seen.append(task_id)
            if task_id == 'E' and not all_pass:
                raise ValueError('Synthetic host generation failure')
            return dict(case_ids=['T01'])
        def execute(task_id, candidate, output, *args, **kwargs):
            if native_exception and task_id == 'D':
                output.mkdir(parents=True)
                (output / 'test.scl').write_text('// Native preparation fixture', encoding='utf-8')
                write_json(output / 'plan.json', dict(source_sha256=sha256(output / 'test.scl')))
                write_json(output / 'request.json', dict(fixture='Native request before spawn'))
                raise OSError('Synthetic native startup failure')
            result = dict(status='infrastructure_error' if task_id == 'F' and not all_pass else 'completed',
                          solution_sha256=sha256(candidate), checks=[],
                          cases=[dict(id='T01', status='not_assessed' if task_id == 'F' and not all_pass else 'pass')])
            write_json(output / 'result.json', result)
            return result
        with patch.object(native, 'ROOT', self.root), patch.object(native, 'build_host', side_effect=build), \
                patch.object(native, 'execute_suite', side_effect=execute), \
                patch.object(functional_report, 'audit') as original_audit:
            native.run(self.args)
        original_audit.assert_called_once_with(self.output)
        return seen

    def test_resume_preserves_failed_cases_and_original_archive_and_binds_each_source(self):
        self.assertEqual(self.run_resume(), ['D', 'E', 'F'])
        self.assertEqual({p.relative_to(self.archive).as_posix(): p.read_bytes()
                          for p in self.archive.rglob('*') if p.is_file()}, self.original)
        for task_id in ('A', 'B', 'C'):
            self.assertEqual((self.output / task_id / 'result.json').read_bytes(), self.original[task_id + '/result.json'])
        self.assertFalse((self.output / 'report.md').exists())
        self.assertFalse((self.output / 'tasks.json').exists())
        manifest = read_json(self.output / 'manifest.json')
        self.assertEqual(manifest['status'], 'completed')
        self.assertEqual(set(manifest['task_sources']), set(self.ids))
        self.assertEqual(set(manifest['task_qualifications']), set(self.ids))
        name = 'evaluation/tia/harness.py'
        self.assertNotEqual(manifest['task_sources']['A'][name]['sha256'], manifest['task_sources']['D'][name]['sha256'])
        self.assertNotEqual(manifest['task_qualifications']['A']['sha256'], manifest['task_qualifications']['D']['sha256'])
        for entries in manifest['task_sources'].values():
            for entry in entries.values():
                path = self.root / entry['snapshot']
                self.assertTrue(path.resolve().is_relative_to(self.output.resolve()))
                self.assertEqual(sha256(path), entry['sha256'])
        summary = read_json(self.output / 'summary.json')
        self.assertEqual((summary['planned_tasks'], summary['completed_tasks'], summary['tests_assessed']), (6, 6, 3))
        self.assertEqual(summary['status'], 'completed')
        self.assertEqual(read_json(self.output / 'E/result.json')['phase'], 'host_generation')
        self.assertFalse((self.output / 'E/plan.json').exists())

    def test_default_stop_and_keep_going_have_distinct_coverage(self):
        self.args.keep_going = False
        self.assertEqual(self.run_resume(), ['D', 'E'])
        self.assertEqual(read_json(self.output / 'manifest.json')['status'], 'interrupted')
        self.assertFalse((self.output / 'F/result.json').exists())

    def test_second_resume_can_retain_previous_versioned_sources(self):
        self.run_resume()
        retained_before = (self.output / 'B/result.json').read_bytes()
        self.args.archive = self.root.parent / 'log/second/functional'
        self.assertEqual(self.run_resume(all_pass=True), ['E', 'F'])
        self.assertEqual((self.output / 'B/result.json').read_bytes(), retained_before)
        self.assertEqual(read_json(self.output / 'summary.json')['tests_assessed'], 5)

    def test_resume_rejects_unsafe_archive_and_active_status_before_any_rename(self):
        for archive in (self.root / 'bad-archive', self.root.parent / 'log', self.root.parent / 'outside'):
            with self.subTest(archive=archive):
                self.args.archive = archive
                with self.assertRaises(ValueError):
                    self.run_resume()
                self.assertTrue(self.output.is_dir())
        self.args.archive = self.archive
        path = self.output / 'manifest.json'
        manifest = read_json(path)
        manifest['status'] = 'running'
        write_json(path, manifest)
        with self.assertRaisesRegex(ValueError, 'active'):
            self.run_resume()
        self.assertFalse(self.archive.exists())

    def test_changed_candidate_or_case_ids_cannot_be_retained(self):
        path = self.output / 'A/result.json'
        original = read_json(path)
        for result in (dict(original, solution_sha256='changed'),
                       dict(original, cases=[dict(id='OTHER', status='pass')])):
            with self.subTest(result=result):
                write_json(path, result)
                with self.assertRaises(ValueError):
                    self.run_resume()
                self.assertFalse(self.archive.exists())

    def test_all_retained_run_still_finishes_summary_without_native_execution(self):
        for task_id in ('D', 'E', 'F'):
            candidate = self.source / task_id / 'attempt-00/solution.json'
            write_json(self.output / task_id / 'result.json', dict(status='completed',
                       solution_sha256=sha256(candidate), checks=[], cases=[dict(id='T01', status='pass')]))
        self.assertEqual(self.run_resume(), [])
        self.assertEqual(read_json(self.output / 'summary.json')['status'], 'completed')

    def test_invalid_original_native_evidence_blocks_archiving(self):
        with patch.object(native, 'ROOT', self.root), \
                patch.object(functional_report, 'audit', side_effect=ValueError('Native snapshot changed')), \
                patch.object(native, 'execute_suite') as execute:
            with self.assertRaisesRegex(ValueError, 'Native snapshot changed'):
                native.run(self.args)
        execute.assert_not_called()
        self.assertTrue(self.output.is_dir())
        self.assertFalse(self.archive.exists())

    def test_native_exception_with_request_retains_native_phase_without_faking_native_result(self):
        self.run_resume(native_exception=True)
        result = read_json(self.output / 'D/result.json')
        self.assertEqual(result['phase'], 'native_execution')
        self.assertEqual(result['request_sha256'], sha256(self.output / 'D/request.json'))
        self.assertEqual(result['bridge_sha256'], sha256(self.bridge))
        self.assertFalse((self.output / 'D/native.json').exists())


if __name__ == '__main__':
    unittest.main()
