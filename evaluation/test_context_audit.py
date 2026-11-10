"""Guard prompt reconstruction and tool-event review against missing evidence."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import closeout
import report
from run import ROOT, INSTRUCTION, sha256, write_json


class ContextAuditTests(unittest.TestCase):
    def fixture(self, root):
        task = dict(id='CP-001', prompt='Implement the public question.')
        config = dict(collections=['course_public'], formal_specification_visible=False)
        task_file = root / 'tasks.json'
        write_json(task_file, [task])
        paths = {'evaluation/run.py': ROOT / 'evaluation/run.py',
                 'datasets/EXECUTION_CONTRACT.md': ROOT / 'datasets/EXECUTION_CONTRACT.md',
                 'datasets/course_public/tasks.json': task_file}
        hashes = {name: sha256(path) for name, path in paths.items()}
        snapshots = {(name, hashes[name]): path for name, path in paths.items()}
        directory = root / 'generation/CP-001/attempt-00'
        directory.mkdir(parents=True)
        write_json(root / 'generation/manifest.json', dict(config=config, files=hashes,
                   task_ids=['CP-001'], formal_specification_visible=False))
        write_json(directory.parent / 'result.json', dict(attempts=[dict(attempt=0)]))
        prompt = (INSTRUCTION + '\n\n<task>\n' + task['prompt'] + '\n</task>\n\n<invocation-environment>\n'
                  + paths['datasets/EXECUTION_CONTRACT.md'].read_text(encoding='utf-8')
                  + '\n</invocation-environment>\n')
        (directory / 'instruction.txt').write_text(prompt, encoding='utf-8')
        (directory / 'task.md').write_text(task['prompt'], encoding='utf-8')
        events = [dict(type='thread.started', thread_id='unique-thread'), dict(type='turn.started'),
                  dict(type='turn.completed')]
        (directory / 'events.jsonl').write_text(''.join(json.dumps(item) + '\n' for item in events), encoding='utf-8')
        write_json(directory / 'generation.json', dict(closeout.parse_events(directory / 'events.jsonl'), status='pass'))
        return directory, snapshots

    def test_exact_prompt_rejects_private_appendix(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory, snapshots = self.fixture(root)
            with patch('closeout.ROOT', root):
                self.assertEqual(closeout.audit_condition(dict(id='condition', source='generation'), snapshots)['findings'], [])
                with open(directory / 'instruction.txt', 'a', encoding='utf-8') as stream:
                    stream.write('\nPrivate specification or previous candidate.\n')
                result = closeout.audit_condition(dict(id='condition', source='generation'), snapshots)
            self.assertTrue(any('allowed input' in finding['issue'] for finding in result['findings']))

    def test_started_tool_call_is_detected_without_completion(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory, snapshots = self.fixture(root)
            event = dict(type='item.started', item=dict(id='tool', type='command_execution', command='read private data'))
            with open(directory / 'events.jsonl', 'a', encoding='utf-8') as stream:
                stream.write(json.dumps(event) + '\n')
            with patch('closeout.ROOT', root):
                result = closeout.audit_condition(dict(id='condition', source='generation'), snapshots)
            self.assertEqual(result['tool_event_count'], 1)
            self.assertTrue(result['findings'])

    def test_task_manifest_selects_its_own_hashed_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory, snapshots = self.fixture(root)
            original = dict(closeout.read_json(root / 'tasks.json')[0], collection='course_public')
            write_json(root / 'tasks.json', [original])
            manifest = closeout.read_json(root / 'generation/manifest.json')
            name = 'datasets/course_public/tasks.json'
            manifest['files'][name] = sha256(root / 'tasks.json')
            snapshots[(name, manifest['files'][name])] = root / 'tasks.json'
            task = dict(original, prompt='Implement a different public question.')
            write_json(root / 'task-input.json', [task])
            files = dict(manifest['files'], **{name: sha256(root / 'task-input.json')})
            snapshots[(name, files[name])] = root / 'task-input.json'
            input_path = directory.parent / 'input-manifest.json'
            write_json(input_path, dict(files=files))
            manifest['task_inputs'] = {'CP-001': sha256(input_path)}
            write_json(root / 'generation/manifest.json', manifest)
            prompt = (directory / 'instruction.txt').read_text(encoding='utf-8')
            (directory / 'instruction.txt').write_text(prompt.replace(original['prompt'], task['prompt']), encoding='utf-8')
            (directory / 'task.md').write_text(task['prompt'], encoding='utf-8')
            job = dict(id='condition', source='generation')
            with patch('closeout.ROOT', root):
                self.assertEqual(closeout.audit_condition(job, snapshots)['findings'], [])
                write_json(input_path, dict(files=manifest['files']))
                with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                    closeout.audit_condition(job, snapshots)

    def test_report_checks_archived_dataset_hash(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'archive'
            task = dict(id='CP-001', collection='course_public', difficulty='easy',
                        prompt_sha256='public-hash', evaluation_prompt_sha256='archived-evaluation-hash')
            for collection in ('course_public', 'library_primitives', 'process_control'):
                write_json(archive / collection / 'tasks.json', [task] if collection == 'course_public' else [])
            source = root / 'generation'
            manifest = dict(status='completed', codex_version='codex-cli 0.166.0',
                            codex_source_revision='6ff1e1ca3b30fc8b914720681fcf5fe62e95f856',
                            config=dict(collections=['course_public']), task_ids=['CP-001'],
                            files={'datasets/course_public/tasks.json': sha256(archive / 'course_public/tasks.json')})
            write_json(source / 'manifest.json', manifest)
            write_json(source / 'CP-001/result.json', dict(task, task_id=task['id'], status='failed',
                                                         attempts=[], tests=[], elapsed_seconds=1,
                                                         generation_metrics_available=False))
            with patch('report.ROOT', root):
                self.assertEqual(report.agent_data('codesys', source, Path('archive'))[0]['completed_tasks'], 1)
                write_json(archive / 'course_public/tasks.json', [dict(task, evaluation_prompt_sha256='different')])
                with self.assertRaises(AssertionError):
                    report.agent_data('codesys', source, Path('archive'))


if __name__ == '__main__':
    unittest.main()
