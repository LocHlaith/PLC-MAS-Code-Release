"""Regression checks for context separation, attempt accounting and queue progress."""
from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import context
import experiment
import runner
from audit import audit
from runner import baseline


def solution():
    return dict(entry_point='FB_Probe', notes='', duts=[], pous=[dict(name='FB_Probe', kind='function_block',
                declaration='FUNCTION_BLOCK FB_Probe\nVAR_OUTPUT\nValue : BOOL;\nEND_VAR', implementation='Value := TRUE;')])


class ContextTests(unittest.TestCase):
    def test_selection_accepts_only_question_and_is_stable(self):
        first = context.select_context('Process an ARRAY[*] OF LREAL and a STRING(40).')
        self.assertEqual(first, context.select_context('Process an ARRAY[*] OF LREAL and a STRING(40).'))
        self.assertEqual([c['id'] for c in first[1]['cards']], ['strings', 'arrays', 'numeric_types'])
        with self.assertRaises(TypeError):
            context.select_context(dict(prompt='public', formal_specification='private'))

    def test_task_ids_do_not_select_examples(self):
        text, record = context.select_context('CP-018 PC-007 LP-012')
        self.assertEqual(record['cards'], [])
        self.assertNotIn('CP-018', text)

    def test_every_question_fits_budget_and_has_no_task_specific_card(self):
        for collection in ('course_public', 'library_primitives', 'process_control'):
            for task in baseline.read_json(context.ROOT / 'datasets' / collection / 'tasks.json'):
                text, record = context.select_context(task['prompt'])
                self.assertLessEqual(len(text), 14000)
                self.assertEqual(record['question_sha256'], task['prompt_sha256'])
                self.assertNotIn(task['id'], text)

    def test_provider_conditions_match_baseline(self):
        for model in experiment.MODELS:
            original = baseline.read_json(context.ROOT / ('evaluation/config.codesys.' + model + '.json'))
            config = baseline.read_json(context.AGENT / 'configs' / (model + '.json'))
            for key in original:
                if key != 'results_directory':
                    self.assertEqual(config[key], original[key], (model, key))
            runner.check_config(config)


