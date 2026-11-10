"""Checkpoint and queue tests prevent repeated paid work and delayed course tests."""
from pathlib import Path
from contextlib import nullcontext
import tempfile
import sys
import unittest
from unittest.mock import patch

import runner
sys.path.insert(0,str(Path(__file__).resolve().parent))
import generation
import recovery
import verification
import worker
from transport import TransportPending
from test_formal_agent import TASK, SOLUTION
from common import digest


class Checkpoints(unittest.TestCase):
    def test_formal_report_excludes_candidates_outside_manifest_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            recovery.write(root/'manifest.json',dict(task_ids=['CP-001']))
            for task_id in ('CP-001','LP-001'):
                recovery.write(root/task_id/'formal/handoff.json',dict(format='plc-mas-integrated-verification-v1'))
            with patch.object(verification,'assess',side_effect=lambda p:dict(task_id=p.parent.name,status='UNKNOWN')):
                result=verification.report_data(root)
            self.assertEqual(result['jobs'],1)
            self.assertEqual([r['task_id'] for r in result['results']],['CP-001'])

    def test_scoped_completion_never_loads_paused_provider_or_tests_other_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for collection,task in [('course_public','CP-001'),('library_primitives','LP-001'),('process_control','PC-001')]:
                recovery.write(root/'datasets'/collection/'tasks.json',[dict(id=task,collection=collection)])
            config=dict(model='gpt',authentication='chatgpt')
            recovery.write(root/'gpt.json',config)
            jobs=[dict(id=m,model=m,config=m+'.json',source=m,task_ids=['CP-001','LP-001'],stages={}) for m in ('gpt','kimi')]
            recovery.write(root/'manifest.json',dict(status='prepared',files={},jobs=jobs,
                execution_policy=dict(priority_collection='course_public',priority_models=['gpt'],paused_models=['kimi'],task_ids=['CP-001'])))
            with patch.object(recovery,'ROOT',root),patch.dict(recovery.os.environ,{'LOCALAPPDATA':tmp}), \
                 patch.object(recovery.experiment,'check_config',return_value={}),patch.object(recovery.base,'preflight'), \
                 patch.object(recovery,'install'),patch.object(recovery,'services',return_value=nullcontext({})) as services, \
                 patch.object(recovery,'phase',return_value=None),patch.object(recovery,'functional_stage',return_value=True) as stage, \
                 patch.object(recovery,'functional_job',return_value=True) as final_tests,patch.object(recovery,'refresh'), \
                 patch.object(recovery,'audit'),patch.object(recovery.experiment,'summarize'):
                recovery.run(root)
            services.assert_called_once_with([config],2)
            self.assertEqual(stage.call_args.args[0]['task_ids'],['CP-001'])
            self.assertEqual(final_tests.call_count,1)
            self.assertEqual(final_tests.call_args.args[0]['task_ids'],['CP-001'])
            result=recovery.read(root/'manifest.json')
            self.assertEqual(result['status'],'completed')
            self.assertEqual(result['jobs'][1]['stages'],{})
            self.assertEqual(result['jobs'][0]['stages']['functional']['task_ids'],['CP-001'])

    def test_course_scope_excludes_other_tasks_and_paused_model(self):
        jobs=[dict(id=m,model=m,task_ids=['CP-001','LP-001'],stages={}) for m in ('gpt','deep','kimi')]
        batch=dict(jobs=jobs,execution_policy=dict(priority_collection='course_public',priority_models=['gpt','deep'],paused_models=['kimi'],task_ids=['CP-001']))
        tasks={'CP-001':dict(collection='course_public'),'LP-001':dict(collection='library_primitives')}
        groups=recovery.schedule_groups(batch,tasks)
        self.assertEqual(len(groups),1)
        self.assertEqual([i['job']['model'] for i in groups[0]],['gpt','deep'])
        self.assertTrue(all(i['task_ids']==['CP-001'] and i['job']['task_ids']==['CP-001'] for i in groups[0]))
        groups[0][0]['job']['stages']['functional']={'status':'completed'}
        self.assertEqual(jobs[0]['stages']['functional']['status'],'completed')
        self.assertTrue(all(j['task_ids']==['CP-001','LP-001'] for j in jobs))

    def test_result_read_recovers_from_sharing_violation(self):
        with patch.object(Path,'read_text',side_effect=[PermissionError('File occupied'),'{}']) as read_text,patch.object(verification.time,'sleep'):
            self.assertEqual(verification.read('result.json'),{})
        self.assertEqual(read_text.call_count,2)

    def test_result_read_does_not_hide_persistent_access_failure(self):
        with patch.object(Path,'read_text',side_effect=PermissionError('Access denied')) as read_text,patch.object(verification.time,'sleep'):
            with self.assertRaises(PermissionError):
                verification.read('result.json')
        self.assertEqual(read_text.call_count,8)

    def test_course_groups_exclude_paused_model_and_finish_first(self):
        jobs=[dict(id=m,model=m,task_ids=['CP-001','LP-001']) for m in ('gpt','deep','kimi')]
        batch=dict(jobs=jobs,execution_policy=dict(priority_collection='course_public',priority_models=['gpt','deep'],paused_models=['kimi']))
        tasks={'CP-001':dict(collection='course_public'),'LP-001':dict(collection='library_primitives')}
        groups=recovery.schedule_groups(batch,tasks)
        self.assertEqual(len(groups),2)
        self.assertEqual([i['job']['model'] for i in groups[0]],['gpt','deep'])
        self.assertTrue(all(i['task_ids']==['CP-001'] for i in groups[0]))
        self.assertTrue(all(i['task_ids']==['LP-001'] for i in groups[1]))

    def test_ready_course_condition_can_test_before_the_other_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            gpt=dict(job=dict(id='gpt',source=str(root/'gpt'),task_ids=['CP-001','LP-001']),task_ids=['CP-001'])
            deep=dict(job=dict(id='deep',source=str(root/'deep'),task_ids=['CP-001','LP-001']),task_ids=['CP-001'])
            recovery.write(root/'gpt/CP-001/result.json',dict(status='compiled',formal_verification=dict(status='finished')))
            self.assertTrue(recovery.cohort_ready(gpt))
            self.assertFalse(recovery.cohort_ready(deep))
            with patch.object(recovery,'functional_job',return_value=True) as run_tests:
                self.assertTrue(recovery.functional_stage(gpt))
            run_tests.assert_called_once_with(gpt['job'],['CP-001'])

    def test_atomic_write_retries_sharing_violation_without_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'record.json';verification.write(path,dict(value='old'))
            original=verification.os.replace;calls=[]
            def replace(source,target):
                calls.append(1)
                if len(calls)==1:
                    self.assertEqual(verification.read(path),dict(value='old'))
                    raise PermissionError('Shared reader')
                return original(source,target)
            with patch.object(verification.os,'replace',side_effect=replace),patch.object(verification.time,'sleep'):
                verification.write(path,dict(value='new'))
            self.assertEqual(verification.read(path),dict(value='new'))
            self.assertEqual(list(Path(tmp).iterdir()),[path])

    def test_formal_cleanup_keeps_completed_proof_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'T1'
            recovery.write(folder/'result.json',dict(status='compiled'))
            response=folder/'formal/worker/proposal-01/response.json'
            recovery.write(response,dict(candidate_scl='Preserved proof'))
            original=response.read_bytes()
            self.assertEqual(recovery.clean_task(folder),'formal')
            self.assertEqual(response.read_bytes(),original)

    def test_completed_proof_model_call_and_native_stage_do_not_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'proposal';folder.mkdir()
            schema=dict(type='object')
            import json
            (folder/'instruction.txt').write_text('prompt\n\nOutput schema:\n'+json.dumps(schema))
            recovery.write(folder/'schema.json',schema)
            recovery.write(folder/'response.json',dict(proof='saved'))
            recovery.write(folder/'invocation.json',dict(status='completed',turn_completed=True))
            recovery.write(folder/'native.json',dict(status='completed'))
            (folder/'events.jsonl').write_text('{"type":"turn.completed"}\n')
            with patch.object(worker.baseline,'execute') as execute:
                worker.call_model(folder,root,{},None,root,'prompt',1,schema)
                worker.native_command(root,[],folder,'native')
            execute.assert_not_called()

    def test_completed_plan_and_code_survive_later_unavailable_steps(self):
        task=dict(TASK,collection='course_public',difficulty='easy',prompt_sha256=digest(TASK['prompt']),evaluation_prompt_sha256='fixture')
        task['formal_specification']=dict(task['formal_specification'],test_cases=[])
        config=verification.read(Path(__file__).parent/'configs/hidden-answered-gpt-6.1-sol.json')
        profile=dict(id='fixture',template_sha256='fixture',variant_probe='fixture')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'T1';count={'plan':0,'code':0,'compile':0}
            def plan(view,directory,settings,key,runtime):
                count['plan']+=1;directory.mkdir()
                record=dict(status='invalid_plan',source_hashes=view.hashes())
                recovery.write(directory/'generation.json',record)
                recovery.write(directory/'sources.json',view.sources())
                return None,record
            def code(projected,directory,previous,settings,key,runtime):
                count['code']+=1
                if count['code']==1:raise TransportPending('Model response pending')
                recovery.write(directory/'solution.json',SOLUTION)
                (directory/'events.jsonl').write_text('')
                return dict(status='pass',solution_sha256=verification.digest(directory/'solution.json'))
            def compile_solution(path,output,settings):
                count['compile']+=1
                if count['compile']==1:raise OSError('Compiler temporarily unavailable')
                return dict(status='pass',solution_sha256=verification.digest(path))
            with patch.object(generation,'generate_plan',side_effect=plan),patch.object(generation.baseline,'generate',side_effect=code),patch.object(generation.baseline,'compile_solution',side_effect=compile_solution):
                first=generation.run_task(task,folder,config,None,root,profile)
                self.assertEqual(first['status'],'infrastructure_error');recovery.clean_task(folder)
                second=generation.run_task(task,folder,config,None,root,profile)
                self.assertEqual(second['status'],'infrastructure_error');recovery.clean_task(folder)
                third=generation.run_task(task,folder,config,None,root,profile)
                self.assertEqual(third['status'],'compiled',third)
            self.assertEqual(count,dict(plan=1,code=2,compile=2))


if __name__=='__main__':unittest.main()
