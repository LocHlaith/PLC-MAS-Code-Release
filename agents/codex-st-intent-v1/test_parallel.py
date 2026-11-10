"""Exercise bounded scheduling and live ownership transfer without provider calls."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import parallel


def task(number):
    return dict(id='T-%03d' % number, collection='sample', difficulty='basic',
                prompt_sha256='public-' + str(number), evaluation_prompt_sha256='contract-' + str(number))


def result(item):
    return dict(task_id=item['id'], collection=item['collection'], difficulty=item['difficulty'],
                prompt_sha256=item['prompt_sha256'], evaluation_prompt_sha256=item['evaluation_prompt_sha256'],
                status='failed', attempts=[], tests=[], elapsed_seconds=0, finished_at='fixture')


class SchedulingTests(unittest.TestCase):
    def test_eight_tasks_overlap_and_each_runs_once(self):
        barrier = threading.Barrier(8)
        accepted, seen = [], []
        lock = threading.Lock()

        def work(item):
            with lock:
                seen.append(item['id'])
            barrier.wait(timeout=3)
            return result(item)

        stopped = parallel.dispatch([task(i) for i in range(8)], 8, work, accepted.append, lambda *a: None)
        self.assertFalse(stopped)
        self.assertEqual(len(accepted), 8)
        self.assertEqual(len(set(seen)), 8)

    def test_repeated_errors_stop_new_work_and_drain_active_tasks(self):
        gate = threading.Barrier(3)
        seen, accepted = [], []

        def work(item):
            seen.append(item['id'])
            if int(item['id'].split('-')[1]) < 3:
                gate.wait(timeout=3)
            return dict(result(item), status='infrastructure_error')

        self.assertTrue(parallel.dispatch([task(i) for i in range(20)], 3, work,
                                         accepted.append, lambda *a: None))
        self.assertEqual(len(accepted), len(seen))
        self.assertLessEqual(len(seen), 5)

    def test_existing_worker_reserves_one_slot(self):
        gate = threading.Barrier(7)
        active = threading.Event()
        active.set()
        finished, accepted, capacities = [], [], []

        def work(item):
            gate.wait(timeout=3)
            active.clear()
            return result(item)

        with patch.object(parallel, 'process_alive', side_effect=lambda pid: active.is_set()):
            parallel.dispatch([task(i) for i in range(7)], 8, work, accepted.append,
                lambda ids, external: capacities.append(len(ids) + bool(external)), 123,
                lambda: finished.append(True))
        self.assertEqual(len(accepted), 7)
        self.assertEqual(finished, [True])
        self.assertLessEqual(max(capacities), 8)

    def test_account_prepared_once_and_native_compiles_are_bounded(self):
        lock, barrier = threading.Lock(), threading.Barrier(2)
        active, peak = 0, 0

        def compile_fixture(*args, **kwargs):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            barrier.wait(timeout=3)
            time.sleep(0.01)
            with lock:
                active -= 1

        with patch.object(parallel.base, 'codex_environment', return_value={'fixture': 'ready'}) as env, \
                patch.object(parallel.base, 'compile_solution', side_effect=compile_fixture):
            original = parallel.base.compile_solution
            with parallel.runtime_services(dict(authentication='chatgpt'), threading.BoundedSemaphore(2)):
                for _ in range(8):
                    self.assertEqual(parallel.base.codex_environment(dict(authentication='chatgpt')), {'fixture': 'ready'})
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(lambda _: parallel.base.compile_solution(), range(8)))
            self.assertIs(parallel.base.compile_solution, original)
            self.assertEqual(env.call_count, 1)
        self.assertEqual(peak, 2)

    def exercise_condition(self, live):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agent = root / 'agent'
            config_path = agent / 'config.json'
            config = dict(results_directory='results', collections=['sample'], authentication='chatgpt')
            items = [task(i) for i in range(1, 10)]
            output = root / 'results/codesys/generation'
            first = output / items[0]['id']
            first.mkdir(parents=True)
            parallel.base.write_json(config_path, config)
            parallel.base.write_json(root / 'datasets/sample/tasks.json', items)
            metadata = dict(config=config, task_ids=[t['id'] for t in items], files={},
                            codex_sha256='fixed', codex_source_revision='fixed', authentication_method='chatgpt',
                            status='running' if live else 'failed', pid=123, started_at='fixture', project_revision='fixed')
            parallel.base.write_json(output / 'manifest.json', metadata)
            prior_alive, claimed = threading.Event(), threading.Event()
            completed = result(items[0])
            if live:
                prior_alive.set()
            else:
                parallel.base.write_json(first / 'result.json', completed)
            seen, owner_errors = [], []

            def owner():
                if not claimed.wait(timeout=3):
                    owner_errors.append('No pending task was claimed')
                parallel.base.write_json(first / 'result.json', completed)
                try:
                    (output / items[1]['id']).mkdir()
                    owner_errors.append('The old loop advanced to another task')
                except FileExistsError:
                    pass
                parallel.base.write_json(output / 'manifest.json', dict(metadata, status='failed'))
                prior_alive.clear()

            def work(item, folder, *args):
                folder.mkdir()
                seen.append(item['id'])
                claimed.set()
                record = result(item)
                parallel.base.write_json(folder / 'result.json', record)
                return record

            prior = threading.Thread(target=owner) if live else None
            if prior:
                prior.start()
            args = SimpleNamespace(config='agent/config.json', run_id='generation', planning_source=None,
                                   continue_run=True, adopt_pid=123 if live else None, workers=8, compiler_workers=2)
            with patch.object(parallel, 'ROOT', root), patch.object(parallel, 'AGENT', agent), \
                    patch.object(parallel, 'process_alive', side_effect=lambda pid: prior_alive.is_set()), \
                    patch.object(parallel.runner, 'check_config'), patch.object(parallel.runner, 'paired_source', return_value=None), \
                    patch.object(parallel.base, 'preflight', return_value='chatgpt'), \
                    patch.object(parallel, 'condition_metadata', return_value=dict(deepcopy(metadata), status='running')), \
                    patch.object(parallel.experiment, 'worker_lock', return_value=nullcontext()), \
                    patch.object(parallel, 'runtime_services', return_value=nullcontext()), \
                    patch.object(parallel.runner, 'run_task', side_effect=work):
                parallel.run_condition(args)
            if prior:
                prior.join(timeout=3)
            self.assertEqual(owner_errors, [])
            self.assertEqual(sorted(seen), [t['id'] for t in items[1:]])
            self.assertEqual(parallel.base.read_json(first / 'result.json'), completed)
            self.assertEqual(parallel.base.read_json(output / 'manifest.json')['status'], 'completed')
            self.assertEqual(parallel.base.read_json(output / 'summary.json')['completed_tasks'], 9)
            for item in items:
                record = parallel.base.read_json(output / item['id'] / 'result.json')
                self.assertNotIn('workers', record)
                self.assertNotIn('parallel', record)

    def test_continuation_keeps_terminal_tasks(self):
        self.exercise_condition(False)

    def test_live_handoff_finishes_existing_task_without_reissuing_it(self):
        self.exercise_condition(True)

    def test_batch_passes_capacity_and_matching_planner_to_all_six_conditions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'batch'
            folder.mkdir()
            jobs, calls = [], []
            for policy in ('no-answer', 'answered'):
                for model in parallel.experiment.MODELS:
                    name = policy + '-' + model
                    path = 'configs/' + name + '.json'
                    parallel.base.write_json(root / path, dict(generation_timeout_seconds=900, compiler_timeout_seconds=180))
                    jobs.append(dict(id=name, config=path, task_ids=['T-001'], source='results/' + name,
                                     run_id='generation', stages={},
                                     planning_source='results/no-answer-' + model if policy == 'answered' else None))

            def stage(directory, job, kind, arguments, timeout):
                if kind == 'generation':
                    calls.append((job, arguments))
                    parallel.base.write_json(root / job['source'] / 'manifest.json', dict(status='completed'))
                return dict(status='completed')

            with patch.object(parallel, 'ROOT', root), \
                    patch.object(parallel.experiment, 'verify_inputs'), patch.object(parallel.experiment, 'summarize'), \
                    patch.object(parallel.experiment, 'close_stopped_run'), patch.object(parallel.runner, 'paired_source'), \
                    patch.object(parallel.experiment, 'run_stage', side_effect=stage):
                parallel.generation_phase(folder, dict(jobs=jobs),
                    SimpleNamespace(workers=8, compiler_workers=2, adopt_pid=None))
            self.assertEqual(len(calls), 6)
            for job, arguments in calls:
                self.assertEqual(arguments[arguments.index('--workers') + 1], '8')
                self.assertEqual(arguments[arguments.index('--compiler-workers') + 1], '2')
                if job['planning_source']:
                    self.assertEqual(arguments[arguments.index('--planning-source') + 1], job['planning_source'])
                else:
                    self.assertNotIn('--planning-source', arguments)


if __name__ == '__main__':
    unittest.main()
