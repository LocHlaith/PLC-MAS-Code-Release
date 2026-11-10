"""Regression checks for metric denominators and artifact admission."""
import unittest
import tempfile
import json
import hashlib
import os
import subprocess
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from run import ROOT, codex_login_status, codex_environment, generate, load_key, parse_events, read_json, run, runtime_directory, summarize, validate_solution
from layout import condition_dir
from report import export, metrics


def record(status, compile_status, tests=None):
    return {'status': status, 'elapsed_seconds': 10,
            'tests': tests or [{'status': 'pending'}],
            'attempts': [{'generation': {'usage': None, 'tool_calls': 0},
                          'compile': {'status': compile_status}}]}


class MetricsTests(unittest.TestCase):
    def test_pending_tasks_do_not_become_failures(self):
        result = summarize([record('compiled', 'pass')], 50)
        self.assertEqual(result['first_compile_rate_completed'], 1)
        self.assertIsNone(result['first_compile_rate_all_tasks'])
        self.assertEqual(result['pending_tasks'], 49)
        self.assertEqual(result['tests_planned'], 500)
        self.assertEqual(result['test_case_pass_rate'], 0)
        self.assertIsNone(result['token_usage'])

    def test_unavailable_generation_measurements_are_not_inferred(self):
        item = record('compiled', 'pass')
        item['generation_metrics_available'] = False
        item['elapsed_seconds'] = None
        result = summarize([record('compiled', 'pass'), item], 2)
        self.assertEqual(result['final_compile_passes'], 2)
        self.assertEqual(result['generation_tasks_measured'], 1)
        self.assertEqual(result['first_compile_passes'], 1)
        self.assertIsNone(result['first_compile_rate_all_tasks'])
        self.assertEqual(result['generation_attempts'], 1)
        self.assertEqual(result['total_task_seconds'], 10)

    def test_infrastructure_errors_remain_in_completed_denominator(self):
        result = summarize([record('compiled', 'pass'), record('infrastructure_error', 'infrastructure_error')], 2)
        self.assertEqual(result['final_compile_rate_all_tasks'], 0.5)
        self.assertEqual(result['infrastructure_errors'], 1)

    def test_repair_does_not_count_as_first_attempt_success(self):
        item = record('compiled', 'compile_error')
        item['attempts'].append({'generation': {'usage': {'input_tokens': 10, 'cached_input_tokens': 5, 'output_tokens': 2}, 'tool_calls': 1}, 'compile': {'status': 'pass'}})
        result = summarize([item], 1)
        self.assertEqual(result['first_compile_passes'], 0)
        self.assertEqual(result['final_compile_passes'], 1)
        self.assertEqual(result['repair_attempts'], 1)
        self.assertEqual(result['token_usage']['input_tokens'], 10)

    def test_partial_test_execution_keeps_planned_denominators(self):
        result = summarize([record('compiled', 'pass', [{'status': 'pass'}, {'status': 'pending'}])], 1)
        self.assertEqual(result['test_case_pass_rate'], 1 / 10)
        self.assertEqual(result['functional_task_pass_rate'], 0)
        self.assertEqual(result['tests_assessed'], 1)

    def test_complete_failed_case_fails_task(self):
        result = summarize([record('compiled', 'pass', [{'status': 'pass'}, {'status': 'fail'}])], 1)
        self.assertEqual(result['test_case_pass_rate'], 1 / 10)
        self.assertEqual(result['functional_task_pass_rate'], 0)

    def test_native_errors_and_missing_candidates_keep_all_500_cases(self):
        rows = [dict(cases=[dict(status='pass') for _ in range(10)], assertions=10, passed_assertions=10)
                for _ in range(48)]
        rows += [dict(cases=[dict(status='not_assessed') for _ in range(10)], assertions=0, passed_assertions=0)
                 for _ in range(2)]
        result = metrics(rows)
        self.assertEqual(result['planned_cases'], 500)
        self.assertEqual(result['assessed_cases'], 480)
        self.assertEqual(result['unassessed_cases'], 20)
        self.assertEqual(result['case_pass_rate'], 480 / 500)
        self.assertEqual(result['task_pass_rate'], 48 / 50)

    def test_empty_candidate_cannot_compile_as_empty_project(self):
        with self.assertRaises(ValueError):
            validate_solution({'pous': [], 'duts': [], 'entry_point': ''})

    def test_missing_usage_is_not_zero_tokens(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.jsonl'
            path.write_text('{"type":"turn.completed"}\n', encoding='utf-8')
            self.assertIsNone(parse_events(path)['usage'])

    def test_unicode_separator_inside_tool_output_is_one_event(self):
        event = {'type': 'item.completed', 'item': {'type': 'command_execution',
                 'status': 'completed', 'aggregated_output': 'before\u0085after\u2028end'}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.jsonl'
            path.write_text(json.dumps(event, ensure_ascii=False) + '\n', encoding='utf-8')
            self.assertEqual(parse_events(path)['tool_calls'], 1)

    def test_duplicate_case_insensitive_names_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_solution({'entry_point': 'fb', 'pous': [
                {'name': 'fb', 'kind': 'function_block', 'declaration': 'FUNCTION_BLOCK fb', 'implementation': ''},
                {'name': 'FB', 'kind': 'function_block', 'declaration': 'FUNCTION_BLOCK FB', 'implementation': ''}], 'duts': []})


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.config = read_json(ROOT / 'evaluation/config.codesys.gpt-6.1-sol.json')

    def test_account_cache_is_shared_across_desktop_and_terminal_environments(self):
        with tempfile.TemporaryDirectory() as local, tempfile.TemporaryDirectory() as runtime:
            config = dict(self.config, codex_home=str(Path(local) / 'shared-account'))
            with patch.dict(os.environ, {'LOCALAPPDATA': str(Path(local) / 'desktop'), 'OPENAI_API_KEY': 'test-key',
                                         'DEEPSEEK_API_KEY': 'test-key', 'CODEX_API_KEY': 'test-key',
                                         'OPENAI_BASE_URL': 'https://example.invalid'}):
                first = codex_environment(config, Path(runtime))
                home = Path(first['CODEX_HOME'])
                (home / 'auth.json').write_text('refreshed-cache-marker', encoding='utf-8')
                with patch.dict(os.environ, {'LOCALAPPDATA': str(Path(local) / 'terminal')}):
                    second = codex_environment(config, Path(runtime))
            self.assertEqual(first['CODEX_HOME'], second['CODEX_HOME'])
            self.assertEqual((home / 'auth.json').read_text(), 'refreshed-cache-marker')
            self.assertEqual(list(Path(runtime).iterdir()), [])
            self.assertEqual(first['OPENAI_API_KEY'], 'test-key')
            text = (home / 'config.toml').read_text()
            self.assertIn('model_reasoning_effort = "max"', text)
            self.assertNotIn('forced_login_method', text)
            self.assertNotIn('model_catalog_json', text)

    def test_missing_executable_error_identifies_the_configured_path(self):
        from run import validate_config
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / 'missing-codex.exe')
            with self.assertRaises(FileNotFoundError) as raised:
                validate_config(dict(self.config, codex_executable=missing))
            self.assertIn(missing, str(raised.exception))

    def test_deepseek_retains_ephemeral_home_and_catalog(self):
        config = read_json(ROOT / 'evaluation/config.codesys.deepseek-v4-pro.json')
        with tempfile.TemporaryDirectory() as runtime:
            env = codex_environment(config, Path(runtime), 'test-key')
            self.assertEqual(Path(env['CODEX_HOME']), Path(runtime) / 'codex-home')
            self.assertEqual(env['DEEPSEEK_API_KEY'], 'test-key')
            self.assertIn('model_catalog_json', (Path(env['CODEX_HOME']) / 'config.toml').read_text())

    def test_login_status_identifies_authentication_method(self):
        for message, code, expected in [('Logged in using ChatGPT', 0, 'chatgpt'),
                                        ('API key configured', 0, 'api_key'), ('Not logged in', 1, None)]:
            with patch('run.subprocess.run', return_value=subprocess.CompletedProcess([], code, '', message)):
                self.assertEqual(codex_login_status(self.config, {}), expected)

    def test_signed_out_run_does_not_create_results_or_read_deepseek_key(self):
        with tempfile.TemporaryDirectory() as root:
            with patch('run.ROOT', Path(root)), patch('run.read_json', return_value=self.config), \
                    patch('run.validate_config'), patch('run.codex_environment', return_value={}), \
                    patch('run.codex_login_status', return_value=None), patch('run.load_key') as load:
                with self.assertRaisesRegex(RuntimeError, 'Codex login required'):
                    run(SimpleNamespace(config='config.json', run_id='agent', tasks=None))
                load.assert_not_called()
                self.assertEqual(list(Path(root).iterdir()), [])

    def test_model_results_are_separate(self):
        old = condition_dir('codesys')
        new = condition_dir('codesys', self.config['results_directory'])
        self.assertNotEqual(old, new)
        self.assertEqual(new.name, 'codesys')
        self.assertIn('gpt-6.1-sol-max', str(new))


    def test_account_report_uses_manifest_and_its_own_result_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            agent, functional = root / 'codesys/agent', root / 'codesys/functional'
            agent.mkdir(parents=True)
            manifest = {'config': self.config, 'codex_version': 'codex-cli 0.166.0',
                        'authentication_method': 'chatgpt'}
            (agent / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            summary = summarize([record('compiled', 'pass')], 1)
            with patch('report.ROOT', root):
                export(agent, 'codesys', 'agent', (summary, [], {}), False, functional)
                export(agent, 'codesys', 'agent', (summary, [], {}), True, functional)
            text = (agent / 'report.md').read_text(encoding='utf-8')
            self.assertIn('OpenAI `gpt-6.1-sol`, max reasoning effort (ChatGPT account)', text)
            self.assertIn('Functional testing is pending; no cases have been assessed.', text)
            self.assertNotIn('[functional results]', text)
            self.assertIn('--agent-directory "codesys/agent"', text)
            self.assertIn('--functional-directory "codesys/functional" --group agent', text)
            self.assertNotIn('DeepSeek', text)


class KimiTests(unittest.TestCase):
    def setUp(self):
        self.config = read_json(ROOT / 'evaluation/config.codesys.kimi-k3.1-pro.json')

    def test_kimi_loads_its_own_credential_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'secrets').mkdir()
            (root / 'secrets/kimi-api-key.txt').write_text('\ufeffsk-test-kimi\n', encoding='utf-8')
            with patch('run.ROOT', root), patch.dict(os.environ, {'DEEPSEEK_API_KEY': 'sk-test-deepseek'}, clear=True):
                self.assertEqual(load_key(self.config), 'sk-test-kimi')
                with patch.dict(os.environ, {'KIMI_API_KEY': 'sk-test-override'}):
                    self.assertEqual(load_key(self.config), 'sk-test-override')

    def test_invalid_credential_error_does_not_echo_contents(self):
        with patch.dict(os.environ, {'KIMI_API_KEY': 'sk-first sk-second'}):
            with self.assertRaises(ValueError) as raised:
                load_key(self.config)
        self.assertIn('Kimi', str(raised.exception))
        self.assertNotIn('sk-first', str(raised.exception))
        self.assertNotIn('sk-second', str(raised.exception))

    def test_kimi_uses_its_own_environment_catalog_and_results(self):
        with tempfile.TemporaryDirectory() as runtime:
            env = codex_environment(self.config, Path(runtime), 'sk-test-kimi')
            self.assertEqual(env['KIMI_API_KEY'], 'sk-test-kimi')
            configuration = (Path(env['CODEX_HOME']) / 'config.toml').read_text(encoding='utf-8')
            self.assertIn('models.kimi.json', configuration)
            self.assertIn('https://api.moonshot.cn/v1', configuration)
            self.assertNotIn('sk-test-kimi', configuration)
        self.assertNotEqual(condition_dir('codesys', self.config['results_directory']), condition_dir('codesys'))

    def test_catalog_retains_pinned_codex_instructions_and_context(self):
        model, = read_json(ROOT / self.config['model_catalog'])['models']
        self.assertEqual(model['slug'], self.config['model'])
        self.assertEqual(model['context_window'], 1048576)
        self.assertEqual(model['max_context_window'], 1048576)
        self.assertEqual(model['shell_type'], 'shell_command')
        self.assertIn(self.config['reasoning_effort'], [entry['effort'] for entry in model['supported_reasoning_levels']])
        self.assertEqual(model['model_messages']['instructions_template'],
                         (ROOT / 'third_party/codex/codex-rs/models-manager/prompt.md').read_text(encoding='utf-8'))

    def test_prompt_schema_preserves_artifact_checks_and_default_cli_constraint(self):
        solution = {'entry_point': 'FB_Probe', 'notes': '', 'duts': [], 'pous': [
            {'name': 'FB_Probe', 'kind': 'function_block', 'declaration': 'FUNCTION_BLOCK FB_Probe', 'implementation': ''}]}
        question = 'Implement the probe.'
        task = {'prompt': question, 'prompt_sha256': hashlib.sha256(question.encode()).hexdigest(),
                'evaluation_prompt': 'Private formal contract.\n## Manual test cases\nPrivate acceptance procedure.'}
        for config in (self.config, read_json(ROOT / 'evaluation/config.codesys.deepseek-v4-pro.json')):
            with self.subTest(model=config['model']), tempfile.TemporaryDirectory() as directory:
                attempt, runtime = Path(directory) / 'attempt', Path(directory) / 'runtime'
                attempt.mkdir()
                runtime.mkdir()
                def completed(args, cwd, env, stdout, stderr, timeout, input_text):
                    Path(stdout).write_text('{"type":"turn.completed"}\n', encoding='utf-8')
                    Path(stderr).write_text('', encoding='utf-8')
                    (attempt / 'response.json').write_text(json.dumps(solution), encoding='utf-8')
                    self.assertNotIn('Private acceptance procedure.', input_text)
                    self.assertNotIn('Private formal contract.', input_text)
                    self.assertNotIn('<trace-semantics>', input_text)
                    self.assertIn('<invocation-environment>', input_text)
                    self.assertFalse((Path(cwd) / 'semantics.md').exists())
                    self.assertEqual((Path(cwd) / 'task.md').read_text(encoding='utf-8'), question)
                    for feature in ('shell_tool', 'view_image', 'memories', 'external_agent_memory_import'):
                        self.assertIn('features.' + feature + '=false', args)
                    if config.get('output_schema', True):
                        self.assertIn('--output-schema', args)
                    else:
                        self.assertNotIn('--output-schema', args)
                        self.assertIn('<artifact-schema>', input_text)
                        self.assertIn('"additionalProperties": false', input_text)
                    return {'status': 'completed', 'exit_code': 0, 'elapsed_seconds': 0}
                with patch('run.execute', side_effect=completed):
                    self.assertEqual(generate(task, attempt, None, config, 'sk-test-provider', runtime)['status'], 'pass')

    def test_generation_rejects_tool_activity(self):
        task = {'prompt': 'Public question',
                'prompt_sha256': hashlib.sha256(b'Public question').hexdigest()}
        with tempfile.TemporaryDirectory() as directory:
            attempt, runtime = Path(directory) / 'attempt', Path(directory) / 'runtime'
            attempt.mkdir()
            runtime.mkdir()
            def completed(args, cwd, env, stdout, stderr, timeout, input_text):
                Path(stdout).write_text('{"type":"item.completed","item":{"type":"command_execution","status":"completed"}}\n{"type":"turn.completed"}\n', encoding='utf-8')
                Path(stderr).write_text('', encoding='utf-8')
                return {'status': 'completed', 'exit_code': 0, 'elapsed_seconds': 0}
            with patch('run.execute', side_effect=completed):
                result = generate(task, attempt, None, self.config, 'sk-test-provider', runtime)
            self.assertEqual(result['status'], 'generation_error')
            self.assertIn('context condition', result['error'])

    def test_private_prompt_is_rejected_before_model_execution(self):
        text = 'Question\n## Formal specification\nPrivate answer'
        task = {'prompt': text, 'prompt_sha256': hashlib.sha256(text.encode()).hexdigest()}
        with tempfile.TemporaryDirectory() as directory, patch('run.execute') as execute:
            with self.assertRaisesRegex(ValueError, 'Private evaluator material'):
                generate(task, Path(directory), None, self.config, None, Path(directory))
            execute.assert_not_called()

    def test_kimi_report_identifies_the_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            agent, functional = root / 'codesys/agent', root / 'codesys/functional'
            agent.mkdir(parents=True)
            (agent / 'manifest.json').write_text(json.dumps({'config': self.config,
                'codex_version': 'codex-cli 0.166.0', 'authentication_method': 'kimi_api_key'}), encoding='utf-8')
            with patch('report.ROOT', root):
                export(agent, 'codesys', 'agent', (summarize([], 50), [], {}), False, functional)
            text = (agent / 'report.md').read_text(encoding='utf-8')
            self.assertIn('Kimi `kimi-k3.1-pro`, max reasoning effort', text)
            self.assertNotIn('DeepSeek', text)

    def test_runtime_uses_physical_paths_and_cleans_up_after_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(RuntimeError, 'fixture error'):
                with runtime_directory(root) as runtime:
                    self.assertEqual(runtime, runtime.resolve())
                    (runtime / 'fixture.txt').write_text('fixture', encoding='utf-8')
                    raise RuntimeError('fixture error')
            self.assertEqual(list(root.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
