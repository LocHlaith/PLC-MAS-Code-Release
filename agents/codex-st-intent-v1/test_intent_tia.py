"""Offline TIA boundary and orchestration checks; external calls are simulated."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit
from capability import assess, load_profile
from common import AGENT, ROOT, baseline, canonical, digest, tia_backend
from clarification import contract_projection
from context import build_view, coding_context, project_task
from interface import screen
import runner
from test_agent import QUESTION, example_plan, example_question


def artifact():
    return dict(entry_point='SampleBlock', duts=[], notes='', pous=[dict(
        name='SampleBlock', kind='function_block', implementation='#Stored := #Sample;',
        declaration='FUNCTION_BLOCK "SampleBlock"\nVERSION : 0.1\nVAR_INPUT\n'
                    '"Trigger", Reset : Bool;\nSample : DInt;\nEND_VAR\nVAR_OUTPUT\nStored : DInt;\nEND_VAR')])


class TiaBoundaries(unittest.TestCase):
    def test_six_configs_keep_provider_budget_and_answer_conditions(self):
        for path in (AGENT / 'tia/configs').glob('*.json'):
            config = baseline.read_json(path)
            source = baseline.read_json(ROOT / ('agents/codex-st-compile-v1/tia/configs/' + config['model'] + '.json'))
            self.assertEqual(config['platform'], 'tia')
            for name in ('model', 'reasoning_effort', 'authentication', 'max_repairs', 'codex_executable', 'output_schema'):
                self.assertEqual(config.get(name), source.get(name), name)
            self.assertIs(config['formal_specification_visible'], False)
            self.assertEqual(config['clarification_policy'], 'answered' if path.name.startswith('answered-') else 'no_answer')
            self.assertEqual(runner.check_config(config)['platform'], 'tia')
        self.assertEqual(len(list((AGENT / 'tia/configs').glob('*.json'))), 6)

    def test_all_questions_use_only_tia_public_context(self):
        config = baseline.read_json(AGENT / 'tia/configs/no-answer-gpt-6.1-sol.json')
        count = 0
        for collection in config['collections']:
            for task in baseline.read_json(ROOT / 'datasets' / collection / 'tasks.json'):
                for visible in (False,):
                    projected = project_task(task, visible)
                    view, selection = build_view(projected, visible, 'tia')
                    self.assertEqual(selection['platform'], 'tia')
                    self.assertIn('# Siemens SCL generation guidance', view.platform)
                    self.assertNotIn('# CODESYS generation guidance', view.platform)
                    self.assertEqual(view.formal is not None, visible)
                    self.assertNotIn('test_cases', projected.get('formal_specification', {}))
                    content = coding_context(view, {}, 'evidence')
                    self.assertIn('inherited Siemens SCL guidance', content)
                    self.assertNotIn('inherited CODESYS guidance', content)
                count += 1
        self.assertEqual(count, 50)

    def test_variant_is_not_rejected_by_codesys_rule(self):
        config = baseline.read_json(AGENT / 'tia/configs/no-answer-gpt-6.1-sol.json')
        profile = load_profile(config)
        self.assertEqual(assess(QUESTION.replace('DINT', 'VARIANT'), profile)['status'], 'no_known_conflict')

    def test_changed_template_and_cpu_are_rejected(self):
        config = baseline.read_json(AGENT / 'tia/configs/no-answer-gpt-6.1-sol.json')
        with patch.object(baseline, 'sha256', return_value='changed'):
            with self.assertRaisesRegex(ValueError, 'template'):
                load_profile(config)
        config['tia_cpu'] = 'another CPU'
        with self.assertRaisesRegex(ValueError, 'tia_cpu'):
            load_profile(config)

    def test_scl_quoted_names_and_string_capacity(self):
        original = artifact()
        question = QUESTION.replace('`Sample` | `DINT`', '`Sample` | `STRING(40)`')
        solution = deepcopy(original)
        solution['pous'][0]['declaration'] = solution['pous'][0]['declaration'].replace('Sample : DInt;', '"Sample" : String[40];')
        self.assertEqual(screen(question, solution, 'tia')['status'], 'pass')
        solution['pous'][0]['declaration'] = solution['pous'][0]['declaration'].replace('String[40]', 'String[20]')
        self.assertEqual(screen(question, solution, 'tia')['status'], 'fail')
        self.assertEqual(original, artifact())

    def test_unknown_interface_is_not_an_invented_compiler_failure(self):
        self.assertEqual(screen('An interface expressed only in prose.', artifact(), 'tia')['status'], 'not_screened')

    def test_coder_off_context_is_identical_to_inherited_tia(self):
        projected = dict(prompt=QUESTION, prompt_sha256=digest(QUESTION))
        view, _ = build_view(projected, False, 'tia')
        self.assertEqual(coding_context(view, None, 'off'), tia_backend().select_context(QUESTION)[0])


class TiaTaskLoop(unittest.TestCase):
    def exercise(self, visible=False, schema=True, invalid_plan=False, mode='evidence', repair=False, paired=False):
        config = baseline.read_json(AGENT / 'tia/configs/no-answer-gpt-6.1-sol.json')
        config.update(formal_specification_visible=visible, output_schema=schema, planning_mode=mode)
        task = dict(id='SYNTHETIC', collection='fixture', difficulty='easy', prompt=QUESTION,
                    prompt_sha256=digest(QUESTION), evaluation_prompt_sha256='private',
                    formal_specification=dict(version='test', semantics='scan', conventions=[],
                        properties=[], interpretation={}, test_cases=[dict(id='PRIVATE_SENTINEL', inputs='PRIVATE_INPUT')]))
        profile = load_profile(config)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / 'evaluation/results/codex-st-intent-v1/fixture/tia-portal/generation'
            folder.mkdir(parents=True)
            (root / 'evaluation/solution.schema.json').write_bytes((ROOT / 'evaluation/solution.schema.json').read_bytes())
            calls, compiled = [], []

            def execute(command, cwd, env, stdout, stderr, timeout, input_text=None):
                calls.append(input_text)
                self.assertNotIn('PRIVATE_SENTINEL', input_text)
                self.assertNotIn('PRIVATE_INPUT', input_text)
                self.assertIn('model_providers.openai_https.supports_websockets=false', command)
                value = example_plan() if stdout.parent.name == 'planning' else artifact()
                if paired and stdout.parent.name == 'planning':
                    value['questions'] = [example_question()]
                elif paired and len(calls) == 2:
                    value['notes'] = 'OTHER_ARM_CANDIDATE_SENTINEL'
                if invalid_plan and stdout.parent.name == 'planning':
                    value['interface'] = []
                baseline.write_json(stdout.parent / 'response.json', value)
                stdout.write_text(json.dumps(dict(type='thread.started', thread_id='call-' + str(len(calls)))) + '\n' +
                                  json.dumps(dict(type='turn.completed', usage=dict(input_tokens=10, cached_input_tokens=0, output_tokens=5))) + '\n', encoding='utf-8')
                stderr.write_text('', encoding='utf-8')
                return dict(status='completed', exit_code=0, elapsed_seconds=1)

            def compile_solution(solution, output, settings):
                self.assertEqual(output.name, 'tia')
                compiled.append(solution)
                status = 'compile_error' if repair and len(compiled) < 3 else 'pass'
                result = dict(status=status, solution_sha256=baseline.sha256(solution), messages=[], error_count=int(status != 'pass'))
                baseline.write_json(output / 'result.json', result)
                return result

            with patch.object(baseline, 'execute', side_effect=execute), \
                    patch.object(baseline, 'codex_environment', return_value={}), \
                    patch.object(baseline, 'compile_solution', side_effect=compile_solution):
                record = runner.run_task(task, folder / task['id'], config, None, root, profile)
            self.assertEqual(record['status'], 'compiled', record)
            self.assertEqual(len(calls), (0 if mode == 'off' else 1) + (3 if repair else 1))
            if invalid_plan:
                self.assertEqual(record['planning']['status'], 'invalid_plan')
            config['collections'] = ['fixture']
            baseline.write_json(root / 'datasets/fixture/tasks.json', [task])
            baseline.write_json(folder / 'manifest.json', dict(agent=runner.AGENT_ID, status='completed', config=config,
                files={}, task_ids=[task['id']]))
            baseline.write_json(folder / 'summary.json', runner.summarize([record], 1))
            with patch.object(audit, 'ROOT', root), patch.object(audit, 'load_profile', return_value=profile):
                result = audit.audit(folder)
            self.assertEqual(result['status'], 'pass', result['findings'])
            self.assertEqual(result['invocations'], len(calls))
            if paired:
                answered = dict(config, clarification_policy='answered',
                                results_directory='evaluation/results/codex-st-intent-v1/answered')
                target = root / answered['results_directory'] / 'tia-portal/generation'
                target.mkdir(parents=True)
                answer = 'Reset consumes the coincident Trigger edge.'
                bank = dict(entries=[dict(id='SYNTHETIC/reset_priority', task_id=task['id'], topic='reset_priority',
                    match_terms=[['Reset']], answer=answer, prompt_sha256=task['prompt_sha256'],
                    contract_sha256=digest(canonical(contract_projection(task))), provenance='PRIVATE_BANK_SENTINEL')])
                with patch.object(baseline, 'execute', side_effect=execute), \
                        patch.object(baseline, 'codex_environment', return_value={}), \
                        patch.object(baseline, 'compile_solution', side_effect=compile_solution), \
                        patch('clarification.load_bank', return_value=bank):
                    response = runner.run_task(task, target / task['id'], answered, None, root, profile, folder)
                    self.assertEqual(response['status'], 'compiled', response)
                    self.assertEqual(len(calls), 3, 'One shared planner and two independent coder calls')
                    self.assertEqual(response['clarification']['answered'], 1)
                    self.assertIn(answer, calls[-1])
                    self.assertNotIn('PRIVATE_BANK_SENTINEL', calls[-1])
                    self.assertNotIn('OTHER_ARM_CANDIDATE_SENTINEL', calls[-1])
                    self.assertEqual((target / task['id'] / 'planning/transport.json').read_bytes(),
                                     (folder / task['id'] / 'planning/transport.json').read_bytes())
                    baseline.write_json(target / 'manifest.json', dict(agent=runner.AGENT_ID, status='completed', config=answered,
                        files={}, task_ids=[task['id']], planning_source=folder.relative_to(root).as_posix()))
                    summary = runner.summarize([response], 1)
                    baseline.write_json(target / 'summary.json', summary)
                    self.assertEqual(summary['model_invocations'], 1)
                    self.assertEqual(summary['logical_model_calls'], 2)
                    self.assertEqual(summary['executed_token_usage']['input_tokens'], 10)
                    self.assertEqual(summary['token_usage']['input_tokens'], 20)
                    with patch.object(audit, 'ROOT', root), patch.object(runner, 'ROOT', root), \
                            patch.object(audit, 'load_profile', return_value=profile):
                        paired_audit = audit.audit(target)
                    self.assertEqual(paired_audit['status'], 'pass', paired_audit['findings'])
                    # A changed copied transport must invalidate the paired evidence.
                    copied = target / task['id'] / 'planning/transport.json'
                    copied.write_text('{}', encoding='utf-8')
                    with patch.object(audit, 'ROOT', root), patch.object(runner, 'ROOT', root), \
                            patch.object(audit, 'load_profile', return_value=profile):
                        self.assertEqual(audit.audit(target)['status'], 'fail')
            # Audit must detect changed invocation transport, not just prompts.
            directory = folder / task['id'] / 'attempt-00'
            transport = baseline.read_json(directory / 'transport.json')
            transport['overrides']['model_provider'] = 'wrong'
            baseline.write_json(directory / 'transport.json', transport)
            with patch.object(audit, 'ROOT', root), patch.object(audit, 'load_profile', return_value=profile):
                self.assertEqual(audit.audit(folder)['status'], 'fail')

    def test_hidden_schema_modes_reconstruct_both_calls(self):
        for visible in (False,):
            for schema in (False, True):
                with self.subTest(visible=visible, schema=schema):
                    self.exercise(visible=visible, schema=schema)

    def test_plan_stays_fixed_with_two_repairs_and_four_calls(self):
        self.exercise(repair=True)

    def test_answered_reuses_transport_without_another_planner_call(self):
        self.exercise(paired=True)

    def test_invalid_plan_falls_back_without_retry(self):
        self.exercise(invalid_plan=True)

    def test_off_mode_uses_one_initial_call(self):
        self.exercise(mode='off')


if __name__ == '__main__':
    unittest.main()
