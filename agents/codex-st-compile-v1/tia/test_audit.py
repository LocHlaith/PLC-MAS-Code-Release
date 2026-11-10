"""Check TIA prompt auditing against the real, mocked-transport generator."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch


def load_auditor():
    name = '_compile_v1_tia_audit'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name('audit.py'))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


auditor = load_auditor()
import run as baseline


def solution():
    return dict(entry_point='FB_Probe', notes='', duts=[], pous=[dict(
        name='FB_Probe', kind='function_block',
        declaration='FUNCTION_BLOCK "FB_Probe"\nVERSION : 0.1\nVAR_OUTPUT\nValue : Bool;\nEND_VAR',
        implementation='#Value := TRUE;')])


class TiaAuditTests(unittest.TestCase):
    def test_resumed_attempts_are_audited(self):
        config = self.configuration()
        directory, _, _ = self.generate(0, config)
        directory.rename(directory.with_name('resume-01-attempt-00'))
        result = auditor.audit(self.source)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['matched_prompts'], 1)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for name in ('evaluation/tia/adapter.py', 'evaluation/solution.schema.json',
                     'datasets/EXECUTION_CONTRACT.md', 'datasets/FORMAL_SPECIFICATIONS.md'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(auditor.ROOT / name, target)
        self.source = self.root / 'run'
        self.task = dict(id='PROBE', prompt='Implement a BOOL output named Value.',
                         evaluation_prompt='PRIVATE_EVALUATOR_QUESTION',
                         formal_specification=dict(version='2.0', semantics={}, conventions={},
                             properties=['FORMAL_PROPERTY_ALLOWED'],
                             test_cases=[dict(id='T01', expected='PRIVATE_TEST_ORACLE')]))
        self.task['prompt_sha256'] = hashlib.sha256(self.task['prompt'].encode('utf-8')).hexdigest()
        baseline.write_json(self.root / 'datasets/public/tasks.json', [self.task])
        self.patches = [patch.object(auditor, 'ROOT', self.root), patch.object(baseline, 'ROOT', self.root)]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def configuration(self, visible=False, output_schema=True):
        config = dict(platform='tia', collections=['public'], formal_specification_visible=visible,
                      output_schema=output_schema, codex_executable='unused.exe', generation_timeout_seconds=10)
        baseline.write_json(self.source / 'manifest.json', dict(config=config, files={}, task_ids=['PROBE']))
        return config

    def generate(self, index, config, previous=None, malformed=False):
        directory = self.source / self.task['id'] / ('attempt-%02d' % index)
        directory.mkdir(parents=True)
        runtime = self.root / 'runtimes' / self.source.name / ('runtime-%d' % index)
        runtime.mkdir(parents=True)
        text, selection = auditor.select_context(self.task['prompt'])
        (directory / 'context.md').write_text(text, encoding='utf-8')
        baseline.write_json(directory / 'context.json', selection)
        local_config = dict(config, platform_context=(directory / 'context.md').as_posix())
        captured = []
        def execute(arguments, cwd, env, stdout, stderr, timeout, input_text=None):
            captured.append(input_text)
            events = [dict(type='thread.started', thread_id='probe-%d' % index),
                      dict(type='turn.completed', usage=dict(input_tokens=10, cached_input_tokens=0, output_tokens=4))]
            stdout.write_text('\n'.join(json.dumps(event) for event in events) + '\n', encoding='utf-8')
            stderr.write_text('', encoding='utf-8')
            if malformed:
                (directory / 'response.json').write_text('{invalid json', encoding='utf-8')
            else:
                baseline.write_json(directory / 'response.json', solution())
            return dict(status='completed', exit_code=0, elapsed_seconds=0)
        with patch.object(baseline, 'execute', side_effect=execute), \
                patch.object(baseline, 'codex_environment', return_value={}):
            generation = baseline.generate(self.task, directory, previous, local_config, None, runtime)
        self.assertEqual(len(captured), 1)
        self.assertNotIn('PRIVATE_TEST_ORACLE', captured[0])
        self.assertNotIn('PRIVATE_EVALUATOR_QUESTION', captured[0])
        self.assertEqual('FORMAL_PROPERTY_ALLOWED' in captured[0], config['formal_specification_visible'])
        if generation['status'] == 'pass':
            compiled = dict(status='compile_error' if index == 0 else 'pass',
                            solution_sha256=baseline.sha256(directory / 'solution.json'), messages=['TIA feedback'])
            baseline.write_json(directory / 'tia/result.json', compiled)
            # A foreign backend's diagnostics must never enter a TIA repair.
            baseline.write_json(directory / 'codesys/result.json', dict(messages=['FOREIGN_BACKEND_FEEDBACK']))
        return directory, generation, captured[0]

    def test_both_visibilities_and_schema_modes_use_tia_compiler_repair(self):
        for visible in (False, True):
            for schema in (False, True):
                with self.subTest(visible=visible, schema=schema):
                    self.source = self.root / ('run-%s-%s' % (visible, schema))
                    config = self.configuration(visible, schema)
                    first, _, _ = self.generate(0, config)
                    feedback = baseline.read_json(first / 'tia/result.json')
                    second, _, prompt = self.generate(1, config, dict(solution=solution(), feedback=feedback))
                    self.assertIn('TIA feedback', prompt)
                    self.assertNotIn('FOREIGN_BACKEND_FEEDBACK', prompt)
                    self.assertEqual('<artifact-schema>' in prompt, not schema)
                    result = auditor.audit(self.source)
                    self.assertEqual(result['status'], 'pass', result['findings'])
                    self.assertEqual(result['matched_prompts'], 2)
                    self.assertEqual((second / 'specification.md').exists(), visible)

    def test_malformed_artifact_repair_uses_response_and_validation_error(self):
        config = self.configuration()
        first, generation, _ = self.generate(0, config, malformed=True)
        self.assertEqual(generation['status'], 'artifact_error')
        previous = dict(response=(first / 'response.json').read_text(encoding='utf-8'), feedback=generation['error'])
        _, _, prompt = self.generate(1, config, previous)
        self.assertIn(json.dumps(previous), prompt)
        result = auditor.audit(self.source)
        self.assertEqual(result['status'], 'pass', result['findings'])

    def test_prompt_and_native_candidate_tampering_are_detected(self):
        directory, _, _ = self.generate(0, self.configuration())
        instruction = directory / 'instruction.txt'
        original = instruction.read_text(encoding='utf-8')
        instruction.write_text(original + '\nUNAUTHORIZED_CONTENT', encoding='utf-8')
        self.assertIn('Prompt differs from permitted inputs', [r['message'] for r in auditor.audit(self.source)['findings']])
        instruction.write_text(original, encoding='utf-8')
        native = baseline.read_json(directory / 'tia/result.json')
        native['solution_sha256'] = '0' * 64
        baseline.write_json(directory / 'tia/result.json', native)
        self.assertIn('Compiled artifact hash mismatch', [r['message'] for r in auditor.audit(self.source)['findings']])

    def test_hidden_specification_file_and_context_tampering_are_detected(self):
        directory, _, _ = self.generate(0, self.configuration())
        (directory / 'specification.md').write_text('PRIVATE_TEST_ORACLE', encoding='utf-8')
        selection = baseline.read_json(directory / 'context.json')
        selection['question_sha256'] = 'changed'
        baseline.write_json(directory / 'context.json', selection)
        findings = [r['message'] for r in auditor.audit(self.source)['findings']]
        self.assertIn('Formal visibility mismatch', findings)
        self.assertIn('Context selection record differs', findings)

    def test_every_tool_event_phase_is_rejected(self):
        directory, _, _ = self.generate(0, self.configuration())
        events = directory / 'events.jsonl'
        original = events.read_text(encoding='utf-8')
        for phase in ('item.started', 'item.updated', 'item.completed'):
            events.write_text(original + json.dumps(dict(type=phase, item=dict(type='command_execution'))) + '\n', encoding='utf-8')
            findings = [r['message'] for r in auditor.audit(self.source)['findings']]
            self.assertIn('Tool activity was recorded', findings)

    def test_missing_prompt_is_reported_as_interruption(self):
        directory, _, _ = self.generate(0, self.configuration())
        (directory / 'instruction.txt').unlink()
        findings = [r['message'] for r in auditor.audit(self.source)['findings']]
        self.assertIn('Invocation was interrupted before prompt persistence', findings)

    def test_foreign_platform_is_rejected(self):
        config = self.configuration()
        config['platform'] = 'codesys'
        baseline.write_json(self.source / 'manifest.json', dict(config=config, files={}))
        with self.assertRaises(ValueError):
            auditor.audit(self.source)


if __name__ == '__main__':
    unittest.main()
