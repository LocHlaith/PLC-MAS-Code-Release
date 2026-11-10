"""Check batch ordering, paired-source failures and frozen inputs without external calls."""
from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import experiment


class BatchTests(unittest.TestCase):
    def test_failed_provider_continues_and_tests_follow_all_generation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'batch'
            folder.mkdir()
            jobs = []
            for policy in ('no_answer', 'answered'):
                for model in experiment.MODELS:
                    name = policy + '-' + model
                    config_path = 'configs/' + name + '.json'
                    experiment.write_json(root / config_path, dict(max_repairs=2,
                        generation_timeout_seconds=900, compiler_timeout_seconds=180))
                    jobs.append(dict(id=name, model=model, clarification_policy=policy,
                        task_ids=['CP-001'], planned_cases=10, config=config_path,
                        source='results/' + name, functional='functional/' + name,
                        run_id='generation', stages={},
                        planning_source='results/no_answer-' + model if policy == 'answered' else None))
            manifest = dict(status='prepared', jobs=jobs, files={}, qualifications={},
                            functional_contract_profile='current')
            experiment.write_json(folder / 'manifest.json', manifest)
            calls = []

            def stage(directory, job, kind, args, timeout):
                calls.append((job['id'], kind, args, timeout))
                failed = kind == 'generation' and job['id'] == 'no_answer-gpt-6.1-sol'
                if kind == 'generation':
                    experiment.write_json(root / job['source'] / 'manifest.json',
                                          dict(status='failed' if failed else 'completed'))
                return dict(status='failed' if failed else 'completed', exit_code=1 if failed else 0)

            with patch.object(experiment, 'ROOT', root), \
                    patch.object(experiment, 'worker_lock', return_value=nullcontext()), \
                    patch.object(experiment, 'paired_source') as pairing, \
                    patch.object(experiment, 'close_stopped_run'), \
                    patch.object(experiment, 'run_stage', side_effect=stage):
                experiment.run_batch(folder)
            saved = experiment.read_json(folder / 'manifest.json')
            self.assertEqual(saved['status'], 'completed_with_errors')
            generated = [call for call in calls if call[1] == 'generation']
            functional = [call for call in calls if call[1] == 'functional']
            self.assertEqual(len(generated), 5)
            self.assertEqual(len(functional), 5)
            self.assertEqual(saved['jobs'][3]['stages']['generation']['status'], 'skipped')
            self.assertEqual(pairing.call_count, 2)
            first_functional = next(i for i, call in enumerate(calls) if call[1] == 'functional')
            self.assertTrue(all(call[1] != 'generation' for call in calls[first_functional:]))
            for name, _, args, timeout in generated:
                if name.startswith('answered'):
                    model = name.removeprefix('answered-')
                    self.assertEqual(args[args.index('--planning-source') + 1], 'results/no_answer-' + model)
                    self.assertEqual(timeout, 3 * (900 + 180) + 600)
                else:
                    self.assertNotIn('--planning-source', args)
                    self.assertEqual(timeout, 900 + 3 * (900 + 180) + 600)
            self.assertTrue(all('--allow-partial' in call[2] for call in functional))

    def test_launch_exception_is_recorded(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            with patch.object(experiment.baseline, 'execute', side_effect=OSError('fixture process failure')):
                result = experiment.run_stage(folder, dict(id='probe'), 'generation', ['fixture'], 5)
            self.assertEqual(result['status'], 'failed')
            self.assertEqual(experiment.read_json(folder / 'logs/probe/generation.json'), result)

    def test_input_mutation_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / 'bank.json'
            experiment.write_json(path, dict(version=1))
            manifest = dict(files={'bank.json': experiment.sha256(path)}, qualifications={})
            with patch.object(experiment, 'ROOT', root):
                experiment.verify_inputs(manifest)
                experiment.write_json(path, dict(version=2))
                with self.assertRaisesRegex(ValueError, 'Frozen input changed'):
                    experiment.verify_inputs(manifest)

    def test_prepare_freezes_six_hidden_conditions_and_rejects_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agent = root / 'agents/codex-st-intent-v1'
            bank = root / 'evaluation/clarifications/bank.json'
            for path in (agent / 'start.ps1', bank, bank.with_name('build_bank.py'),
                         root / 'template.project', root / 'baselines/codex/config.toml'):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('fixture', encoding='utf-8')
            tasks = [dict(id='T-%03d' % i, formal_specification=dict(test_cases=[{}] * 10)) for i in range(50)]
            experiment.write_json(root / 'datasets/sample/tasks.json', tasks)
            for name in ('compiler', 'functional', 'dialect'):
                experiment.write_json(root / 'qualified' / name / 'qualification.json',
                    dict(status='pass', template_sha256=experiment.sha256(root / 'template.project')))
            for policy in ('no_answer', 'answered'):
                for model in experiment.MODELS:
                    name = policy.replace('_', '-') + '-' + model
                    experiment.write_json(agent / 'configs' / (name + '.json'),
                        dict(model=model, clarification_policy=policy, formal_specification_visible=False,
                             codesys_template='template.project', collections=['sample'], authentication='chatgpt',
                             results_directory='evaluation/results/' + name))
            files = {p.relative_to(root).as_posix(): experiment.sha256(p) for p in agent.rglob('*.json')}
            with patch.object(experiment, 'ROOT', root), patch.object(experiment, 'AGENT', agent), \
                    patch.object(experiment, 'BANK', bank), patch.object(experiment, 'check_config'), \
                    patch.object(experiment, 'dependency_files', return_value=files):
                folder = experiment.prepare('fixture-batch', 'qualified')
                with self.assertRaises(FileExistsError):
                    experiment.prepare('fixture-batch', 'qualified')
                manifest = experiment.read_json(folder / 'manifest.json')
                experiment.verify_inputs(manifest)
                for item in manifest['snapshots']:
                    self.assertEqual(experiment.sha256(root / item['snapshot']), item['sha256'])
                self.assertEqual(len(manifest['jobs']), 6)
                for i, job in enumerate(manifest['jobs']):
                    self.assertFalse(job['formal_specification_visible'])
                    self.assertEqual(len(job['task_ids']), 50)
                    self.assertEqual(job['planned_cases'], 500)
                    self.assertEqual(job['planning_source'], manifest['jobs'][i - 3]['source'] if i >= 3 else None)
                (root / manifest['jobs'][0]['source']).mkdir(parents=True)
                with self.assertRaises(FileExistsError):
                    experiment.prepare('another-batch', 'qualified')


if __name__ == '__main__':
    unittest.main()
