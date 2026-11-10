"""TIA scheduling and native routing checks without model or PLC calls."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import experiment
import parallel


class TiaSchedulingTests(unittest.TestCase):
    def test_tia_condition_retains_results_and_archives_continuation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agent = root / 'agent'
            config = dict(platform='tia', results_directory='results', collections=['sample'], authentication='chatgpt')
            config_path = agent / 'config.json'
            items = [dict(id='T-' + str(i), prompt_sha256='p', evaluation_prompt_sha256='e') for i in range(3)]
            output = root / 'results/tia-portal/generation'
            metadata = dict(config=config, task_ids=[t['id'] for t in items], files={}, workers=4, compiler_workers=1,
                            codex_sha256='fixed', codex_source_revision='fixed', authentication_method='chatgpt',
                            tia_bridge_sha256='bridge', tia_api_sha256={}, status='failed', pid=123,
                            started_at='original', project_revision='fixed')
            parallel.base.write_json(config_path, config)
            parallel.base.write_json(root / 'datasets/sample/tasks.json', items)
            parallel.base.write_json(output / 'manifest.json', metadata)

            def record(item):
                return dict(task_id=item['id'], prompt_sha256='p', evaluation_prompt_sha256='e', status='pass')

            parallel.base.write_json(output / 'T-0/result.json', record(items[0]))
            retained = (output / 'T-0/result.json').read_bytes()
            seen = []

            def work(item, folder, *args):
                seen.append(item['id'])
                parallel.base.write_json(folder / 'result.json', record(item))
                return record(item)

            args = SimpleNamespace(config='agent/config.json', run_id='generation', planning_source=None,
                                   continue_run=True, adopt_pid=None, workers=4, compiler_workers=1)
            with patch.object(parallel, 'ROOT', root), patch.object(parallel, 'AGENT', agent), \
                    patch.object(parallel, 'process_alive', return_value=False), \
                    patch.object(parallel.runner, 'check_config'), patch.object(parallel.runner, 'paired_source', return_value=None), \
                    patch.object(parallel.tia_backend(), 'assert_idle'), \
                    patch.object(parallel.base, 'preflight', return_value='chatgpt'), \
                    patch.object(parallel, 'condition_metadata', side_effect=lambda *a: dict(metadata)), \
                    patch.object(parallel.experiment, 'worker_lock', return_value=nullcontext()), \
                    patch.object(parallel, 'runtime_services', return_value=nullcontext()), \
                    patch('tia.functional.keep_awake', return_value=nullcontext()), \
                    patch.object(parallel.runner, 'summarize', side_effect=lambda rows, n: dict(completed_tasks=len(rows))), \
                    patch.object(parallel.runner, 'run_task', side_effect=work):
                parallel.run_condition(args)
                parallel.run_condition(args)
            self.assertEqual(sorted(seen), ['T-1', 'T-2'])
            self.assertEqual((output / 'T-0/result.json').read_bytes(), retained)
            self.assertEqual(len(list((output / 'operations').glob('*/manifest.json'))), 1)
            self.assertEqual(parallel.base.read_json(output / 'manifest.json')['status'], 'completed')

    def test_native_calls_hold_host_lock_and_single_slot(self):
        held = threading.local()
        active = peak = 0

        @contextmanager
        def host_lock():
            held.value = True
            try:
                yield
            finally:
                held.value = False

        def native(*args):
            nonlocal active, peak
            self.assertTrue(held.value)
            active += 1
            peak = max(peak, active)
            time.sleep(.01)
            active -= 1

        with patch('functional.simulator_lock', host_lock), \
                patch.object(parallel.base, 'compile_solution', side_effect=native):
            with parallel.runtime_services(dict(platform='tia'), threading.BoundedSemaphore(1)):
                with ThreadPoolExecutor(max_workers=4) as pool:
                    list(pool.map(parallel.base.compile_solution, range(8)))
        self.assertEqual(peak, 1)

    def test_tia_rejects_multiple_native_slots_before_preflight(self):
        args = SimpleNamespace(config='agents/codex-st-intent-v1/tia/configs/no-answer-gpt-6.1-sol.json',
                               run_id='generation', compiler_workers=2, adopt_pid=None)
        with patch.object(parallel.base, 'preflight') as preflight:
            with self.assertRaisesRegex(ValueError, 'one compiler slot'):
                parallel.run_condition(args)
            preflight.assert_not_called()

    def test_native_functional_route_and_missing_completion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            job = dict(id='no-answer-gpt', source='results/tia-portal/generation',
                       functional='results/tia-portal/functional', task_ids=['LP-001'], stages={})
            experiment.write_json(root / job['source'] / 'manifest.json', dict(status='completed'))
            manifest = dict(platform='tia-portal', jobs=[job], functional_contract_profile='current',
                            runtime=dict(bridge='qualified.exe', credentials_file='private.dpapi'),
                            qualifications=dict(functional=dict(path='qualification.json')))
            with patch.object(experiment, 'ROOT', root), patch.object(experiment, 'verify_inputs'), \
                    patch.object(experiment, 'summarize'), \
                    patch.object(experiment, 'run_stage', return_value=dict(status='completed')) as stage:
                experiment.functional_phase(root / 'batch', manifest)
            command = stage.call_args.args[3]
            self.assertIn(str(root / 'evaluation/tia/functional.py'), command)
            self.assertIn('--qualification', command)
            self.assertIn('private.dpapi', command)
            self.assertEqual(job['stages']['functional']['status'], 'failed')

    def test_owner_batch_cannot_bypass_idle_guard(self):
        backend = parallel.tia_backend()
        with patch.object(backend.baseline, 'read_json', return_value=dict(
                agent='codex-st-intent-v1', platform='tia-portal', status='running', pid=-1)):
            with self.assertRaisesRegex(ValueError, 'active parent'):
                backend.assert_idle(Path('evaluation/batches/unrelated'))


if __name__ == '__main__':
    unittest.main()