class InvocationTests(unittest.TestCase):
    def invoke(self, directory, visible=False, previous=None, event=None):
        config = baseline.read_json(context.AGENT / 'configs/gpt-6.1-sol.json')
        config['formal_specification_visible'] = visible
        task = dict(prompt='Implement a BOOL output.', prompt_sha256=context.digest('Implement a BOOL output.'),
                    formal_specification=dict(private_marker='TEST_ORACLE_SECRET'))
        attempt = directory / 'CP-TEST' / 'attempt-00'
        attempt.mkdir(parents=True)
        runtime = directory / 'runtime'
        runtime.mkdir()
        seen = []

        def execute(args, cwd, env, stdout, stderr, timeout, input_text=None):
            seen.append(input_text)
            events = [dict(type='thread.started', thread_id='probe-thread')]
            if event:
                events.append(event)
            events.append(dict(type='turn.completed', usage=dict(input_tokens=11, cached_input_tokens=0, output_tokens=4)))
            stdout.write_text('\n'.join(json.dumps(e) for e in events) + '\n', encoding='utf-8')
            stderr.write_text('', encoding='utf-8')
            baseline.write_json(attempt / 'response.json', solution())
            return dict(status='completed', exit_code=0, elapsed_seconds=0)

        with patch.object(baseline, 'execute', side_effect=execute), \
                patch.object(baseline, 'codex_environment', return_value={}), \
                patch.object(baseline, 'formal_context', return_value='VISIBLE_SPECIFICATION_ONLY\n'), \
                patch.object(baseline, 'compile_solution') as compile_call:
            result = runner.make_generator(baseline.generate)(task, attempt, previous, config, None, runtime)
            compile_call.assert_not_called()
        self.assertEqual(len(seen), 1)
        self.assertNotIn('TEST_ORACLE_SECRET', seen[0])
        return result, seen[0], attempt

    def test_hidden_specification_and_no_extra_model_call(self):
        with tempfile.TemporaryDirectory() as temp:
            result, prompt, attempt = self.invoke(Path(temp))
            self.assertEqual(result['status'], 'pass')
            self.assertNotIn('VISIBLE_SPECIFICATION_ONLY', prompt)
            self.assertFalse((attempt / 'specification.md').exists())
            self.assertEqual(baseline.read_json(attempt / 'solution.json'), solution())

    def test_visible_specification_and_same_task_repair_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            previous = dict(solution=solution(), feedback='SAME_TASK_COMPILER_ERROR')
            result, prompt, _ = self.invoke(Path(temp), True, previous)
            self.assertEqual(result['status'], 'pass')
            self.assertIn('VISIBLE_SPECIFICATION_ONLY', prompt)
            self.assertIn(json.dumps(previous), prompt)

    def test_started_tool_activity_rejects_attempt(self):
        with tempfile.TemporaryDirectory() as temp:
            result, _, _ = self.invoke(Path(temp), event=dict(type='item.started', item=dict(type='command_execution')))
            self.assertEqual(result['status'], 'generation_error')
            self.assertEqual(result['tool_event_count'], 1)

    def test_artifact_error_is_not_replaced_by_hidden_repair(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            attempt = root / 'attempt'
            attempt.mkdir()
            original_result = dict(status='artifact_error', error='Malformed JSON')
            def original(*args):
                (attempt / 'events.jsonl').write_text('', encoding='utf-8')
                return deepcopy(original_result)
            with patch.object(baseline, 'compile_solution') as compile_call:
                result = runner.make_generator(original)(dict(prompt='BOOL'), attempt, None, {}, None, root)
                self.assertEqual(result['status'], 'artifact_error')
                compile_call.assert_not_called()


class QueueTests(unittest.TestCase):
    def test_failed_condition_advances_and_tests_wait_for_all_generation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'batch'
            folder.mkdir()
            jobs = []
            for index in range(6):
                config = 'config-%d.json' % index
                baseline.write_json(root / config, dict(max_repairs=2, generation_timeout_seconds=1, compiler_timeout_seconds=1))
                jobs.append(dict(id=str(index), config=config, source='run-%d' % index,
                                 functional='test-%d' % index, task_ids=['probe'], stages={}))
            manifest = dict(status='prepared', jobs=jobs, files={}, qualifications={}, functional_contract_profile='current')
            baseline.write_json(folder / 'manifest.json', manifest)
            seen = []
            def stage(folder, job, kind, arguments, timeout):
                seen.append((kind, job['id']))
                if kind == 'generation':
                    failed = job['id'] == '0'
                    baseline.write_json(root / job['source'] / 'manifest.json', dict(status='failed' if failed else 'completed'))
                    return dict(status='failed' if failed else 'completed', exit_code=1 if failed else 0)
                if kind == 'functional':
                    self.assertEqual(sum(k == 'generation' for k, _ in seen), 6)
                    self.assertIn('--allow-partial', arguments)
                return dict(status='completed', exit_code=0)
            with patch.object(experiment, 'ROOT', root), patch.object(experiment, 'worker_lock', return_value=nullcontext()), \
                    patch.object(experiment, 'run_stage', side_effect=stage), patch.object(experiment, 'summarize'), \
                    patch.object(experiment, 'close_stopped_run'):
                experiment.run_batch(folder)
            self.assertEqual([i for kind, i in seen if kind == 'generation'], [str(i) for i in range(6)])
            self.assertEqual([i for kind, i in seen if kind == 'functional'], [str(i) for i in range(6)])
            self.assertEqual(baseline.read_json(folder / 'status.json')['status'], 'completed_with_errors')

    def test_existing_baseline_output_is_rejected(self):
        config = baseline.read_json(context.AGENT / 'configs/gpt-6.1-sol.json')
        config['results_directory'] = 'evaluation/results/codex-0.166.0'
        with self.assertRaises(ValueError):
            runner.check_config(config)

    def test_frozen_input_changes_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'input.txt'
            path.write_text('changed', encoding='utf-8')
            with self.assertRaises(ValueError):
                experiment.verify_inputs(dict(files={str(path): 'incorrect-hash'}, qualifications={}))


class AuditTests(unittest.TestCase):
    def test_audit_reconstructs_both_visibilities_repairs_and_detects_tampering(self):
        for visible in (False, True):
            with self.subTest(visible=visible), tempfile.TemporaryDirectory(dir=context.ROOT / 'agents') as temp:
                root = Path(temp)
                config = baseline.read_json(context.AGENT / 'configs/gpt-6.1-sol.json')
                config['formal_specification_visible'] = visible
                task = baseline.read_json(context.ROOT / 'datasets/course_public/tasks.json')[0]
                baseline.write_json(root / 'manifest.json', dict(config=config, files={}))
                previous = None
                for index in range(2):
                    directory = root / task['id'] / ('attempt-%02d' % index)
                    directory.mkdir(parents=True)
                    runtime = root / ('runtime-%d' % index)
                    runtime.mkdir()
                    def execute(args, cwd, env, stdout, stderr, timeout, input_text=None):
                        stdout.write_text(json.dumps(dict(type='thread.started', thread_id=str(index))) + '\n' +
                                          json.dumps(dict(type='turn.completed')) + '\n', encoding='utf-8')
                        stderr.write_text('', encoding='utf-8')
                        baseline.write_json(directory / 'response.json', solution())
                        return dict(status='completed', exit_code=0)
                    with patch.object(baseline, 'execute', side_effect=execute), \
                            patch.object(baseline, 'codex_environment', return_value={}):
                        runner.make_generator(baseline.generate)(task, directory, previous, config, None, runtime)
                    compiled = dict(status='compile_error' if index == 0 else 'pass',
                                    solution_sha256=baseline.sha256(directory / 'solution.json'))
                    baseline.write_json(directory / 'codesys/result.json', compiled)
                    previous = dict(solution=solution(), feedback=compiled)
                result = audit(root)
                self.assertEqual(result['status'], 'pass', result['findings'])
                self.assertEqual(result['matched_prompts'], 2)
                path = directory / 'instruction.txt'
                path.write_text(path.read_text(encoding='utf-8') + '\nUNAUTHORIZED_CONTENT', encoding='utf-8')
                self.assertEqual(audit(root)['status'], 'fail')


if __name__ == '__main__':
    unittest.main()
