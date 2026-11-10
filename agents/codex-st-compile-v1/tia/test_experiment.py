"""Check TIA queue isolation, qualification gates and native stage outcomes."""
from contextlib import nullcontext
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


def load_experiment():
    name = '_compile_v1_tia_experiment'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name('experiment.py'))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


experiment = load_experiment()


class TiaExperimentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        work = Path(temporary.name)
        self.root = work / 'repository'
        self.tia = self.root / 'agents/codex-st-compile-v1/tia'
        self.bridge = work / 'StandardBridge.exe'
        self.bridge.write_bytes(b'qualified native executable fixture')
        self.credentials = work / 'runtime-credentials.dpapi'
        self.credentials.write_bytes(b'private credential fixture')
        self.qualification = 'evaluation/qualification/agent/tia-portal'
        self.template = 'evaluation/templates/tia-portal/Template/Template.ap21'
        self.put(self.template, b'TIA native template fixture')
        self.put('evaluation/templates/tia-portal/Template/template.json', b'{}')
        self.put('evaluation/tia/StandardBridge.cs', b'native bridge source fixture')
        self.put('evaluation/tia/adapter.py', b'compiler fixture')
        self.put('evaluation/run.py', b'generator fixture')
        self.put('evaluation/solution.schema.json', b'{}')
        self.put('datasets/EXECUTION_CONTRACT.md', b'public invocation environment')
        self.put('datasets/FORMAL_SPECIFICATIONS.md', b'contract semantics fixture')
        self.put('providers.toml', b'provider configuration fixture')
        self.put('catalog.json', b'{}')
        self.write('datasets/public/tasks.json', [{'id': 'PROBE-%02d' % number} for number in range(50)])
        for model in experiment.MODELS:
            config = dict(agent=experiment.AGENT_ID, platform='tia', model=model,
                          reasoning_effort='high' if model.startswith('deepseek') else 'max',
                          results_directory='evaluation/results/' + experiment.AGENT_ID + '/fixture',
                          collections=['public'], tia_template=self.template,
                          authentication='chatgpt' if model.startswith('gpt') else 'kimi_api_key',
                          provider_config='providers.toml', model_catalog='catalog.json',
                          max_repairs=2, repetitions=1, generation_timeout_seconds=900,
                          compiler_timeout_seconds=180)
            self.write('agents/codex-st-compile-v1/tia/configs/' + model + '.json', config)
        digest = experiment.sha256(self.root / self.template)
        for kind in ('compiler', 'dialect'):
            self.write(self.qualification + '/' + kind + '/qualification.json',
                       dict(status='pass', template_sha256=digest))
        self.write(self.qualification + '/functional/qualification.json', dict(
            status='pass', bridge_sha256=experiment.sha256(self.bridge),
            bridge_source_sha256=experiment.sha256(self.root / 'evaluation/tia/StandardBridge.cs')))
        for item in (patch.object(experiment, 'ROOT', self.root),
                     patch.object(experiment, 'TIA', self.tia),
                     patch.object(experiment.runner, 'ROOT', self.root),
                     patch.object(experiment.shared, 'ROOT', self.root),
                     patch.object(experiment.runner, 'agent_files', return_value={})):
            item.start()
            self.addCleanup(item.stop)

    def put(self, name, data):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def write(self, name, value):
        return self.put(name, (json.dumps(value) + '\n').encode('utf-8'))

    def prepare(self):
        return experiment.prepare('agent-tia-controls', self.qualification, self.bridge, self.credentials)

    def test_preparation_separates_platforms_and_freezes_all_six_conditions(self):
        codesys = ('evaluation/results/' + experiment.AGENT_ID +
                   '/gpt-6.1-sol/reasoning-max/formal-specification-hidden/codesys/generation/keep.json')
        marker = self.put(codesys, b'preserve CODESYS evidence')
        folder = self.prepare()
        manifest = experiment.read_json(folder / 'manifest.json')
        self.assertEqual([job['id'] for job in manifest['jobs']], [
            'hidden-gpt-6.1-sol', 'hidden-deepseek-v4-pro', 'hidden-kimi-k3.1-pro',
            'visible-gpt-6.1-sol', 'visible-deepseek-v4-pro', 'visible-kimi-k3.1-pro'])
        self.assertTrue(all('/tia-portal/' in job['source'] and '/tia-portal/' in job['functional']
                            for job in manifest['jobs']))
        self.assertTrue(all(len(job['task_ids']) == 50 for job in manifest['jobs']))
        self.assertEqual(manifest['generation_entrypoint'], 'agents/codex-st-compile-v1/tia/runner.py')
        self.assertFalse(manifest['test_cases_visible'])
        self.assertEqual(manifest['functional_contract_profile'], 'current')
        self.assertEqual(marker.read_bytes(), b'preserve CODESYS evidence')
        for entry in manifest['snapshots']:
            self.assertEqual(experiment.sha256(self.root / entry['snapshot']), entry['sha256'])
            self.assertEqual(experiment.sha256(self.root / entry['original']), entry['sha256'])
        self.assertIn('evaluation/templates/tia-portal/Template/template.json', manifest['files'])
        for job in manifest['jobs']:
            config = experiment.read_json(self.root / job['config'])
            self.assertEqual(config['platform'], 'tia')
            self.assertEqual(config['formal_specification_visible'], job['formal_specification_visible'])

    def test_template_and_bridge_qualification_mismatches_prevent_preparation(self):
        cases = [('compiler', 'template_sha256'), ('functional', 'bridge_sha256'),
                 ('functional', 'bridge_source_sha256')]
        for kind, key in cases:
            with self.subTest(kind=kind, key=key):
                path = self.root / self.qualification / kind / 'qualification.json'
                original = path.read_bytes()
                record = experiment.read_json(path)
                record[key] = 'mismatched fingerprint'
                self.write(path.relative_to(self.root), record)
                with self.assertRaises(ValueError):
                    self.prepare()
                self.assertFalse((self.root / 'evaluation/batches/agent-tia-controls').exists())
                path.write_bytes(original)

    def test_credentials_inside_project_are_rejected(self):
        private = self.put('runtime-credentials.dpapi', b'private fixture')
        with self.assertRaisesRegex(ValueError, 'outside'):
            experiment.prepare('agent-tia-controls', self.qualification, self.bridge, private)

    def test_existing_tia_results_are_never_overwritten(self):
        marker = self.put('evaluation/results/' + experiment.AGENT_ID +
                          '/gpt-6.1-sol/reasoning-max/formal-specification-hidden/tia-portal/generation/keep.json',
                          b'preserve TIA evidence')
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual(marker.read_bytes(), b'preserve TIA evidence')
        self.assertFalse((self.root / 'evaluation/batches/agent-tia-controls').exists())

    def test_preparation_requires_fifty_distinct_tasks(self):
        rows = [{'id': 'PROBE-%02d' % number} for number in range(50)]
        for tasks in (rows[:-1], rows[:-1] + [rows[0]]):
            with self.subTest(count=len(tasks)):
                self.write('datasets/public/tasks.json', tasks)
                with self.assertRaisesRegex(ValueError, '50 distinct'):
                    self.prepare()
                self.assertFalse((self.root / 'evaluation/batches/agent-tia-controls').exists())

    def test_frozen_input_and_runtime_changes_are_detected(self):
        folder = self.prepare()
        manifest = experiment.read_json(folder / 'manifest.json')
        experiment.verify_inputs(manifest)
        target = self.root / 'datasets/EXECUTION_CONTRACT.md'
        previous = target.read_bytes()
        target.write_bytes(b'changed invocation contract')
        with self.assertRaisesRegex(ValueError, 'Frozen input changed'):
            experiment.verify_inputs(manifest)
        target.write_bytes(previous)
        self.bridge.write_bytes(b'changed native executable')
        with self.assertRaisesRegex(ValueError, 'runtime bridge changed'):
            experiment.verify_inputs(manifest)

    def run_queue(self, failed_generation=None, interrupted_functional=None):
        folder = self.prepare()
        calls = []
        def stage(folder, job, kind, arguments, timeout):
            calls.append((job['id'], kind, arguments))
            failed = kind == 'generation' and job['id'] == failed_generation
            if kind == 'generation':
                self.write(job['source'] + '/manifest.json',
                           dict(status='failed' if failed else 'completed'))
            elif kind == 'functional':
                self.write(job['functional'] + '/manifest.json',
                           dict(status='interrupted' if job['id'] == interrupted_functional else 'completed'))
            return dict(status='failed' if failed else 'completed', exit_code=1 if failed else 0)
        with patch.object(experiment.shared, 'run_stage', side_effect=stage), \
                patch.object(experiment.shared, 'close_stopped_run'), \
                patch.object(experiment.shared, 'worker_lock', return_value=nullcontext()), \
                experiment.tia_dispatch():
            experiment.shared.run_batch(folder)
        return calls, experiment.read_json(folder / 'manifest.json')

    def test_failed_generation_advances_through_six_generations_then_tia_functional(self):
        calls, manifest = self.run_queue(failed_generation='hidden-deepseek-v4-pro')
        selected = [(job, kind, args) for job, kind, args in calls if kind in ('generation', 'functional')]
        self.assertEqual([kind for _, kind, _ in selected], ['generation'] * 6 + ['functional'] * 6)
        for _, kind, args in selected:
            self.assertEqual(args[1:3], ['-S', '-B'])
            path = args[3].replace('\\', '/')
            if kind == 'generation':
                self.assertTrue(path.endswith('/tia/runner.py'))
            else:
                self.assertTrue(path.endswith('/evaluation/tia/functional.py'))
                self.assertIn('--allow-partial', args)
                self.assertIn('--keep-going', args)
                self.assertEqual(args[args.index('--bridge') + 1], str(self.bridge.resolve()))
                self.assertEqual(args[args.index('--credentials-file') + 1], str(self.credentials.resolve()))
                self.assertEqual(args[args.index('--qualification') + 1],
                                 self.qualification + '/functional/qualification.json')
        report_calls = [(job, args) for job, kind, args in calls if kind in ('report', 'report-check')]
        self.assertEqual(len(report_calls), 10)
        for job, args in report_calls:
            self.assertNotEqual(job, 'hidden-deepseek-v4-pro')
            self.assertEqual(args[args.index('--platform') + 1], 'tia-portal')
        self.assertEqual(manifest['status'], 'completed_with_errors')

    def test_zero_exit_with_interrupted_native_manifest_remains_a_failed_stage(self):
        calls, manifest = self.run_queue(interrupted_functional='hidden-gpt-6.1-sol')
        first = manifest['jobs'][0]['stages']['functional']
        self.assertEqual(first['exit_code'], 0)
        self.assertEqual(first['status'], 'failed')
        self.assertNotIn('report', manifest['jobs'][0]['stages'])
        self.assertEqual(sum(kind == 'functional' for _, kind, _ in calls), 6)
        self.assertEqual(manifest['status'], 'completed_with_errors')

    def test_authorized_generation_resumption_keeps_isolated_python(self):
        with patch.object(experiment.shared, 'run_stage') as stage:
            with experiment.tia_dispatch():
                experiment.shared.run_stage(self.root, dict(resume_generation=True), 'generation',
                                            [sys.executable, '-B', 'runner.py'], 10)
            arguments = stage.call_args.args[3]
            self.assertEqual(arguments[1:3], ['-S', '-B'])
            self.assertEqual(arguments[-1], '--resume')

    def test_dispatch_restores_parent_globals_after_success_and_exception(self):
        names = ('AGENT', 'ROOT', 'functional_phase', 'summarize', 'verify_inputs', 'run_stage')
        before = {name: getattr(experiment.shared, name) for name in names}
        for fail in (False, True):
            with self.subTest(exception=fail):
                try:
                    with experiment.tia_dispatch():
                        self.assertEqual(experiment.shared.AGENT, self.tia)
                        self.assertIs(experiment.shared.functional_phase, experiment.functional_phase)
                        if fail:
                            raise RuntimeError('dispatch test failure')
                except RuntimeError as error:
                    self.assertEqual(str(error), 'dispatch test failure')
                for name, original in before.items():
                    self.assertIs(getattr(experiment.shared, name), original)


if __name__ == '__main__':
    unittest.main()
