"""Check continuation admission, retained artifacts and active-worker handoff."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import recovery
from runner import baseline as base
from test_parallel import saved, task


class RecoveryTests(unittest.TestCase):
    def fixture(self, root):
        folder, output = root / 'batch', root / 'run'
        job = dict(id='condition', source='run', functional='functional',
                   task_ids=['CP-001', 'CP-002', 'CP-003'],
                   stages=dict(generation=dict(status='failed')))
        manifest = dict(status='running', jobs=[job])
        base.write_json(output / 'manifest.json', dict(status='failed', pid=None))
        base.write_json(output / 'CP-001/result.json', saved(task(1)))
        candidate = output / 'CP-001/attempt-00/solution.json'
        base.write_json(candidate, dict(entry_point='RetainedCandidate'))
        generation = dict(status='generation_error', turn_completed=False, usage=None, tool_calls=0)
        record = saved(task(2), 'infrastructure_error')
        record['attempts'] = [dict(attempt=0, generation=generation)]
        base.write_json(output / 'CP-002/result.json', record)
        base.write_json(output / 'CP-002/attempt-00/generation.json', generation)
        base.write_json(folder / 'manifest.json', manifest)
        return folder, output, job, manifest

    def test_unsubmitted_task_is_archived_and_all_unstarted_tasks_are_queued(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder, output, job, manifest = self.fixture(root)
            kept = {path: path.read_bytes() for path in (output / 'CP-001').rglob('*') if path.is_file()}
            interrupted = (output / 'CP-002/result.json').read_bytes()
            with patch.object(recovery, 'ROOT', root), patch.object(recovery.experiment, 'summarize'):
                pending = recovery.prepare_tasks(folder, manifest, job, ['CP-002'])
            self.assertEqual(pending, ['CP-002', 'CP-003'])
            self.assertEqual(job['stages'], {})
            self.assertFalse((output / 'CP-002').exists())
            archived = list(folder.glob('operations/*/condition/tasks/CP-002/result.json'))
            self.assertEqual(len(archived), 1)
            self.assertEqual(archived[0].read_bytes(), interrupted)
            self.assertEqual(kept, {path: path.read_bytes() for path in (output / 'CP-001').rglob('*') if path.is_file()})
            self.assertEqual(base.read_json(output / 'summary.json')['completed_tasks'], 1)
            self.assertEqual(base.read_json(output / 'summary.json')['infrastructure_errors'], 0)

    def test_response_candidate_usage_and_compilation_require_inspection(self):
        for kind in ('response', 'candidate', 'usage', 'compiler'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                folder, output, job, manifest = self.fixture(root)
                attempt = output / 'CP-002/attempt-00'
                if kind == 'response':
                    (attempt / 'response.json').write_text('a model response', encoding='utf-8')
                elif kind == 'candidate':
                    base.write_json(attempt / 'solution.json', {})
                elif kind == 'compiler':
                    base.write_json(attempt / 'codesys/result.json', dict(status='pass'))
                else:
                    generation = base.read_json(attempt / 'generation.json')
                    generation['usage'] = dict(input_tokens=10, output_tokens=1)
                    base.write_json(attempt / 'generation.json', generation)
                    record = base.read_json(output / 'CP-002/result.json')
                    record['attempts'][0]['generation'] = generation
                    base.write_json(output / 'CP-002/result.json', record)
                with patch.object(recovery, 'ROOT', root), self.assertRaises(ValueError):
                    recovery.prepare_tasks(folder, manifest, job, ['CP-002'])
                self.assertTrue((output / 'CP-002/result.json').exists())
                self.assertFalse((folder / 'operations').exists())

    def test_selection_is_validated_before_any_directory_moves(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder, output, job, manifest = self.fixture(root)
            with patch.object(recovery, 'ROOT', root), self.assertRaises(ValueError):
                recovery.prepare_tasks(folder, manifest, job, ['CP-002', 'CP-001'])
            self.assertTrue((output / 'CP-002/result.json').exists())
            self.assertFalse((folder / 'operations').exists())

    def test_paths_cannot_escape_the_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(recovery, 'ROOT', root), self.assertRaises(ValueError):
                recovery.workspace_path('../outside')

    def test_functional_evidence_prevents_generation_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder, output, job, manifest = self.fixture(root)
            (root / 'functional').mkdir()
            with patch.object(recovery, 'ROOT', root), self.assertRaises(ValueError):
                recovery.prepare_tasks(folder, manifest, job, ['CP-002'])
            self.assertTrue((output / 'CP-002/result.json').exists())

    def test_active_condition_finishes_before_it_is_adopted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder, output, job, manifest = self.fixture(root)
            active = dict(id='active', source='active', stages={})
            manifest['jobs'].append(active)
            base.write_json(root / 'active/manifest.json', dict(status='running', pid=123))

            def finish(seconds):
                self.assertEqual(base.read_json(folder / 'status.json')['phase'], 'waiting_for_condition')
                self.assertNotIn('generation', active['stages'])
                base.write_json(root / 'active/manifest.json', dict(status='completed', pid=123, finished_at='finished'))

            with patch.object(recovery, 'ROOT', root), \
                    patch.object(recovery.parallel, 'process_alive', side_effect=[True, False]), \
                    patch.object(recovery.time, 'sleep', side_effect=finish) as sleep, \
                    patch.object(recovery.experiment, 'run_stage', return_value=dict(status='completed')) as stage, \
                    patch.object(recovery.experiment, 'summarize'):
                recovery.finish_active_conditions(folder, manifest, 'condition')
            sleep.assert_called_once_with(5)
            stage.assert_called_once()
            self.assertEqual(active['stages']['generation']['status'], 'completed')
            self.assertEqual(job['stages']['generation']['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
