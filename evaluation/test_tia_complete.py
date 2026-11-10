"""Check that functional completion preserves candidates and original evidence."""
from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tia import complete


class TiaCompletionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        work = Path(temporary.name)
        self.root = work / 'repository'
        self.batch = self.root / 'evaluation/batches/tia-baseline'
        self.archive = work / 'log/archive'
        self.bridge = work / 'StandardBridge.exe'
        self.bridge.write_bytes(b'qualified executable fixture')
        self.credentials = work / 'runtime.dpapi'
        self.credentials.write_bytes(b'private credential fixture')
        for name in ('evaluation/tia/complete.py', 'evaluation/tia/functional.py',
                     'evaluation/tia/harness.py', 'evaluation/tia/functional_report.py',
                     'evaluation/tia/snapshot.py', 'evaluation/tia/StandardBridge.cs',
                     'evaluation/report.py'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'evaluator source fixture')
        self.qualification = self.root / 'evaluation/qualification/functional/qualification.json'
        complete.write_json(self.qualification, dict(
            status='pass', bridge_sha256=complete.sha256(self.bridge),
            bridge_source_sha256=complete.sha256(self.root / 'evaluation/tia/StandardBridge.cs')))
        jobs = []
        for visibility in ('hidden', 'visible'):
            for model in ('gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro'):
                source = ('evaluation/results/codex-0.166.0/' + model + '/reasoning-max/'
                          'formal-specification-' + visibility + '/tia-portal/generation')
                functional = source.replace('/generation', '/functional')
                task_ids = ['PROBE-%02d' % number for number in range(50)]
                complete.write_json(self.root / source / 'manifest.json', dict(
                    status='completed', task_ids=task_ids, config=dict(platform='tia')))
                complete.write_json(self.root / source / 'summary.json', dict(completed_tasks=50, final_compile_passes=50))
                candidate = self.root / source / 'PROBE-00/attempt-00/solution.json'
                complete.write_json(candidate, dict(fixture='Original candidate must remain unchanged'))
                complete.write_json(self.root / functional / 'manifest.json', dict(
                    status='interrupted', generation_manifest_sha256=complete.sha256(self.root / source / 'manifest.json')))
                complete.write_json(self.root / functional / 'summary.json', dict(
                    planned_tasks=50, completed_tasks=0, tests_planned=500, tests_assessed=0, tasks=[]))
                jobs.append(dict(id=visibility + '-' + model, model=model,
                                 formal_specification_visible=visibility == 'visible', source=source,
                                 functional=functional, task_ids=task_ids,
                                 stages=dict(generation=dict(status='completed', evidence='Original generation stage'),
                                             functional=dict(status='failed'), report=dict(status='failed'))))
        self.manifest = dict(platform='tia-portal', status='completed_with_errors', jobs=jobs,
                             files={'original-source.py': 'original frozen fingerprint'},
                             started_at='2026-11-05T06:05:23+00:00', finished_at='2026-11-06T02:19:51+00:00')
        complete.write_json(self.batch / 'manifest.json', self.manifest)
        complete.write_json(self.batch / 'status.json', dict(status='completed_with_errors'))
        (self.batch / 'stdout.log').write_bytes(b'original process log\n')
        for item in (patch.object(complete, 'ROOT', self.root),
                     patch.object(complete.shared, 'ROOT', self.root),
                     patch.object(complete.shared, 'worker_lock', return_value=nullcontext()),
                     patch.object(complete, 'keep_awake', return_value=nullcontext())):
            item.start()
            self.addCleanup(item.stop)

    def run_completion(self):
        return complete.complete(self.batch, self.bridge, self.credentials, self.qualification, self.archive)

    @staticmethod
    def contents(folder):
        return {path.relative_to(folder).as_posix(): path.read_bytes()
                for path in folder.rglob('*') if path.is_file()}

    def mock_stage(self, calls, *, failed=None, interrupted=None):
        def run(folder, job, kind, arguments):
            calls.append((job['id'], kind, list(arguments)))
            if kind == 'functional':
                status = 'interrupted' if job['id'] == interrupted else 'completed'
                path = self.root / job['functional']
                complete.write_json(path / 'manifest.json', dict(status=status))
                tasks = [dict(task_id=task_id, cases=[dict(id='T%02d' % number, status='pass') for number in range(10)])
                         for task_id in job['task_ids']]
                complete.write_json(path / 'summary.json', dict(
                    planned_tasks=50, completed_tasks=50, tests_planned=500, tests_assessed=500,
                    tests_passed=500, infrastructure_errors=0, harness_compile_errors=0, tasks=tasks))
            return dict(status='failed' if job['id'] == failed and kind == 'functional' else 'completed',
                        exit_code=1 if job['id'] == failed and kind == 'functional' else 0)
        return run

    def test_completion_archives_batch_and_keeps_all_generation_files_unchanged(self):
        before = self.contents(self.batch)
        generations = {job['id']: self.contents(self.root / job['source']) for job in self.manifest['jobs']}
        calls = []
        with patch.object(complete.shared, 'run_stage', side_effect=self.mock_stage(calls)):
            manifest = self.run_completion()
        self.assertEqual(self.contents(self.archive / 'batch'), before)
        self.assertEqual(manifest['files'], self.manifest['files'])
        for job in manifest['jobs']:
            self.assertEqual(self.contents(self.root / job['source']), generations[job['id']])
            self.assertEqual(job['stages']['generation'], dict(status='completed', evidence='Original generation stage'))
        self.assertEqual(manifest['status'], 'completed')
        self.assertEqual(complete.read_json(self.batch / 'status.json')['status'], 'completed')
        self.assertEqual(manifest['functional_completions'][0]['previous_manifest_sha256'],
                         complete.sha256(self.archive / 'batch/manifest.json'))
        functional = [(job, args) for job, kind, args in calls if kind == 'functional']
        self.assertEqual([job for job, _ in functional], [job['id'] for job in manifest['jobs']])
        for job, args in functional:
            self.assertEqual(args[:3], [complete.sys.executable, '-S', '-B'])
            self.assertTrue(args[3].replace('\\', '/').endswith('/evaluation/tia/functional.py'))
            for flag in ('--resume', '--keep-going', '--allow-partial'):
                self.assertIn(flag, args)
            self.assertEqual(args[args.index('--archive') + 1], str(self.archive / job / 'functional'))
            self.assertEqual(args[args.index('--bridge') + 1], str(self.bridge))
        reports = [args for _, kind, args in calls if kind in ('report', 'report-check')]
        self.assertEqual(len(reports), 12)
        for args in reports:
            self.assertEqual(args[:3], [complete.sys.executable, '-S', '-B'])
            self.assertTrue(args[3].replace('\\', '/').endswith('/evaluation/report.py'))
            self.assertEqual(args[args.index('--platform') + 1], 'tia-portal')
            self.assertEqual(args[args.index('--group') + 1], 'functional')

    def test_failed_and_zero_exit_interrupted_stages_do_not_stop_later_conditions(self):
        calls = []
        failed = 'hidden-gpt-6.1-sol'
        interrupted = 'hidden-kimi-k3.1-pro'
        with patch.object(complete.shared, 'run_stage',
                          side_effect=self.mock_stage(calls, failed=failed, interrupted=interrupted)):
            manifest = self.run_completion()
        self.assertEqual(sum(kind == 'functional' for _, kind, _ in calls), 6)
        stages = {job['id']: job['stages'] for job in manifest['jobs']}
        self.assertEqual(stages[failed]['functional']['status'], 'failed')
        self.assertEqual(stages[interrupted]['functional']['exit_code'], 0)
        self.assertEqual(stages[interrupted]['functional']['status'], 'failed')
        self.assertNotIn('report', stages[failed])
        self.assertNotIn('report', stages[interrupted])
        self.assertEqual(manifest['status'], 'completed_with_errors')

    def test_invalid_bridge_or_active_batch_does_not_change_original_evidence(self):
        before = self.contents(self.batch)
        self.bridge.write_bytes(b'unqualified changed executable')
        with self.assertRaisesRegex(ValueError, 'Qualify'):
            self.run_completion()
        self.assertEqual(self.contents(self.batch), before)
        self.assertFalse(self.archive.exists())
        self.manifest['status'] = 'running'
        complete.write_json(self.batch / 'manifest.json', self.manifest)
        with self.assertRaisesRegex(ValueError, 'Stop the original batch'):
            self.run_completion()
        self.assertFalse(self.archive.exists())

    def test_codesys_batch_is_rejected_before_backup_or_process_calls(self):
        self.manifest['platform'] = 'codesys'
        complete.write_json(self.batch / 'manifest.json', self.manifest)
        with patch.object(complete.shared, 'run_stage') as stage:
            with self.assertRaisesRegex(ValueError, 'TIA Portal batch'):
                self.run_completion()
        stage.assert_not_called()
        self.assertFalse(self.archive.exists())

    def test_archive_must_be_an_unused_subdirectory_of_workspace_log(self):
        before = self.contents(self.batch)
        for archive in (self.root / 'archive', self.root.parent / 'elsewhere', self.root.parent / 'log'):
            with self.subTest(archive=archive):
                with patch.object(complete.shared, 'run_stage') as stage:
                    with self.assertRaisesRegex(ValueError, 'workspace log'):
                        complete.complete(self.batch, self.bridge, self.credentials, self.qualification, archive)
                stage.assert_not_called()
                self.assertEqual(self.contents(self.batch), before)
                self.assertFalse(archive.exists())
        archived_batch = self.archive / 'batch'
        archived_batch.mkdir(parents=True)
        marker = archived_batch / 'keep.txt'
        marker.write_bytes(b'Previous archive must not be overwritten')
        with self.assertRaisesRegex(FileExistsError, 'unused completion archive'):
            self.run_completion()
        self.assertEqual(marker.read_bytes(), b'Previous archive must not be overwritten')
        self.assertEqual(self.contents(self.batch), before)


if __name__ == '__main__':
    unittest.main()
