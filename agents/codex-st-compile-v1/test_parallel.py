"""Exercise bounded task execution, saved-result preservation and queue continuation."""
from contextlib import ExitStack, nullcontext
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import parallel
from runner import baseline as base


def task(index):
    return dict(id='CP-%03d' % index, collection='test', difficulty='easy',
                prompt='Task %d' % index, prompt_sha256='prompt-%d' % index,
                evaluation_prompt_sha256='evaluation-%d' % index,
                formal_specification=dict(test_cases=[dict(id='T01')]))


def saved(item, status='compiled'):
    return dict(task_id=item['id'], collection=item['collection'], difficulty=item['difficulty'],
                prompt_sha256=item['prompt_sha256'], evaluation_prompt_sha256=item['evaluation_prompt_sha256'],
                status=status, elapsed_seconds=1, tests=[], attempts=[dict(attempt=0,
                generation=dict(status='pass', tool_calls=0), compile=dict(status='pass' if status == 'compiled' else 'infrastructure_error'))])


class ConditionTests(unittest.TestCase):
    def setup_run(self, root, count, generate, compile_call):
        tasks = [task(index) for index in range(1, count + 1)]
        config = dict(authentication='chatgpt', collections=['test'], results_directory='results', max_repairs=2)
        base.write_json(root / 'config.json', config)
        base.write_json(root / 'datasets/test/tasks.json', tasks)
        output = root / 'results/codesys/generation'
        args = SimpleNamespace(config='config.json', run_id='generation', tasks=None,
                               continue_run=True, workers=8, compiler_workers=2)
        metadata = dict(config=config, task_ids=[t['id'] for t in tasks], files={}, status='running',
                        started_at='original-start', project_revision='revision',
                        codex_sha256='executable', codex_source_revision='source', authentication_method='chatgpt')
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(parallel, 'ROOT', root))
        stack.enter_context(patch.object(parallel.runner, 'check_config'))
        stack.enter_context(patch.object(base, 'preflight', return_value='chatgpt'))
        stack.enter_context(patch.object(parallel, 'condition_metadata', side_effect=lambda *a: deepcopy(metadata)))
        stack.enter_context(patch.object(parallel.runner, 'make_generator', return_value=generate))
        stack.enter_context(patch.object(base, 'compile_solution', side_effect=compile_call))
        environment = stack.enter_context(patch.object(base, 'codex_environment', return_value={'provider': 'account'}))
        stack.enter_context(patch.object(parallel.experiment, 'worker_lock', side_effect=lambda path: nullcontext()))
        stack.enter_context(patch.dict(os.environ, LOCALAPPDATA=str(root / 'runtime')))
        return args, output, tasks, metadata, environment

    @staticmethod
    def generate(item, directory, previous, config, key, runtime):
        base.write_json(directory / 'solution.json', dict(entry_point=item['id']))
        return dict(status='pass', tool_calls=0, solution_sha256=base.sha256(directory / 'solution.json'))

    @staticmethod
    def compile(path, output, config):
        result = dict(status='pass', error_count=0, solution_sha256=base.sha256(path))
        base.write_json(output / 'result.json', result)
        return result

    def test_eight_tasks_overlap_with_two_compilers_and_isolated_workspaces(self):
        generation_barrier, compiler_barrier = threading.Barrier(8), threading.Barrier(2)
        lock = threading.Lock()
        active = dict(generation=0, compiler=0)
        peaks, workspaces = dict(generation=0, compiler=0), set()

        def generate(item, directory, previous, config, key, runtime):
            with lock:
                active['generation'] += 1
                peaks['generation'] = max(peaks['generation'], active['generation'])
                self.assertNotIn(runtime, workspaces)
                workspaces.add(runtime)
            generation_barrier.wait(timeout=10)
            result = self.generate(item, directory, previous, config, key, runtime)
            with lock:
                active['generation'] -= 1
            return result

        def compile_call(path, output, config):
            with lock:
                active['compiler'] += 1
                peaks['compiler'] = max(peaks['compiler'], active['compiler'])
            compiler_barrier.wait(timeout=10)
            result = self.compile(path, output, config)
            with lock:
                active['compiler'] -= 1
            return result

        with tempfile.TemporaryDirectory() as temp:
            args, output, tasks, _, environment = self.setup_run(Path(temp), 8, generate, compile_call)
            parallel.run_condition(args)
            self.assertEqual(peaks, dict(generation=8, compiler=2))
            self.assertEqual(len(workspaces), 8)
            self.assertEqual(base.read_json(output / 'summary.json')['completed_tasks'], 8)
            self.assertEqual(base.read_json(output / 'manifest.json')['status'], 'completed')
            self.assertEqual(base.read_json(output / 'status.json')['active_tasks'], [])
            self.assertEqual([base.read_json(output / t['id'] / 'result.json')['status'] for t in tasks], ['compiled'] * 8)
            environment.assert_called_once()

    def test_continue_preserves_success_failure_and_started_attempts(self):
        generated = []
        def generate(item, *args):
            generated.append(item['id'])
            return self.generate(item, *args)

        with tempfile.TemporaryDirectory() as temp:
            args, output, tasks, metadata, _ = self.setup_run(Path(temp), 5, generate, self.compile)
            metadata['status'] = 'failed'
            base.write_json(output / 'manifest.json', metadata)
            for item, status in zip(tasks[:2], ['compiled', 'infrastructure_error']):
                base.write_json(output / item['id'] / 'result.json', saved(item, status))
            started = output / tasks[2]['id'] / 'attempt-00/instruction.txt'
            started.parent.mkdir(parents=True)
            started.write_text('An existing invocation', encoding='utf-8')
            (output / tasks[3]['id']).mkdir()  # A reservation is still unstarted.
            retained = {path: path.read_bytes() for path in output.rglob('*') if path.is_file() and path.name != 'manifest.json'}
            with self.assertRaisesRegex(RuntimeError, 'Previously started tasks'):
                parallel.run_condition(args)
            self.assertEqual(sorted(generated), [tasks[3]['id'], tasks[4]['id']])
            for path, content in retained.items():
                self.assertEqual(path.read_bytes(), content)
            self.assertEqual(base.read_json(output / 'summary.json')['completed_tasks'], 4)

    def test_repair_feedback_stays_with_its_task_and_attempt_zero_is_retained(self):
        payloads = {}
        def generate(item, directory, previous, config, key, runtime):
            attempt = int(directory.name[-2:])
            payloads[(item['id'], attempt)] = previous
            if item['id'] == 'CP-001' and attempt == 0:
                (directory / 'response.json').write_text('invalid artifact', encoding='utf-8')
                return dict(status='artifact_error', tool_calls=0, error='Invalid JSON')
            return self.generate(item, directory, previous, config, key, runtime)

        def compile_call(path, output, config):
            if path.parent.parent.name == 'CP-002' and path.parent.name == 'attempt-00':
                result = dict(status='compile_error', solution_sha256=base.sha256(path))
                base.write_json(output / 'result.json', result)
                return result
            return self.compile(path, output, config)

        with tempfile.TemporaryDirectory() as temp:
            args, output, tasks, _, _ = self.setup_run(Path(temp), 2, generate, compile_call)
            parallel.run_condition(args)
            self.assertEqual(payloads[('CP-001', 1)]['response'], 'invalid artifact')
            self.assertEqual(payloads[('CP-002', 1)]['solution']['entry_point'], 'CP-002')
            for item in tasks:
                record = base.read_json(output / item['id'] / 'result.json')
                self.assertEqual([a['attempt'] for a in record['attempts']], [0, 1])
                self.assertEqual(record['status'], 'compiled')
            self.assertEqual(base.read_json(output / 'summary.json')['first_compile_passes'], 0)

    def test_changed_frozen_input_stops_before_generation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            args, output, _, metadata, _ = self.setup_run(root, 1, self.generate, self.compile)
            source = root / 'input.txt'
            source.write_text('changed', encoding='utf-8')
            metadata.update(status='failed', files={'input.txt': 'old-digest'})
            base.write_json(output / 'manifest.json', metadata)
            before = (output / 'manifest.json').read_bytes()
            with self.assertRaisesRegex(ValueError, 'Frozen input changed'):
                parallel.run_condition(args)
            self.assertEqual((output / 'manifest.json').read_bytes(), before)
            self.assertFalse((output / 'CP-001').exists())

    def test_completed_condition_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            args, output, tasks, metadata, _ = self.setup_run(Path(temp), 1, self.generate, self.compile)
            metadata['status'] = 'completed'
            base.write_json(output / 'manifest.json', metadata)
            base.write_json(output / tasks[0]['id'] / 'result.json', saved(tasks[0]))
            retained = {path: path.read_bytes() for path in output.rglob('*') if path.is_file()}
            parallel.run_condition(args)
            self.assertEqual(retained, {path: path.read_bytes() for path in output.rglob('*') if path.is_file()})

    def test_generation_exception_is_recorded_without_losing_other_results(self):
        def generate(item, *args):
            if item['id'] == 'CP-001':
                raise OSError('Provider unavailable')
            return self.generate(item, *args)
        with tempfile.TemporaryDirectory() as temp:
            args, output, _, _, _ = self.setup_run(Path(temp), 2, generate, self.compile)
            parallel.run_condition(args)
            self.assertEqual(base.read_json(output / 'CP-001/result.json')['status'], 'infrastructure_error')
            self.assertEqual(base.read_json(output / 'CP-002/result.json')['status'], 'compiled')
            self.assertEqual(base.read_json(output / 'summary.json')['completed_tasks'], 2)


