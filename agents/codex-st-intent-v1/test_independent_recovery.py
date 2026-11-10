"""Check per-condition evaluation and shared native-operation ownership."""
from contextlib import contextmanager, nullcontext
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import independent_recovery as queue


def job(name, model, source=None):
    return dict(id=name, model=model, source='results/' + name, functional='tests/' + name,
                planning_source=source, config=name + '.json', run_id='generation', stages={}, task_ids=['T1'])


class IndependentQueueTests(unittest.TestCase):
    def test_ready_deepseek_is_selected_while_kimi_is_incomplete(self):
        jobs = [job('gpt', 'gpt-6.1-sol'), job('kimi', 'kimi-k3.1-pro'), job('deepseek', 'deepseek-v4-pro')]
        with patch.object(queue.recovery, 'ready', side_effect=lambda j: j['id'] != 'kimi'), \
                patch.object(queue, 'functional_complete', return_value=False):
            self.assertEqual(queue.eligible(dict(jobs=jobs), 'functional', {}, 0)['id'], 'deepseek')
            self.assertEqual(queue.eligible(dict(jobs=jobs), 'generation', {}, 0)['id'], 'kimi')
            self.assertEqual(queue.eligible(dict(jobs=jobs), 'functional', {('generation', 'kimi'): 300}, 0)['id'], 'deepseek')

    def test_answered_generation_waits_only_for_its_own_source(self):
        first, second = job('origin', 'kimi-k3.1-pro'), job('answer', 'kimi-k3.1-pro', 'results/origin')
        with patch.object(queue.recovery, 'ready', return_value=False):
            self.assertIsNone(queue.eligible(dict(jobs=[first, second]), 'generation', {('generation', 'origin'): 300}, 0))
        with patch.object(queue.recovery, 'ready', side_effect=lambda j: j is first):
            self.assertIs(queue.eligible(dict(jobs=[first, second]), 'generation', {}, 0), second)

    def test_functional_child_does_not_require_other_generations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            current = job('deepseek', 'deepseek-v4-pro')
            queue.base.write_json(root / 'batch/manifest.json', dict(jobs=[current]))
            seen = []
            with patch.object(queue, 'ROOT', root), patch.object(queue.recovery, 'ready', return_value=True), \
                    patch.object(queue.recovery, 'all_ready', side_effect=AssertionError('Global gate must not run')), \
                    patch.object(queue.recovery, 'functional_job', side_effect=lambda j: seen.append(j['id'])), \
                    patch.dict(sys.modules, {'audit': SimpleNamespace(audit=lambda source: None)}):
                queue.child_job(SimpleNamespace(batch=Path('batch'), job='deepseek', kind='functional'))
            self.assertEqual(seen, ['deepseek'])

    def test_native_compile_uses_simulator_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            current = job('kimi', 'kimi-k3.1-pro')
            queue.base.write_json(root / 'batch/manifest.json', dict(jobs=[current]))
            events = []

            @contextmanager
            def lock():
                events.append('lock')
                yield
                events.append('unlock')

            with patch.object(queue, 'ROOT', root), \
                    patch.object(queue, 'load_module', return_value=SimpleNamespace(simulator_lock=lock)), \
                    patch.object(queue.base, 'compile_solution', side_effect=lambda *a: events.append('compile')) as original, \
                    patch.object(queue.parallel, 'run_condition', side_effect=lambda args: queue.base.compile_solution('fixture')):
                queue.child_job(SimpleNamespace(batch=Path('batch'), job='kimi', kind='generation', workers=8, compiler_workers=2))
                self.assertIs(queue.base.compile_solution, original)
            self.assertEqual(events, ['lock', 'compile', 'unlock'])

    def test_existing_failed_functional_case_counts_as_complete_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            current = job('deepseek', 'deepseek-v4-pro')
            source, output = root / current['source'], root / current['functional']
            queue.base.write_json(source / 'manifest.json', dict(status='completed'))
            queue.base.write_json(source / 'T1/result.json', dict(tests=[dict(id='case')],
                attempts=[dict(attempt=0, compile=dict(status='pass'))]))
            solution = source / 'T1/attempt-00/solution.json'
            queue.base.write_json(solution, dict(entry_point='FB_Test'))
            queue.base.write_json(output / 'manifest.json', dict(status='completed', task_ids=['T1'],
                generation_manifest_sha256=queue.base.sha256(source / 'manifest.json')))
            path = output / 'T1/result.json'
            record = dict(status='completed', solution_sha256=queue.base.sha256(solution), cases=[dict(id='case', status='fail')])
            queue.base.write_json(path, record)
            with patch.object(queue, 'ROOT', root), patch.object(queue.recovery, 'ready', return_value=True):
                self.assertTrue(queue.functional_complete(current))
                record['cases'][0]['status'] = 'not_assessed'
                queue.base.write_json(path, record)
                self.assertFalse(queue.functional_complete(current))

    def test_both_workers_launch_before_waiting_and_failed_generation_does_not_cancel_tests(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'evaluation/batches/probe'
            folder.mkdir(parents=True)
            jobs = [job('deepseek', 'deepseek-v4-pro'), job('kimi', 'kimi-k3.1-pro')]
            queue.base.write_json(folder / 'manifest.json', dict(agent=queue.AGENT_ID, platform='codesys', jobs=jobs))
            events, complete = [], set()
            jobs[0]['stages']['context_audit'] = dict(status='completed')
            jobs[1]['stages']['context_audit'] = dict(status='completed')
            ticks = [0]
            children = {}

            class Process:
                def __init__(self, kind):
                    self.kind, self.pid = kind, 1 if kind == 'functional' else 2
                    self.returncode = None

                def poll(self):
                    threshold = 2 if self.kind == 'functional' else 1
                    if ticks[0] >= threshold:
                        self.returncode = 0 if self.kind == 'functional' else 1
                    return self.returncode

            def start(folder, batch, current, kind, args):
                events.append(('start', kind))
                children[kind] = Process(kind)
                return dict(job=current, kind=kind, process=children[kind], started=queue.time.monotonic(),
                            stage=dict(timeout_seconds=300))

            def finish(folder, batch, item, deadlines, delay):
                events.append(('finish', item['kind']))
                complete.add(item['kind'])
                for current in batch['jobs']:
                    current['stages']['context_audit'] = dict(status='completed')

            def select(batch, kind, deadlines, now):
                if kind in complete:
                    return None
                return batch['jobs'][0 if kind == 'functional' else 1]

            with patch.object(queue, 'ROOT', root), patch.object(queue.experiment, 'worker_lock', return_value=nullcontext()), \
                    patch.object(queue.parallel, 'process_alive', return_value=False), \
                    patch.object(queue.experiment, 'verify_inputs'), patch.object(queue.recovery, 'verify_run'), \
                    patch.object(queue.parallel, 'register_sources'), patch.object(queue, 'summarize'), \
                    patch.object(queue, 'eligible', side_effect=select), patch.object(queue, 'start_job', side_effect=start), \
                    patch.object(queue, 'finish_job', side_effect=finish), patch.object(queue.recovery, 'all_ready', return_value=True), \
                    patch.object(queue, 'functional_complete', return_value=True), \
                    patch.object(queue.time, 'sleep', side_effect=lambda seconds: ticks.__setitem__(0, ticks[0] + 1)):
                queue.run(SimpleNamespace(batch=folder, workers=8, compiler_workers=2, retry_delay=300))
            self.assertEqual(events, [('start', 'functional'), ('start', 'generation'),
                                      ('finish', 'generation'), ('finish', 'functional')])


if __name__ == '__main__':
    unittest.main()
