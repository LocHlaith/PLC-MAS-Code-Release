"""Check selective replacement, paired evidence and the private-test barrier."""
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import recovery


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.stack = ExitStack()
        self.stack.enter_context(patch.object(recovery, 'ROOT', self.root))
        self.stack.enter_context(patch.object(recovery.parallel, 'process_alive', return_value=False))
        self.stack.enter_context(patch.object(recovery.experiment, 'summarize'))
        self.folder = self.root / 'evaluation/batches/probe'
        self.folder.mkdir(parents=True)
        self.jobs = [dict(id=policy, config=policy + '.json', run_id='generation', task_ids=['T1', 'T2', 'T3', 'T4'],
                         source='evaluation/results/codex-st-intent-v1/' + policy + '/generation',
                         functional='evaluation/results/codex-st-intent-v1/' + policy + '/functional',
                         planning_source=None, stages={}) for policy in ('no_answer', 'answered')]
        self.jobs[1]['planning_source'] = self.jobs[0]['source']
        self.batch = dict(jobs=self.jobs)
        for job in self.jobs:
            config = dict(model='fixture', generation_timeout_seconds=900, compiler_timeout_seconds=180)
            recovery.base.write_json(self.root / job['config'], config)
            recovery.base.write_json(self.root / job['source'] / 'manifest.json',
                dict(config=config, task_ids=job['task_ids'], status='failed', files={}, pid=0))

    def tearDown(self):
        self.stack.close()
        self.temp.cleanup()

    def record(self, job, task_id, status):
        record = dict(task_id=task_id, status=status, attempts=[], tests=[dict(id='case', status='pending')],
                      elapsed_seconds=0, collection='sample', difficulty='basic')
        recovery.base.write_json(self.root / job['source'] / task_id / 'result.json', record)
        return record

    def test_selects_only_missing_and_infrastructure_records(self):
        job = self.jobs[0]
        self.record(job, 'T1', 'compiled')
        self.record(job, 'T2', 'failed')
        self.record(job, 'T3', 'infrastructure_error')
        self.assertEqual(recovery.pending(job), ['T3', 'T4'])
        self.record(job, 'T3', 'context_violation')
        self.record(job, 'T4', 'unsupported_platform')
        self.assertEqual(recovery.pending(job), [])

    def test_overwrites_selected_tasks_and_their_paired_results(self):
        first, partner = self.jobs
        for job in self.jobs:
            for tid, status in [('T1', 'compiled'), ('T2', 'failed'), ('T3', 'infrastructure_error')]:
                self.record(job, tid, status)
                recovery.base.write_json(self.root / job['functional'] / tid / 'result.json',
                                         dict(status='completed', cases=[dict(id='case', status='fail')]))
        retained = {(j['id'], tid): recovery.base.sha256(self.root / j['source'] / tid / 'result.json')
                    for j in self.jobs for tid in ('T1', 'T2')}
        recovery.prepare_job(self.folder, self.batch, first, ['T3', 'T4'])
        for job in self.jobs:
            self.assertFalse((self.root / job['source'] / 'T3').exists())
            self.assertFalse((self.root / job['functional'] / 'T3').exists())
            for tid in ('T1', 'T2'):
                self.assertEqual(recovery.base.sha256(self.root / job['source'] / tid / 'result.json'), retained[(job['id'], tid)])
            self.assertEqual(job['stages'], {})
        self.assertEqual(recovery.pending(first), ['T3', 'T4'])

    def test_path_check_rejects_parent_and_escape(self):
        parent = self.root / 'results'
        parent.mkdir()
        for target in (parent, parent / '../unrelated'):
            with self.assertRaises(ValueError):
                recovery.remove(target, parent)
        self.assertTrue(parent.exists())

    def test_completed_manifest_with_service_errors_is_not_ready(self):
        job = self.jobs[0]
        for tid in job['task_ids']:
            self.record(job, tid, 'compiled')
        path = self.root / job['source'] / 'manifest.json'
        metadata = recovery.base.read_json(path)
        metadata['status'] = 'completed'
        recovery.base.write_json(path, metadata)
        self.assertTrue(recovery.ready(job))
        self.record(job, 'T4', 'infrastructure_error')
        self.assertFalse(recovery.ready(job))

    def test_no_functional_call_until_every_generation_is_ready(self):
        with patch.object(recovery, 'all_ready', return_value=False), \
                patch.object(recovery.experiment, 'run_stage') as stage:
            with self.assertRaisesRegex(ValueError, 'All six'):
                recovery.finish_functional(self.folder, self.batch)
        stage.assert_not_called()

    def test_failed_provider_advances_to_other_ready_condition(self):
        third = dict(self.jobs[0], id='other', source='other/generation', config='other.json', stages={})
        recovery.base.write_json(self.root / third['config'],
                                 dict(generation_timeout_seconds=900, compiler_timeout_seconds=180))
        batch = dict(jobs=self.jobs + [third])
        calls = []

        def stage(folder, job, kind, arguments, timeout):
            calls.append(job['id'])
            self.assertEqual(arguments[arguments.index('--workers') + 1], '8')
            return dict(status='failed')

        with patch.object(recovery.experiment, 'verify_inputs'), patch.object(recovery, 'prepare_job'), \
                patch.object(recovery, 'bind_pair'), patch.object(recovery.experiment, 'close_stopped_run'), \
                patch.object(recovery.experiment, 'run_stage', side_effect=stage):
            recovery.generation_round(self.folder, batch, SimpleNamespace(workers=8, compiler_workers=2))
        self.assertEqual(calls, ['no_answer', 'other'])

    def test_functional_preserves_real_failures_and_retests_changed_candidates(self):
        job = self.jobs[0]
        job['task_ids'] = ['T1', 'T2']
        source, output = self.root / job['source'], self.root / job['functional']
        config = dict(collections=['sample'])
        recovery.base.write_json(source / 'manifest.json', dict(status='completed', config=config))
        for name in ('evaluation/functional.py', 'evaluation/functional_cases.py',
                     'datasets/curation/additional_cases.py', 'evaluation/codesys/execute_tests.py'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('fixture', encoding='utf-8')
        for tid in job['task_ids']:
            record = self.record(job, tid, 'compiled')
            record['attempts'] = [dict(attempt=0, compile=dict(status='pass'))]
            recovery.base.write_json(source / tid / 'result.json', record)
            solution = source / tid / 'attempt-00/solution.json'
            recovery.base.write_json(solution, dict(entry_point='FB_Test', notes=tid))
            recovery.base.write_json(output / tid / 'result.json', dict(status='completed',
                solution_sha256=recovery.base.sha256(solution) if tid == 'T1' else 'old',
                cases=[dict(id='case', status='fail')]))
        retained = recovery.base.sha256(output / 'T1/result.json')

        def execute(solution, destination, config, cases, include_errata):
            value = dict(status='completed', solution_sha256=recovery.base.sha256(solution),
                         cases=[dict(id='case', status='pass')])
            recovery.base.write_json(destination / 'result.json', value)
            return value

        evaluator = SimpleNamespace(execute_suite=Mock(side_effect=execute))
        with patch.object(recovery, 'ready', return_value=True), patch.object(recovery, 'load_module', return_value=evaluator), \
                patch.dict(sys.modules, {'functional_cases': SimpleNamespace(cases_for=lambda *a, **k: [SimpleNamespace(id='case')])}):
            recovery.functional_job(job)
        self.assertEqual(evaluator.execute_suite.call_count, 1)
        self.assertEqual(recovery.base.sha256(output / 'T1/result.json'), retained)
        self.assertEqual(recovery.base.read_json(output / 'manifest.json')['generation_manifest_sha256'],
                         recovery.base.sha256(source / 'manifest.json'))

    def test_paired_rebinding_rejects_changed_retained_planner(self):
        job = self.jobs[1]
        source = self.root / job['planning_source']
        plan_path = source / 'T1/planning/generation.json'
        recovery.base.write_json(plan_path, dict(status='pass'))
        record = self.record(job, 'T1', 'compiled')
        record['planning'] = dict(reused_files={'generation.json': recovery.base.sha256(plan_path)})
        recovery.base.write_json(self.root / job['source'] / 'T1/result.json', record)
        recovery.bind_pair(job)
        recovery.base.write_json(plan_path, dict(status='invalid_plan'))
        with self.assertRaisesRegex(ValueError, 'Retained paired planner changed'):
            recovery.bind_pair(job)


if __name__ == '__main__':
    unittest.main()
