"""Offline integration checks; no provider, compiler or browser is invoked."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from verification import (assess, assess_local, assess_web, blind, collect_local, combine,
                          digest, engine, local_kit, prepare, public_contract, read,
                          record_local, render, write, SITE, ROOT)

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('formal_agent_under_test', HERE / 'runner.py')
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)
TASK = dict(id='FIXTURE', prompt='''Reset has priority.
## Interface
| Direction | Name | Type | Meaning |
| --- | --- | --- | --- |
| input | `Reset` | `BOOL` | Reset request |
| output | `Q` | `BOOL` | Retained output |
''', prompt_sha256='fixture', formal_specification=dict(
    version='2.0', semantics='scan', conventions=[], properties=[dict(id='P00', definition='Initially Q is FALSE')],
    test_cases='PRIVATE_TEST_SENTINEL', interpretation='PRIVATE_INTERPRETATION_SENTINEL'))
SOLUTION = dict(entry_point='Example', duts=[], pous=[dict(name='Example', kind='function_block',
    declaration='FUNCTION_BLOCK Example\nVAR_INPUT\nReset : BOOL;\nEND_VAR\nVAR_OUTPUT\nQ : BOOL;\nEND_VAR',
    implementation='IF Reset THEN Q := FALSE; END_IF;')])


class WebJobs(unittest.TestCase):
    def job(self, folder):
        original = folder / 'original.json'
        write(original, SOLUTION)
        return prepare(TASK, original, folder / 'formal', 'codesys', digest(original))

    def result(self, job):
        handoff = read(job / 'handoff.json')
        out = job / handoff['output_directory']
        out.mkdir(parents=True)
        (out / 'candidate.st').write_bytes((job / 'candidate.st').read_bytes())
        (out / 'contract.json').write_bytes((job / 'task.json').read_bytes())
        (out / 'properties.txt').write_text('Documented property syntax fixture', encoding='utf-8')
        (out / 'web-evidence.txt').write_text('Synthetic website output, not a live run', encoding='utf-8')
        value = dict(site_url=SITE, task_id='FIXTURE', specification_version='2.0', submitted=True,
            site_result='Fixture pass', assessment='WEB_PASS', checked_property_ids=['P00'],
            method_and_bound='Fixture: finite 5 scans', counterexample_confirmed=False,
            evidence_files=['web-evidence.txt'], sha256={p.name: digest(p) for p in out.iterdir() if p.is_file()})
        write(out / 'web-result.json', value)
        return out, value

    def test_export_preserves_source_and_excludes_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = self.job(root)
            self.assertEqual((job / 'solution.json').read_bytes(), (root / 'original.json').read_bytes())
            self.assertIn(SOLUTION['pous'][0]['implementation'], (job / 'candidate.st').read_text())
            self.assertEqual(read(job / 'task.json'), public_contract(TASK))
            self.assertNotIn('PRIVATE_', (job / 'task.json').read_text())
            self.assertFalse(read(job / 'handoff.json')['submitted'])
            self.assertEqual(assess(job)['status'], 'PENDING')
            with self.assertRaises(FileExistsError):
                prepare(TASK, root / 'original.json', job, 'codesys', digest(root / 'original.json'))

    def test_changed_compiled_artifact_is_rejected_before_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / 'original.json'
            write(original, SOLUTION)
            with self.assertRaisesRegex(ValueError, 'compiler'):
                prepare(TASK, original, root / 'formal', 'codesys', 'wrong')
            self.assertFalse((root / 'formal').exists())

    def test_site_pass_keeps_its_scope_and_never_becomes_proved(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = self.job(Path(tmp))
            self.result(job)
            row = assess(job)
            self.assertEqual(row['web']['status'], 'WEB_PASS')
            self.assertEqual(row['status'], 'PENDING')
            self.assertFalse(row['original_program_proved'])
            self.assertIn('finite', row['web']['method_and_bound'])

    def test_stale_contract_or_source_and_missing_evidence_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = self.job(Path(tmp))
            out, value = self.result(job)
            for name in ('candidate.st', 'contract.json', 'web-evidence.txt', 'properties.txt'):
                path, original = out / name, (out / name).read_bytes()
                path.write_bytes(original + b'changed')
                self.assertEqual(assess(job)['status'], 'ERROR', name)
                path.write_bytes(original)
            value['submitted'] = False
            write(out / 'web-result.json', value)
            self.assertEqual(assess(job)['status'], 'ERROR')

    def test_partial_property_coverage_stays_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = self.job(Path(tmp))
            out, value = self.result(job)
            value['checked_property_ids'] = []
            write(out / 'web-result.json', value)
            self.assertEqual(assess(job)['web']['missing_property_ids'], ['P00'])

    def test_tia_uses_the_existing_serializer(self):
        solution = json.loads(json.dumps(SOLUTION))
        solution['pous'][0]['implementation'] = 'IF #Reset THEN #Q := FALSE; END_IF;'
        self.assertIn('\nBEGIN\n', render(solution, 'tia'))
        self.assertIn('#Q := FALSE', render(solution, 'tia'))


class Integration(unittest.TestCase):
    def test_inherited_task_loop_keeps_contract_out_of_generation(self):
        task = dict(TASK, collection='fixture', difficulty='easy', evaluation_prompt_sha256='fixture',
                    prompt_sha256=agent.intent.digest(TASK['prompt']))
        task['formal_specification'] = dict(TASK['formal_specification'],
                                           test_cases=[dict(id='PRIVATE_TEST_SENTINEL')])
        config = read(HERE / 'configs/no-answer-gpt-6.1-sol.json')
        profile = dict(id='fixture', template_sha256='fixture', variant_probe='fixture')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def generate(projected, folder, previous, settings, key, runtime):
                self.assertEqual(set(projected), {'prompt', 'prompt_sha256'})
                self.assertFalse(settings['formal_specification_visible'])
                self.assertNotIn('PRIVATE_', (folder / 'context.md').read_text())
                write(folder / 'solution.json', SOLUTION)
                (folder / 'events.jsonl').write_text('', encoding='utf-8')
                return dict(status='pass', usage=None)

            def compile_solution(source, output, settings):
                return dict(status='pass', solution_sha256=digest(source))

            with patch.object(agent.intent, 'generate_plan', return_value=(None, dict(status='invalid_plan'))), \
                    patch.object(agent.intent.baseline, 'generate', side_effect=generate), \
                    patch.object(agent.intent.baseline, 'compile_solution', side_effect=compile_solution):
                result = agent.run_task(task, root / 'task', config, None, root, profile)
            self.assertEqual(result['status'], 'compiled', result)
            self.assertEqual(result['formal_verification']['status'], 'ready')
            self.assertIn('formal_specification', read(root / 'task/formal/task.json'))
            self.assertNotIn('PRIVATE_', (root / 'task/formal/task.json').read_text())
            self.assertEqual(read(root / 'task/attempt-00/context.json')['agent'], 'codex-st-formal-v1')

    def test_configurations_keep_parent_settings_in_a_new_namespace(self):
        configs = [p for pattern in ('configs/no-answer-*.json', 'configs/answered-*.json', 'tia/configs/*.json')
                   for p in HERE.glob(pattern)]
        self.assertEqual(len(configs), 12)
        for path in configs:
            base = read(HERE.with_name('codex-st-intent-v1') / path.relative_to(HERE))
            value = read(path)
            self.assertEqual(value['agent'], 'codex-st-formal-v1')
            with patch.object(agent.intent, 'load_profile', return_value={}):
                agent.intent.check_config(value)
            value['agent'] = base['agent']
            value['results_directory'] = value['results_directory'].replace('codex-st-formal-v1', 'codex-st-intent-v1')
            self.assertEqual(value, base)

    def test_parent_sources_match_the_pinned_unmodified_files(self):
        for name, expected in read(HERE / 'parent-lock.json').items():
            self.assertEqual(digest(ROOT / name), expected, name)

    def test_compiled_candidate_gets_a_job_but_not_a_verification_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'task'
            attempt = folder / 'attempt-00'
            attempt.mkdir(parents=True)
            write(attempt / 'solution.json', SOLUTION)
            record = dict(status='compiled', attempts=[dict(attempt=0, compile=dict(
                status='pass', solution_sha256=digest(attempt / 'solution.json')))])
            with patch.object(agent, '_task', return_value=record):
                result = agent.run_task(TASK, folder, {}, None, None, None)
            self.assertEqual(result['status'], 'compiled')
            self.assertEqual(result['formal_verification']['status'], 'ready')
            self.assertEqual(assess(folder / 'formal')['status'], 'PENDING')

    def test_uncompiled_candidate_creates_no_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(agent, '_task', return_value=dict(status='failed', attempts=[])):
                result = agent.run_task(TASK, folder, {}, None, None, None)
            self.assertEqual(result['formal_verification']['status'], 'not_run')
            self.assertFalse((folder / 'formal').exists())


class LocalAndCombined(unittest.TestCase):
    def job(self, root, platform='tia', task=None):
        task = task or engine.tasks()['PC-002']
        source = root / 'solution.json'
        write(source, SOLUTION)
        return prepare(task, source, root / 'job', platform, digest(source))

    def test_both_skills_use_one_frozen_task_and_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = self.job(root)
            kit = local_kit(job, root / 'kit')
            handoff = read(job / 'handoff.json')
            self.assertEqual(set(handoff['backends']), {'local', 'web'})
            self.assertTrue(all((job / name).is_file() for name in handoff['skills'].values()))
            exported = blind.audit(kit)
            self.assertEqual(digest(kit / 'candidate.scl'), handoff['inputs']['candidate.st'])
            self.assertEqual(read(kit / exported['task_file'])[0]['formal_specification'],
                             read(job / 'task.json')['formal_specification'])
            self.assertFalse(list(kit.rglob('reference.scl')))
            self.assertEqual(read(kit / 'evaluation/formal/cases/PC-002/plan.json')['kind'], 'unimplemented')

    def test_codesys_binding_is_required_and_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = self.job(root, 'codesys')
            with self.assertRaisesRegex(ValueError, 'binding'):
                local_kit(job, root / 'kit')
            self.assertFalse((root / 'kit').exists())
            binding = root / 'binding.md'
            binding.write_text('Fixture correspondence argument; not a real source review.', encoding='utf-8')
            kit = local_kit(job, root / 'kit', job / 'candidate.st', binding)
            descriptor = read(job / 'local/kit.json')
            self.assertTrue(descriptor['binding_required'])
            self.assertEqual(descriptor['binding_sha256'], digest(binding))
            exported = blind.audit(kit)
            self.assertEqual(digest(kit / exported['source_binding']['original_source']),
                             read(job / 'handoff.json')['inputs']['candidate.st'])
            self.assertIn('binding/argument.md', exported['files'])
            (kit / 'binding/argument.md').write_text('Changed', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'input changed'):
                blind.audit(kit)

    def test_frozen_contract_cannot_drift_before_local_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = engine.tasks()['PC-002']
            task['formal_specification']['version'] = 'changed-fixture'
            job = self.job(root, task=task)
            with self.assertRaisesRegex(ValueError, 'frozen contract'):
                local_kit(job, root / 'kit')
            self.assertFalse((root / 'kit').exists())

    def test_existing_engine_unknown_is_packed_and_collected_without_new_solver(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = self.job(root)
            kit = local_kit(job, root / 'kit')
            script = ("from pathlib import Path; from evaluation.formal.__main__ import prepare,run,pack; "
                      "Path('tools.json').write_text('{}'); "
                      "w=prepare('PC-002',Path('candidate.scl'),Path('runs/attempt-01')); "
                      "run(w,Path('tools.json')); pack(w)")
            subprocess.run([sys.executable, '-B', '-c', script], cwd=kit, check=True,
                           capture_output=True, text=True)
            row = collect_local(job, kit / 'runs/attempt-01')
            self.assertEqual(row['status'], 'UNKNOWN')
            self.assertFalse(row['original_program_proved'])
            self.assertTrue((job / 'local/attempt-01/evidence.zip').is_file())
            packet = job / 'local/attempt-01/evidence.zip'
            packet.write_bytes(packet.read_bytes() + b'changed')
            self.assertEqual(assess_local(job)['status'], 'ERROR')

    def test_tool_limitations_do_not_become_proof_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = self.job(Path(tmp))
            with self.assertRaises(ValueError):
                record_local(job, 'PROVED', 'Not permitted')
            row = record_local(job, 'BLOCKED', 'Fixture: configured executable unavailable')
            self.assertEqual(row['status'], 'BLOCKED')
            result = combine(row, dict(status='WEB_PASS'))
            self.assertEqual(result['status'], 'UNKNOWN')
            self.assertTrue(result['execution_complete'])
            self.assertFalse(result['original_program_proved'])

    def test_disagreements_and_partial_passes_are_not_voted_away(self):
        cases = [('PROVED', 'WEB_FAIL', True, 'CONFLICT'),
                 ('PROVED', 'WEB_FAIL', False, 'REVIEW_REQUIRED'),
                 ('DISPROVED', 'WEB_PASS', False, 'DISPROVED'),
                 ('UNKNOWN', 'WEB_PASS', False, 'UNKNOWN'),
                 ('PENDING', 'WEB_PASS', False, 'PENDING')]
        for local, web, confirmed, expected in cases:
            row = combine(dict(status=local), dict(status=web, counterexample_confirmed=confirmed))
            self.assertEqual(row['status'], expected)
            self.assertFalse(row['original_program_proved'])


if __name__ == '__main__':
    unittest.main()
