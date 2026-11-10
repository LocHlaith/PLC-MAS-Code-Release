"""Deferred offline regression cases. No model, compiler or simulator is used."""
from __future__ import annotations

import copy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from common import baseline, canonical, digest
from context import GenerationView, coding_context, interface_rows, planner_prompt, project_task
from clarification import NO_ANSWER, contract_projection, respond, validate_questions
from capability import assess, load_profile
from interface import screen
from planning import DIMENSIONS, reuse_plan, validate_plan
import runner

QUESTION = '''# Sample
When the trigger rises, retain the sampled value until reset.
Reset takes priority over capture in the same call.
## Interface
| Direction | Name | Type | Meaning |
| --- | --- | --- | --- |
| input | `Trigger` | `BOOL` | Capture request |
| input | `Reset` | `BOOL` | Clear retained value |
| input | `Sample` | `DINT` | Source value |
| output | `Stored` | `DINT` | Retained value |
'''
ENVIRONMENT = 'Input history initially starts FALSE; each call advances one logical interval.'


def example_plan():
    anchor = dict(source='question', quote='Reset takes priority over capture in the same call.')
    return dict(interface=[{k: r[k] for k in ('direction', 'name', 'type')} for r in interface_rows(QUESTION)],
                steps=['Compute the event and the retained value from the sampled inputs.'],
                decisions=[dict(dimension=d, status='not_applicable', choice='No additional choice.',
                                reason='This synthetic fixture exercises schema boundaries.', alternative='',
                                distinguishing_trace='', anchors=[]) for d in sorted(DIMENSIONS)],
                scenarios=[dict(inputs='Trigger and reset rise together.', expected='Reset has priority.', anchors=[anchor]),
                           dict(inputs='Release reset without a new event.', expected='No capture is requested.', anchors=[anchor])], questions=[])


class InformationBoundaries(unittest.TestCase):
    def test_hidden_projection_does_not_read_private_fields(self):
        class PublicOnly(dict):
            def __getitem__(self, key):
                if key not in ('prompt', 'prompt_sha256'):
                    raise AssertionError('Private field read: ' + key)
                return super().__getitem__(key)
        task = PublicOnly(prompt=QUESTION, prompt_sha256=digest(QUESTION))
        self.assertEqual(set(project_task(task, False)), {'prompt', 'prompt_sha256'})

    def test_visible_projection_is_disabled(self):
        task = dict(prompt=QUESTION, prompt_sha256=digest(QUESTION), formal_specification=dict(
            version='x', semantics='x', conventions=[], properties=[], test_cases='PRIVATE_SENTINEL'), interpretation='PRIVATE_SENTINEL')
        with self.assertRaisesRegex(ValueError, 'hidden'):
            project_task(task, True)

    def test_inference_requires_alternative_and_trace(self):
        plan = example_plan()
        plan['decisions'][0].update(status='inferred', anchors=[dict(source='question', quote='When the trigger rises, retain the sampled value until reset.')])
        with self.assertRaisesRegex(ValueError, 'alternative'):
            validate_plan(plan, GenerationView(QUESTION, ENVIRONMENT, 'Platform context.', None), 'evidence')

    def test_fabricated_or_hidden_quote_is_rejected(self):
        view = GenerationView(QUESTION, ENVIRONMENT, 'Platform context.', None)
        for source, quote in [('question', 'This quotation is absent from the task.'), ('formal', QUESTION)]:
            plan = example_plan()
            plan['scenarios'][0]['anchors'] = [dict(source=source, quote=quote)]
            with self.assertRaisesRegex(ValueError, 'Anchor'):
                validate_plan(plan, view, 'evidence')

    def test_missing_dimension_and_weakened_interface_are_rejected(self):
        view = GenerationView(QUESTION, ENVIRONMENT, 'Platform context.', None)
        plan = example_plan()
        plan['decisions'].pop()
        with self.assertRaisesRegex(ValueError, 'dimension'):
            validate_plan(plan, view, 'evidence')
        plan = example_plan()
        plan['interface'][2]['type'] = 'INT'
        with self.assertRaisesRegex(ValueError, 'interface'):
            validate_plan(plan, view, 'evidence')

    def test_off_mode_preserves_parent_context(self):
        view = GenerationView(QUESTION, ENVIRONMENT, 'Exact inherited context.\n', None)
        self.assertEqual(coding_context(view, None, 'off'), view.platform)