class DispatchTests(unittest.TestCase):
    def test_provider_failure_stops_new_work_and_drains_all_started_tasks(self):
        barrier = threading.Barrier(3)
        lock = threading.Lock()
        started, accepted = [], []
        def work(item):
            with lock:
                started.append(item['id'])
            if int(item['id'][-3:]) <= 3:
                barrier.wait(timeout=10)
            return dict(task_id=item['id'], status='infrastructure_error')
        stopped = parallel.dispatch([task(i) for i in range(1, 20)], 3, work, accepted.append)
        self.assertTrue(stopped)
        self.assertLessEqual(len(started), 5)
        self.assertGreaterEqual(len(started), 3)
        self.assertCountEqual(started, [r['task_id'] for r in accepted])

    def test_account_configuration_is_prepared_once_and_restored(self):
        config = dict(authentication='chatgpt')
        with patch.object(base, 'codex_environment', return_value={'key': 'value'}) as original:
            with parallel.account_environment(config):
                first = base.codex_environment(config)
                first['key'] = 'modified'
                self.assertEqual(base.codex_environment(config), {'key': 'value'})
            self.assertIs(base.codex_environment, original)
            original.assert_called_once_with(config)


class BatchTests(unittest.TestCase):
    def test_finished_conditions_are_skipped_and_private_tests_start_last(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'batch'
            jobs = []
            for index in range(6):
                config = 'config-%d.json' % index
                base.write_json(root / config, dict(max_repairs=2, generation_timeout_seconds=1, compiler_timeout_seconds=1))
                stages = dict(generation=dict(status='completed')) if index < 2 else {}
                jobs.append(dict(id=str(index), config=config, source='run-%d' % index,
                                 functional='test-%d' % index, task_ids=['probe'], stages=stages))
            base.write_json(root / 'run-2/manifest.json', dict(status='failed'))
            manifest = dict(status='running', pid=123, jobs=jobs, files={}, snapshots=[], qualifications={})
            base.write_json(folder / 'manifest.json', manifest)
            old_log = folder / 'logs/2/generation.stdout.log'
            old_log.parent.mkdir(parents=True)
            old_log.write_text('Existing output', encoding='utf-8')
            seen = []

            def stage(folder, job, kind, arguments, timeout):
                if kind.startswith('generation'):
                    seen.append(job['id'])
                    self.assertEqual('--continue' in arguments, job['id'] == '2')
                    self.assertEqual(arguments[arguments.index('--workers') + 1], '8')
                    base.write_json(root / job['source'] / 'manifest.json', dict(status='completed'))
                    if job['id'] == '3':
                        return dict(status='failed', exit_code=1)
                return dict(status='completed', exit_code=0)

            def functional(folder, manifest):
                self.assertEqual(seen, ['2', '3', '4', '5'])
                for job in manifest['jobs']:
                    job['stages']['functional'] = dict(status='completed')

            with patch.object(parallel, 'ROOT', root), patch.object(parallel.experiment, 'ROOT', root), \
                    patch.object(parallel, 'register_sources'), patch.object(parallel, 'process_alive', return_value=False), \
                    patch.object(parallel.experiment, 'worker_lock', side_effect=lambda folder: nullcontext()), \
                    patch.object(parallel.experiment, 'verify_inputs'), patch.object(parallel.experiment, 'summarize'), \
                    patch.object(parallel.experiment, 'relative', side_effect=lambda path: str(path)), \
                    patch.object(parallel.experiment, 'run_stage', side_effect=stage), \
                    patch.object(parallel.experiment, 'close_stopped_run'), \
                    patch.object(parallel.experiment, 'functional_phase', side_effect=functional):
                parallel.run_batch(SimpleNamespace(batch=folder, continue_run=True, workers=8, compiler_workers=2))
            self.assertEqual(old_log.read_text(encoding='utf-8'), 'Existing output')
            self.assertEqual(base.read_json(folder / 'status.json')['status'], 'completed_with_errors')


if __name__ == '__main__':
    unittest.main()
