"""Check TIA generation boundaries and isolation from CODESYS modules."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def load(name, path):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


runner = load('_compile_v1_tia_runner', Path(__file__).with_name('runner.py'))
baseline = runner.baseline


def solution():
    return dict(entry_point='FB_Probe', notes='', duts=[], pous=[dict(
        name='FB_Probe', kind='function_block',
        declaration='FUNCTION_BLOCK "FB_Probe"\nVERSION : 0.1\nVAR_OUTPUT\nValue : Bool;\nEND_VAR',
        implementation='#Value := TRUE;')])


class TiaInvocationTests(unittest.TestCase):
    def invoke(self, directory, visible=False, previous=None, event=None, transport=None):
        config = baseline.read_json(runner.ROOT / 'evaluation/config.tia-portal.gpt-6.1-sol.json')
        config['formal_specification_visible'] = visible
        if transport:
            config['tia_transport'] = transport
        task = dict(prompt='Implement a BOOL output named Value.',
                    formal_specification=dict(private_marker='PRIVATE_ORACLE'),
                    evaluation_prompt='PRIVATE_EVALUATOR_QUESTION')
        task['prompt_sha256'] = hashlib.sha256(task['prompt'].encode('utf-8')).hexdigest()
        attempt = directory / 'attempt-00'
        attempt.mkdir()
        runtime = directory / 'runtime'
        runtime.mkdir()
        captured = []
        commands = []
        def execute(arguments, cwd, env, stdout, stderr, timeout, input_text=None):
            captured.append(input_text)
            commands.append(arguments)
            events = [dict(type='thread.started', thread_id='tia-probe')]
            if event:
                events.append(event)
            events.append(dict(type='turn.completed', usage=dict(input_tokens=10, cached_input_tokens=0, output_tokens=4)))
            stdout.write_text('\n'.join(json.dumps(row) for row in events) + '\n', encoding='utf-8')
            stderr.write_text('', encoding='utf-8')
            baseline.write_json(attempt / 'response.json', solution())
            return dict(status='completed', exit_code=0, elapsed_seconds=0)
        with patch.object(baseline, 'execute', side_effect=execute), \
                patch.object(baseline, 'codex_environment', return_value={}), \
                patch.object(baseline, 'formal_context', return_value='VISIBLE_FORMAL_CONTRACT\n'), \
                patch.object(baseline, 'compile_solution') as compile_call:
            result = runner.make_generator(baseline.generate)(task, attempt, previous, config, None, runtime)
            compile_call.assert_not_called()
        self.assertEqual(len(captured), 1)
        if transport == 'https':
            self.assertIn('model_providers.openai_https.supports_websockets=false', commands[0])
            self.assertEqual(commands[0][0], config['codex_executable'])
            self.assertEqual(baseline.read_json(attempt / 'transport.json')['command'], commands[0])
        else:
            self.assertFalse((attempt / 'transport.json').exists())
        prompt = captured[0]
        self.assertIn('using Siemens TIA Portal V21 SCL', prompt)
        self.assertIn('# Siemens SCL generation guidance', prompt)
        self.assertNotIn('using CODESYS V3.5 Structured Text', prompt)
        self.assertNotIn('PRIVATE_ORACLE', prompt)
        self.assertNotIn('PRIVATE_EVALUATOR_QUESTION', prompt)
        selection = baseline.read_json(attempt / 'context.json')
        self.assertEqual(selection['platform'], 'tia')
        self.assertEqual(selection['question_sha256'], task['prompt_sha256'])
        self.assertEqual(baseline.read_json(attempt / 'solution.json'), solution())
        return result, prompt, attempt

    def test_initial_submission_uses_tia_context_and_one_model_call(self):
        with tempfile.TemporaryDirectory() as temporary:
            result, prompt, attempt = self.invoke(Path(temporary))
            self.assertEqual(result['status'], 'pass')
            self.assertEqual(result['agent'], runner.AGENT_ID)
            self.assertEqual(result['tool_event_count'], 0)
            self.assertNotIn('VISIBLE_FORMAL_CONTRACT', prompt)
            self.assertFalse((attempt / 'specification.md').exists())

    def test_https_changes_transport_and_preserves_prompt_and_single_call(self):
        execute = baseline.execute
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            original, prompt, _ = self.invoke(Path(first))
            updated, https_prompt, _ = self.invoke(Path(second), transport='https')
            self.assertEqual(prompt, https_prompt)
            self.assertEqual(original['status'], updated['status'])
        self.assertIs(baseline.execute, execute)

    def test_visible_contract_and_same_task_repair_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            previous = dict(solution=solution(), feedback=dict(messages=['SAME_TASK_TIA_DIAGNOSTIC']))
            result, prompt, attempt = self.invoke(Path(temporary), visible=True, previous=previous)
            self.assertEqual(result['status'], 'pass')
            self.assertIn('VISIBLE_FORMAL_CONTRACT', prompt)
            self.assertIn(json.dumps(previous), prompt)
            self.assertEqual((attempt / 'specification.md').read_text(encoding='utf-8'), 'VISIBLE_FORMAL_CONTRACT\n')

    def test_forbidden_tool_activity_invalidates_the_artifact(self):
        with tempfile.TemporaryDirectory() as temporary:
            event = dict(type='item.updated', item=dict(type='mcp_tool_call'))
            result, _, attempt = self.invoke(Path(temporary), event=event)
            self.assertEqual(result['status'], 'generation_error')
            self.assertEqual(result['tool_event_count'], 1)
            self.assertEqual(baseline.read_json(attempt / 'generation.json')['status'], 'generation_error')


class TiaRunnerIsolationTests(unittest.TestCase):
    def test_resume_validates_agent_files_and_preserves_transport_history(self):
        import layout
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = dict(agent=runner.AGENT_ID, platform='tia', max_repairs=2, repetitions=1,
                          results_directory='evaluation/results/' + runner.AGENT_ID + '/probe',
                          platform_context='common.md')
            baseline.write_json(root / 'config.json', config)
            (root / 'agent.py').write_text('fixture', encoding='utf-8')
            (root / 'common.md').write_text('public context', encoding='utf-8')
            files = {name: baseline.sha256(root / name) for name in ('agent.py', 'common.md')}
            output = root / config['results_directory'] / 'tia-portal/generation'
            path = output / 'manifest.json'
            history = [dict(reason='Authorized transport transition')]
            baseline.write_json(path, dict(files=files, config=config, status='failed',
                                           transport_transitions=history))
            def run(args):
                self.assertTrue(args.resume)
                saved = baseline.read_json(path)
                self.assertEqual(saved['files'], {'common.md': files['common.md']})
                baseline.write_json(path, dict(files=saved['files'], context_policy='Public task', status='completed'))
            args = SimpleNamespace(config='config.json', run_id='generation', tasks=None, resume=True)
            original_read = baseline.read_json
            with patch.object(runner, 'ROOT', root), patch.object(layout, 'ROOT', root), \
                    patch.object(runner, 'agent_files', return_value=files), \
                    patch.object(baseline, 'run', side_effect=run):
                runner.run(args)
            self.assertIs(baseline.read_json, original_read)
            self.assertEqual(baseline.read_json(path)['files'], files)
            self.assertEqual(baseline.read_json(path)['transport_transitions'], history)

    def fake_run(self, module, temporary, fail=False):
        import layout
        root = Path(temporary)
        config = dict(agent=module.AGENT_ID, platform='tia', max_repairs=2, repetitions=1,
                      results_directory='evaluation/results/' + module.AGENT_ID + '/probe')
        baseline.write_json(root / 'config.json', config)
        output = root / config['results_directory'] / 'tia-portal/generation'
        original = baseline.generate
        def run(args):
            self.assertIsNot(baseline.generate, original)
            baseline.write_json(output / 'manifest.json', dict(files={}, context_policy='Public task', status='failed' if fail else 'completed'))
            if fail:
                raise RuntimeError('Mock provider failure')
        args = SimpleNamespace(config='config.json', run_id='generation', tasks=None)
        with patch.object(module, 'ROOT', root), patch.object(layout, 'ROOT', root), \
                patch.object(module, 'agent_files', return_value={'fixture.py': 'fingerprint'}), \
                patch.object(baseline, 'run', side_effect=run):
            if fail:
                with self.assertRaisesRegex(RuntimeError, 'Mock provider failure'):
                    module.run(args)
            else:
                module.run(args)
        self.assertIs(baseline.generate, original)
        manifest = baseline.read_json(output / 'manifest.json')
        self.assertEqual(manifest['agent'], module.AGENT_ID)
        self.assertEqual(manifest['files']['fixture.py'], 'fingerprint')
        self.assertIn('TIA dialect guidance', manifest['context_policy'])
        self.assertIn('One model call before the initial native compile', manifest['first_attempt_policy'])
        self.assertFalse((output.parents[1] / 'codesys').exists())

    def test_evaluator_function_is_restored_after_success_and_failure(self):
        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as temporary:
                self.fake_run(runner, temporary, fail)

    def test_shared_codesys_selector_is_restored_after_every_invocation(self):
        selector = runner.shared.select_context
        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as temporary:
                attempt = Path(temporary)
                def original(*args):
                    self.assertIs(runner.shared.select_context, selector)
                    if fail:
                        raise RuntimeError('Mock transport failure')
                    (attempt / 'events.jsonl').write_text('', encoding='utf-8')
                    return dict(status='pass')
                wrapped = runner.make_generator(original)
                self.assertIs(runner.shared.select_context, selector)
                if fail:
                    with self.assertRaisesRegex(RuntimeError, 'Mock transport failure'):
                        wrapped(dict(prompt='BOOL'), attempt, None, {}, None, attempt)
                else:
                    wrapped(dict(prompt='BOOL'), attempt, None, {}, None, attempt)
                self.assertIs(runner.shared.select_context, selector)
                self.assertEqual(baseline.read_json(attempt / 'context.json')['platform'], 'tia')

    def test_tia_import_and_run_preserve_original_codesys_modules(self):
        with patch.dict(sys.modules):
            codesys_context = load('_test_compile_v1_original_context', runner.AGENT / 'context.py')
            sys.modules['context'] = codesys_context
            codesys_runner = load('_test_compile_v1_original_runner', runner.AGENT / 'runner.py')
            sys.modules['runner'] = codesys_runner
            select_context = codesys_context.select_context
            make_generator = codesys_runner.make_generator
            baseline_generator = baseline.generate
            before = codesys_context.select_context('A STRING(40) and an ARRAY[*] OF LREAL.')
            isolated = load('_test_compile_v1_tia_import', Path(__file__).with_name('runner.py'))
            isolated.make_generator(baseline.generate)
            with tempfile.TemporaryDirectory() as temporary:
                self.fake_run(isolated, temporary)
            self.assertIs(sys.modules['context'], codesys_context)
            self.assertIs(sys.modules['runner'], codesys_runner)
            self.assertIs(codesys_context.select_context, select_context)
            self.assertIs(codesys_runner.select_context, select_context)
            self.assertIs(codesys_runner.make_generator, make_generator)
            self.assertIs(baseline.generate, baseline_generator)
            self.assertEqual(codesys_context.select_context('A STRING(40) and an ARRAY[*] OF LREAL.'), before)
            self.assertIn('# CODESYS generation guidance', before[0])

    def test_original_codesys_files_match_the_committed_inputs(self):
        prefix = runner.AGENT.relative_to(runner.ROOT).as_posix() + '/'
        names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', 'HEAD', '--', prefix],
                                        cwd=runner.ROOT, text=True, encoding='utf-8').splitlines()
        names = [name for name in names if not name.startswith(prefix + 'tia/')]
        self.assertGreaterEqual(len(names), 15)
        # The current checkout is authoritative after upstream updates. An old
        # host-local log snapshot may belong to a different source revision.
        expected = {name: hashlib.sha256(subprocess.check_output(['git', 'show', 'HEAD:' + name],
                    cwd=runner.ROOT)).hexdigest() for name in names}
        for name in names:
            self.assertEqual(baseline.sha256(runner.ROOT / name), expected[name], name)

    def test_tia_configs_preserve_the_baseline_provider_conditions(self):
        for model in ('gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro'):
            with self.subTest(model=model):
                expected = baseline.read_json(runner.ROOT / ('evaluation/config.tia-portal.' + model + '.json'))
                config = baseline.read_json(runner.TIA / 'configs' / (model + '.json'))
                for key, value in expected.items():
                    if key != 'results_directory':
                        self.assertEqual(config[key], value, (model, key))
                runner.check_config(config)


if __name__ == '__main__':
    unittest.main()