class PlatformAndInterface(unittest.TestCase):
    def test_variant_prose_is_not_an_interface_conflict(self):
        profile = dict(id='fixture', template_sha256='fixture', variant_probe='fixture')
        question = QUESTION + '\nDo not use VARIANT for implementation.\n'
        self.assertEqual(assess(question, profile)['status'], 'no_known_conflict')
        question = QUESTION.replace('`Sample` | `DINT`', '`Sample` | `VARIANT`')
        self.assertEqual(assess(question, profile)['status'], 'unsupported_platform')
        self.assertEqual(assess(question + '\n**Data type `VARIANT`**\n', profile)['status'], 'no_known_conflict')

    def test_profile_cannot_silently_change_template(self):
        config = dict(codesys_profile='fixture', codesys_executable='fixture', codesys_template='changed')
        profile = dict(codesys_profile='fixture', codesys_executable='fixture', files={}, template_sha256='original')
        with patch.object(baseline, 'read_json', return_value=profile), patch.object(baseline, 'sha256', return_value='different'):
            with self.assertRaisesRegex(ValueError, 'template'):
                load_profile(config)

    def test_screen_rejects_narrowing_without_changing_code(self):
        artifact = dict(entry_point='SampleBlock', pous=[dict(name='SampleBlock', declaration='''FUNCTION_BLOCK SampleBlock
VAR_INPUT
Trigger, Reset : BOOL;
Sample : INT;
END_VAR
VAR_OUTPUT
Stored : DINT;
END_VAR''')])
        original = copy.deepcopy(artifact)
        self.assertEqual(screen(QUESTION, artifact)['status'], 'fail')
        self.assertEqual(artifact, original)
        artifact['pous'][0]['declaration'] = artifact['pous'][0]['declaration'].replace('Sample : INT;', 'Sample : DINT;')
        self.assertEqual(screen(QUESTION, artifact)['status'], 'pass')

    def test_unsupported_task_uses_no_model_or_compiler(self):
        question = QUESTION.replace('`Sample` | `DINT`', '`Sample` | `VARIANT`')
        task = dict(id='SYNTHETIC', collection='fixture', difficulty='hard', prompt=question,
                    prompt_sha256=digest(question), evaluation_prompt_sha256='fixture', formal_specification=dict(test_cases=[]))
        config = dict(formal_specification_visible=False, capability_policy='stop_known')
        view = GenerationView(question, ENVIRONMENT, 'Platform context.', None)
        profile = dict(id='fixture', template_sha256='fixture', variant_probe='fixture')
        with tempfile.TemporaryDirectory() as temporary, patch.object(runner, 'build_view', return_value=(view, {})), \
                patch.object(runner, 'generate_plan') as planner, patch.object(baseline, 'generate') as coder, \
                patch.object(baseline, 'compile_solution') as compiler:
            record = runner.run_task(task, Path(temporary) / 'task', config, None, Path(temporary), profile)
            self.assertEqual(record['status'], 'unsupported_platform')
            planner.assert_not_called()
            coder.assert_not_called()
            compiler.assert_not_called()


def example_question():
    return dict(id='Q1', topic='reset_priority', question='Does Reset consume a coincident Trigger edge?',
                alternatives=['Consume the edge.', 'Queue the edge until reset ends.'],
                default_assumption='Consume the edge.',
                anchor=dict(source='question', quote='Reset takes priority over capture in the same call.'))


