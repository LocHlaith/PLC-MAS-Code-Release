"""Offline concurrency checks, with model and TIA execution replaced by fixtures."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, nullcontext
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_tia_runner import load, solution

parallel = load('_compile_v1_tia_parallel_test', Path(__file__).with_name('parallel.py'))
runner, base = parallel.runner, parallel.base


class ParallelTiaTests(unittest.TestCase):
    def test_eight_overlapping_calls_keep_context_transport_and_globals_isolated(self):
        barrier = threading.Barrier(8)
        selector, original_execute = runner.shared.select_context, base.execute
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = base.read_json(runner.TIA / 'configs/gpt-6.1-sol.json')
            seen = []

            def execute(command, cwd, env, stdout, stderr, timeout, input_text=None):
                barrier.wait(timeout=10)
                self.assertIs(runner.shared.select_context, selector)
                self.assertIn('# Siemens SCL generation guidance', input_text)
                seen.append((stdout.parent.name, command))
                base.write_json(stdout.parent / 'response.json', solution())
                stdout.write_text(json.dumps(dict(type='turn.completed', usage=dict(input_tokens=1, cached_input_tokens=0, output_tokens=1))) + '\n', encoding='utf-8')
                stderr.write_text('', encoding='utf-8')
                return dict(status='completed', exit_code=0, elapsed_seconds=1)

            def work(index):
                directory, runtime = root / ('attempt-%d' % index), root / ('runtime-%d' % index)
                directory.mkdir()
                runtime.mkdir()
                question = 'Public request %d: implement a BOOL output named Value.' % index
                task = dict(prompt=question, prompt_sha256=hashlib.sha256(question.encode()).hexdigest())
                settings = dict(config, tia_transport='https' if index % 2 else 'default')
                result = runner.make_generator(base.generate)(task, directory, None, settings, None, runtime)
                self.assertEqual(result['status'], 'pass')
                self.assertEqual((directory / 'transport.json').exists(), bool(index % 2))
                self.assertIn(question, (directory / 'instruction.txt').read_text(encoding='utf-8'))

            with patch.object(base, 'execute', side_effect=execute), patch.object(base, 'codex_environment', return_value={}):
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(work, range(8)))
            self.assertEqual(len(seen), 8)
            for name, command in seen:
                self.assertEqual('model_provider="openai_https"' in command, bool(int(name.split('-')[1]) % 2))
        self.assertIs(base.execute, original_execute)
        self.assertIs(runner.shared.select_context, selector)

    def test_shared_loop_routes_compilation_to_tia_and_keeps_repair_budget(self):
        import functional
        task = dict(id='PROBE', collection='fixture', difficulty='easy', prompt_sha256='x',
                    evaluation_prompt_sha256='y', formal_specification=dict(test_cases=[]))
        config = dict(platform='tia', max_repairs=2)
        observed = []
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            def generate(task, directory, previous, config, key, runtime):
                base.write_json(directory / 'solution.json', solution())
                return dict(status='pass', tool_calls=0)

            def compile_solution(path, output, config):
                observed.append(output.name)
                result = dict(status='pass' if len(observed) == 3 else 'compile_error')
                base.write_json(output / 'result.json', result)
                return result

            with patch.object(base, 'compile_solution', side_effect=compile_solution), \
                    patch.object(functional, 'simulator_lock', return_value=nullcontext()), \
                    patch.dict('os.environ', LOCALAPPDATA=str(root)):
                result = parallel.run_task(task, root, config, None, generate, threading.BoundedSemaphore(1), lambda *args: None)
            self.assertEqual(result['status'], 'compiled')
            self.assertEqual(observed, ['tia', 'tia', 'tia'])
            self.assertEqual(len(result['attempts']), 3)
            self.assertFalse(list(root.rglob('codesys')))

    def test_idle_guard_checks_primary_and_other_worktrees(self):
        qualification = runner.load_module('_compile_v1_tia_qualification', runner.TIA / 'qualify.py')
        with patch.object(base, 'command_output', return_value='worktree D:/primary\n\nworktree D:/secondary\n'), \
                patch.object(qualification, 'assert_tia_idle') as check:
            parallel.assert_idle()
        self.assertEqual({call.args[0] for call in check.call_args_list}, {parallel.ROOT, Path('D:/primary'), Path('D:/secondary')})

    def test_unfinished_attempt_is_retained_without_reissue(self):
        task = dict(id='PROBE')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            base.write_json(root / 'PROBE/attempt-00/response.json', {'partial': 'retained'})
            records, pending, unfinished = parallel.engine.collect_progress(root, [task])
            self.assertEqual((records, pending, unfinished), ({}, [], ['PROBE']))
            self.assertEqual(base.read_json(root / 'PROBE/attempt-00/response.json'), {'partial': 'retained'})

    def test_condition_resume_archives_controller_and_does_not_reissue_terminal_tasks(self):
        import tia.functional as native
        with tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
            root = Path(temporary)
            config = dict(agent=runner.AGENT_ID, platform='tia', max_repairs=2, repetitions=1,
                          authentication='chatgpt', collections=['fixture'],
                          results_directory='evaluation/results/' + runner.AGENT_ID + '/fixture')
            tasks = [dict(id='PROBE%d' % i, collection='fixture', difficulty='easy', prompt_sha256='p',
                          evaluation_prompt_sha256='e', formal_specification=dict(test_cases=[])) for i in range(6)]
            base.write_json(root / 'config.json', config)
            base.write_json(root / 'datasets/fixture/tasks.json', tasks)
            metadata = dict(config=config, task_ids=[t['id'] for t in tasks], files={}, workers=1, compiler_workers=1,
                            codex_sha256='fixture', tia_bridge_sha256='fixture', tia_api_sha256={},
                            authentication_method='fixture', started_at='first-start', project_revision='fixture',
                            pid=1234, status='running')
            seen = []

            def work(task, *args):
                seen.append(task['id'])
                status = 'infrastructure_error' if len(seen) <= 3 else 'compiled'
                record = dict(task_id=task['id'], collection=task['collection'], difficulty=task['difficulty'],
                              prompt_sha256='p', evaluation_prompt_sha256='e', status=status, attempts=[], tests=[], elapsed_seconds=1)
                base.write_json(output / task['id'] / 'result.json', record)
                return record

            output = root / config['results_directory'] / 'tia-portal/generation'
            for module, name, value in ((parallel, 'ROOT', root), (runner, 'ROOT', root)):
                stack.enter_context(patch.object(module, name, value))
            stack.enter_context(patch.object(parallel, 'assert_idle'))
            stack.enter_context(patch.object(parallel, 'condition_metadata', side_effect=lambda *a: deepcopy(metadata)))
            stack.enter_context(patch.object(parallel, 'run_task', side_effect=work))
            stack.enter_context(patch.object(base, 'preflight', return_value='fixture'))
            stack.enter_context(patch.object(base, 'codex_environment', return_value={}))
            stack.enter_context(patch.object(parallel.engine.experiment, 'worker_lock', side_effect=lambda *a: nullcontext()))
            stack.enter_context(patch.object(parallel.engine, 'process_alive', return_value=False))
            stack.enter_context(patch.object(native, 'keep_awake', side_effect=nullcontext))
            args = SimpleNamespace(config='config.json', workers=1, run_id='generation', tasks=None, continue_run=False)
            with self.assertRaisesRegex(RuntimeError, 'three consecutive'):
                parallel.run(args)
            self.assertEqual(seen, ['PROBE0', 'PROBE1', 'PROBE2'])
            retained = {name: base.sha256(output / name / 'result.json') for name in seen}
            prior_manifest = base.sha256(output / 'manifest.json')
            args.continue_run = True
            parallel.run(args)
            self.assertEqual(seen, [t['id'] for t in tasks])
            self.assertEqual(retained, {name: base.sha256(output / name / 'result.json') for name in retained})
            event = base.read_json(output / 'operations/continuation-01/continuation.json')
            self.assertEqual(event['previous_manifest_sha256'], prior_manifest)
            self.assertEqual(event['retained_result_sha256'], retained)
            self.assertEqual(base.read_json(output / 'manifest.json')['status'], 'completed')
            metadata['workers'] = 2
            args.workers = 2
            with self.assertRaisesRegex(ValueError, 'workers'):
                parallel.run(args)


if __name__ == '__main__':
    unittest.main()
