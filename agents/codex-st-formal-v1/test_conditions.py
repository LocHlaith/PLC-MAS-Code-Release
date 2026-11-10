"""Regression tests for visibility, fresh planning and unattended proof isolation."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import runner
from common import digest as text_digest
from conditions import project_task, build_view, planner_prompt
from verification import read, write, prepare, digest
from worker import export_workspace, record_web_blocker
from test_formal_agent import SOLUTION, TASK

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('formal_batch_test', HERE/'experiment.py')
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


class Conditions(unittest.TestCase):
    def task(self):
        return dict(TASK, collection='course_public', prompt_sha256=text_digest(TASK['prompt']))

    def test_hidden_projection_never_accesses_specification(self):
        class Secret(dict):
            def __getitem__(self, key):
                if key == 'formal_specification':
                    raise AssertionError('Hidden projection accessed private specification')
                return super().__getitem__(key)
        self.assertEqual(set(project_task(Secret(self.task()),False)),{'prompt','prompt_sha256'})

    def test_visible_plan_receives_properties_without_tests_or_interpretations(self):
        projected = project_task(self.task(),True)
        view, _ = build_view(projected,True)
        prompt = planner_prompt(view,'evidence')
        self.assertIn('P00',prompt)
        self.assertNotIn('PRIVATE_',prompt)
        self.assertIn('formal',view.sources())

    def test_six_independent_conditions_use_exact_requested_models(self):
        paths = [p for pattern in ('hidden-answered-*.json','visible-*.json') for p in (HERE/'configs').glob(pattern)]
        self.assertEqual(len(paths),6)
        self.assertEqual({read(p)['model'] for p in paths},set(batch.MODELS))
        for p in paths:
            c = read(p)
            with patch.object(runner.intent,'load_profile',return_value={}):
                batch.check_config(c)
            self.assertEqual(c['max_repairs'],2)
            self.assertEqual(c['planning_mode'],'evidence')

    def test_worker_workspace_contains_only_selected_public_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root/'solution.json',SOLUTION)
            job = prepare(self.task(),root/'solution.json',root/'job','codesys',digest(root/'solution.json'))
            copied = export_workspace(job,root/'worker')
            self.assertEqual((copied/'candidate.st').read_bytes(),(job/'candidate.st').read_bytes())
            files = list((root/'worker/project/datasets').rglob('tasks.json'))
            tasks = [t for p in files for t in read(p)]
            self.assertEqual(len(tasks),1)
            self.assertNotIn('PRIVATE_',str(tasks))
            self.assertFalse((root/'worker/project/evaluation/formal/cases').exists())
            self.assertFalse((root/'worker/project/evaluation/results').exists())
            record_web_blocker(job)
            result = read(job/'web/attempt-01/web-result.json')
            self.assertFalse(result['submitted'])
            self.assertEqual(result['assessment'],'BLOCKED')

    def test_fresh_answered_condition_keeps_generation_and_compiler_repairs(self):
        import generation
        task=self.task()
        task.update(difficulty='easy',evaluation_prompt_sha256='fixture')
        task['formal_specification']=dict(task['formal_specification'],test_cases=[dict(id='PRIVATE_TEST_SENTINEL')])
        config=read(HERE/'configs/hidden-answered-gpt-6.1-sol.json')
        profile=dict(id='fixture',template_sha256='fixture',variant_probe='fixture')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            calls=[]
            def generate(projected,folder,previous,settings,key,runtime):
                self.assertEqual(set(projected),{'prompt','prompt_sha256'})
                self.assertNotIn('PRIVATE_',(folder/'context.md').read_text())
                calls.append(previous)
                write(folder/'solution.json',SOLUTION)
                (folder/'events.jsonl').write_text('')
                return dict(status='pass',usage=None)
            results=[dict(status='compile_error',message='Fixture compiler diagnostic'),dict(status='pass',solution_sha256='fixture')]
            with patch.object(generation,'generate_plan',return_value=(None,dict(status='invalid_plan'))), \
                 patch.object(generation.baseline,'generate',side_effect=generate), \
                 patch.object(generation.baseline,'compile_solution',side_effect=results):
                result=generation.run_task(task,root/'task',config,None,root,profile)
            self.assertEqual(result['status'],'compiled',result)
            self.assertEqual(len(calls),2)
            self.assertIsNone(calls[0])
            self.assertEqual(calls[1]['feedback']['status'],'compile_error')
            self.assertEqual(result['clarification']['policy'],'answered')

    def test_batch_continues_after_a_failed_condition_and_runs_functional_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            jobs=[]
            for index in range(6):
                source=root/('source-'+str(index));source.mkdir()
                write(source/'manifest.json',{})
                jobs.append(dict(id='condition-'+str(index),config='fixture.json',task_ids=['FIXTURE'],
                                 source=str(source),functional=str(root/('functional-'+str(index))),stages={}))
            write(root/'manifest.json',dict(status='prepared',files={},batch_id='fixture',jobs=jobs))
            outcomes=[RuntimeError('Provider unavailable')]+[dict(status='completed',exit_code=0)]*11
            with patch.object(batch.base,'execute',side_effect=outcomes) as execute:
                batch.run_batch(root)
            result=read(root/'manifest.json')
            self.assertEqual(execute.call_count,12)
            self.assertEqual(result['status'],'completed_with_errors')
            self.assertEqual(result['jobs'][0]['stages']['generation']['status'],'failed')
            self.assertTrue(all(j['stages']['functional']['status']=='completed' for j in result['jobs']))


if __name__ == '__main__':
    unittest.main()