class ClarificationBoundaries(unittest.TestCase):
    def test_no_answer_never_reads_bank_or_private_task_fields(self):
        class Unreadable(dict):
            def __getitem__(self, key):
                raise AssertionError('Private task field accessed: ' + key)
        with patch('clarification.load_bank', side_effect=AssertionError('Bank was read')):
            result = respond(Unreadable(), [example_question()], 'no_answer')
        self.assertEqual(result['answered'], 0)
        self.assertEqual(result['transcript'][0]['answer'], NO_ANSWER)
        self.assertEqual(result['routing'][0]['disposition'], 'withheld')

    def test_empty_questions_disclose_nothing(self):
        with patch('clarification.load_bank', side_effect=AssertionError('Bank was read')):
            self.assertEqual(respond({}, [], 'answered')['transcript'], [])

    def test_question_bounds_and_public_anchors(self):
        view = GenerationView(QUESTION, ENVIRONMENT, 'Platform context.', None)
        validate_questions([example_question()], view)
        questions = [dict(example_question(), id='Q' + str(i)) for i in range(1, 5)]
        with self.assertRaisesRegex(ValueError, 'three'):
            validate_questions(questions, view)
        with self.assertRaisesRegex(ValueError, 'one question per topic'):
            validate_questions(questions[:2], view)
        question = example_question()
        question['anchor']['quote'] = 'Not actually in the provided context.'
        with self.assertRaisesRegex(ValueError, 'anchor'):
            validate_questions([question], view)

    def test_routing_scope_and_disclosure_allowlist(self):
        task = dict(id='FIXTURE', prompt_sha256=digest(QUESTION), formal_specification=dict(
            version='fixture', semantics='fixture', conventions='fixture', properties=[], interpretation={}))
        entry = dict(id='FIXTURE/reset_priority', task_id='FIXTURE', topic='reset_priority', match_terms=[['Reset']],
                     answer='Reset consumes the coincident trigger.', prompt_sha256=task['prompt_sha256'],
                     contract_sha256=digest(canonical(contract_projection(task))), provenance='PRIVATE_SENTINEL')
        bank = dict(entries=[entry])
        result = respond(task, [example_question()], 'answered', bank)
        self.assertEqual(result['answered'], 1)
        self.assertNotIn('PRIVATE_SENTINEL', str(result['transcript']))
        self.assertEqual(set(result['transcript'][0]), {'id', 'question', 'status', 'answer'})
        wrong = dict(example_question(), topic='timer_boundary')
        self.assertEqual(respond(task, [wrong], 'answered', bank)['answered'], 0)
        wrong = dict(example_question(), question='What does ResetCount mean?')
        self.assertEqual(respond(task, [wrong], 'answered', bank)['answered'], 0)
        task['formal_specification']['conventions'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'frozen'):
            respond(task, [example_question()], 'answered', bank)

    def test_reused_planner_excludes_other_arm_candidate(self):
        view = GenerationView(QUESTION, ENVIRONMENT, 'Platform context.', None)
        plan = example_plan()
        plan['questions'] = [example_question()]
        with tempfile.TemporaryDirectory() as temporary:
            task = Path(temporary) / 'source'
            source = task / 'planning'
            source.mkdir(parents=True)
            for name, value in [('plan.json', plan), ('response.json', plan),
                                ('sources.json', view.sources()), ('source-hashes.json', view.hashes())]:
                baseline.write_json(source / name, value)
            (source / 'instruction.txt').write_text(planner_prompt(view, 'evidence'), encoding='utf-8')
            (source / 'events.jsonl').write_text('', encoding='utf-8')
            baseline.write_json(source / 'generation.json', dict(status='pass', source_hashes=view.hashes(),
                                plan_sha256=baseline.sha256(source / 'plan.json')))
            (task / 'attempt-00').mkdir()
            (task / 'attempt-00/solution.json').write_text('PRIVATE_OTHER_ARM_CODE', encoding='utf-8')
            destination = Path(temporary) / 'reused'
            copied, record = reuse_plan(source, destination, view, 'evidence')
            self.assertEqual(copied, plan)
            self.assertEqual(record['reused_from'], source.as_posix())
            self.assertFalse((destination / 'solution.json').exists())
            self.assertNotIn('PRIVATE_OTHER_ARM_CODE', coding_context(view, copied, 'evidence', []))
            (source / 'plan.json').write_text('{}', encoding='utf-8')
            with self.assertRaises(ValueError):
                reuse_plan(source, Path(temporary) / 'tampered', view, 'evidence')


if __name__ == '__main__':
    unittest.main()
