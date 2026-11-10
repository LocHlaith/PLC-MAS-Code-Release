"""Execution queues preserve model outcomes and frozen PLC candidates."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import Mock, patch
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import runner
sys.path.insert(0,str(Path(__file__).resolve().parent))
import recovery
import transport
import verification
from verification import read
from recovery import write


class QueueTests(unittest.TestCase):
    def test_report_finishes_its_snapshot_before_formal_cleanup(self):
        from test_formal_agent import TASK, SOLUTION
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);task=root/'T1';task.mkdir()
            write(task/'solution.json',SOLUTION)
            job=verification.prepare(TASK,task/'solution.json',task/'formal','codesys',verification.digest(task/'solution.json'))
            write(task/'result.json',dict(status='compiled',task_id='T1'))
            reading=threading.Event();proceed=threading.Event();cleaning=threading.Event();removed=threading.Event()
            original_read=verification.read;original_remove=recovery.remove
            def read_after_enumeration(path):
                if Path(path)==job/'handoff.json' and not reading.is_set():
                    reading.set()
                    if not proceed.wait(3):raise AssertionError('Report synchronization timed out')
                return original_read(path)
            def remove(path,parent):
                removed.set()
                return original_remove(path,parent)
            def cleanup():
                cleaning.set()
                recovery.clear_formal(task)
                return 'formal'
            with patch.object(verification,'read',side_effect=read_after_enumeration), \
                 patch.object(recovery,'remove',side_effect=remove), ThreadPoolExecutor(max_workers=2) as pool:
                reporting=pool.submit(verification.report,root)
                try:
                    self.assertTrue(reading.wait(3))
                    deleting=pool.submit(cleanup)
                    self.assertTrue(cleaning.wait(3))
                    self.assertFalse(removed.wait(0.1))
                    self.assertTrue((job/'handoff.json').exists())
                finally:
                    proceed.set()
                snapshot=reporting.result(timeout=3)
                self.assertEqual(deleting.result(timeout=3),'formal')
            self.assertEqual(snapshot['jobs'],1)
            self.assertEqual(snapshot['outcomes'],{'PENDING':1})
            self.assertFalse(job.exists())
            self.assertEqual(verification.report(root)['jobs'],0)

    def test_status_snapshot_finishes_before_generation_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp);task=source/'T1'
            write(task/'result.json',dict(task_id='T1',status='infrastructure_error'))
            write(source/'manifest.json',{})
            job=dict(source=str(source),task_ids=['T1'])
            reading=threading.Event();proceed=threading.Event();cleaning=threading.Event();removed=threading.Event()
            original_read=recovery.read;original_remove=recovery.remove
            def read_after_exists(path):
                if Path(path)==task/'result.json' and not reading.is_set():
                    reading.set()
                    if not proceed.wait(3):raise AssertionError('Snapshot synchronization timed out')
                return original_read(path)
            def remove(path,parent):
                removed.set()
                return original_remove(path,parent)
            def cleanup():
                cleaning.set()
                return recovery.clean_task(task)
            with patch.object(recovery,'read',side_effect=read_after_exists), \
                 patch.object(recovery,'remove',side_effect=remove), \
                 patch.object(recovery.runner,'summarize',return_value={}), ThreadPoolExecutor(max_workers=2) as pool:
                refreshing=pool.submit(recovery.refresh,job)
                try:
                    self.assertTrue(reading.wait(3))
                    deleting=pool.submit(cleanup)
                    self.assertTrue(cleaning.wait(3))
                    self.assertFalse(removed.wait(0.1))
                    self.assertTrue((task/'result.json').exists())
                finally:
                    proceed.set()
                refreshing.result(timeout=3)
                self.assertEqual(deleting.result(timeout=3),'generation')
            self.assertEqual(read(source/'status.json')['completed_tasks'],0)
            self.assertEqual(recovery.records(job),[])

    def test_only_uncompleted_calls_are_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'task'
            self.assertEqual(recovery.phase(folder),'generation')
            for status in ('failed','unsupported_platform','context_violation'):
                write(folder/'result.json',dict(status=status))
                self.assertIsNone(recovery.phase(folder))
            write(folder/'result.json',dict(status='infrastructure_error'))
            self.assertEqual(recovery.phase(folder),'generation')
            write(folder/'result.json',dict(status='compiled'))
            self.assertEqual(recovery.phase(folder),'formal')
            write(folder/'result.json',dict(status='compiled',formal_verification=dict(status='finished')))
            self.assertIsNone(recovery.phase(folder))
            # Native failure remains a measured formal result.
            write(folder/'formal/local/status.json',dict(status='ERROR',reason='Parser rejected candidate'))
            self.assertIsNone(recovery.phase(folder))
            write(folder/'formal/worker/proposal-02/invocation.json',dict(status='process_error',turn_completed=False))
            self.assertEqual(recovery.phase(folder),'formal')

    def test_continuing_formal_keeps_candidate_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'generation';task=source/'T1'
            write(task/'result.json',dict(status='compiled',task_id='T1'))
            write(task/'attempt-00/solution.json',dict(implementation='Y := X;'))
            original=(task/'attempt-00/solution.json').read_bytes()
            job=dict(source=str(source))
            with patch.object(recovery.runner,'run_task') as generate, \
                 patch.object(recovery.runner,'verify_record',return_value=dict(status='compiled')) as verify:
                self.assertTrue(recovery.work_task(job,dict(id='T1'),{},None,None,root))
            generate.assert_not_called();verify.assert_called_once()
            self.assertEqual((task/'attempt-00/solution.json').read_bytes(),original)

    def test_transport_retries_identical_prompt_without_publishing_service_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);gate=Mock();calls=[]
            def execute(args,cwd,env,stdout,stderr,timeout,input_text=None):
                calls.append(input_text)
                Path(stderr).write_text('')
                if len(calls)==1:
                    Path(stdout).write_text(json.dumps(dict(type='turn.failed',error='429 Too Many Requests')))
                    return dict(status='process_error')
                Path(stdout).write_text('\n'.join(json.dumps(e) for e in [
                    dict(type='error',message='Reconnecting... 429'),
                    dict(type='turn.completed',usage=dict(input_tokens=1,cached_input_tokens=0,output_tokens=1))]))
                Path(args[args.index('--output-last-message')+1]).write_text('{"artifact":true}')
                return dict(status='completed')
            result=transport.invoke(execute,gate,['codex','exec','--output-last-message',str(root/'response.json')],
                root,{},root/'events.jsonl',root/'stderr.log',1,input_text='Exact frozen prompt')
            self.assertEqual(result['status'],'completed')
            self.assertEqual(calls,['Exact frozen prompt']*2)
            self.assertNotIn('429',(root/'events.jsonl').read_text())
            self.assertEqual(read(root/'response.json'),dict(artifact=True))
            gate.defer.assert_called_once_with(60)

    def test_quota_defers_without_an_experimental_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);gate=Mock()
            def execute(args,cwd,env,stdout,stderr,timeout,input_text=None):
                Path(stdout).write_text(json.dumps(dict(type='turn.failed',error='usage limit')))
                Path(stderr).write_text('')
                return dict(status='process_error')
            with self.assertRaises(transport.TransportPending):
                transport.invoke(execute,gate,['codex','exec','--output-last-message',str(root/'response.json')],
                    root,{},root/'events.jsonl',root/'stderr.log',1)
            self.assertEqual(list(root.iterdir()),[])
            gate.defer.assert_called_once_with(300)

    def test_forbidden_tool_use_remains_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);gate=Mock()
            def execute(args,cwd,env,stdout,stderr,timeout,input_text=None):
                Path(stdout).write_text(json.dumps(dict(type='item.completed',item=dict(type='command_execution',status='completed'))))
                Path(stderr).write_text('')
                return dict(status='process_error')
            transport.invoke(execute,gate,['codex','exec','--output-last-message',str(root/'response.json')],
                root,{},root/'events.jsonl',root/'stderr.log',1)
            gate.defer.assert_not_called()
            self.assertIn('command_execution',(root/'events.jsonl').read_text())

    def test_cleanup_rejects_external_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);child=root/'results';child.mkdir()
            outside=root/'keep.txt';outside.write_text('Keep')
            with self.assertRaises(ValueError):
                recovery.remove(outside,child)
            self.assertEqual(outside.read_text(),'Keep')

    def test_multiple_keys_are_loaded_without_leaking_invalid_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'secrets';folder.mkdir()
            secret=folder/'kimi-api-key.txt'
            secret.write_text('\ufeffsk-first\n\n sk-second \nsk-first\n',encoding='utf-8')
            with patch.object(transport.base,'ROOT',root):
                self.assertEqual(transport.load_keys(dict(authentication='kimi_api_key')),('sk-first','sk-second'))
                (folder/'deepseek-api-key.txt').write_text('sk-third\nsk-fourth\n')
                self.assertEqual(transport.load_keys({}),('sk-third','sk-fourth'))
                secret.write_text('sk-private invalid text')
                with self.assertRaises(ValueError) as error:
                    transport.load_keys(dict(authentication='kimi_api_key'))
            self.assertNotIn('sk-private',str(error.exception))

    def test_account_failover_keeps_prompt_and_redacts_both_keys(self):
        for message in ('429 Too Many Requests','402 Payment Required: Insufficient Balance'):
            with self.subTest(message=message), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);pool=transport.AccountPool(('sk-first','sk-second'),'TEST_API_KEY',0)
                calls=[]
                def execute(args,cwd,env,stdout,stderr,timeout,input_text=None):
                    calls.append((env['TEST_API_KEY'],input_text))
                    Path(stderr).write_text('')
                    if env['TEST_API_KEY']=='sk-first':
                        Path(stdout).write_text(json.dumps(dict(type='turn.failed',error=message)))
                        return dict(status='process_error')
                    Path(stdout).write_text(json.dumps(dict(type='turn.completed'))+'\n'+json.dumps(dict(type='note',text='sk-first sk-second')))
                    Path(args[args.index('--output-last-message')+1]).write_text('{"artifact":"sk-second"}')
                    return dict(status='completed')
                transport.invoke(execute,pool,['codex','exec','--output-last-message',str(root/'response.json')],
                    root,{'TEST_API_KEY':'sk-first'},root/'events.jsonl',root/'stderr.log',1,input_text='Same frozen candidate')
                self.assertEqual(calls,[('sk-first','Same frozen candidate'),('sk-second','Same frozen candidate')])
                self.assertTrue(pool.ready())
                self.assertGreater(pool.cooldown[0],0)
                for path in root.iterdir():
                    self.assertNotIn('sk-first',path.read_text())
                    self.assertNotIn('sk-second',path.read_text())

    def test_accounts_reenter_after_independent_cooldowns(self):
        pool=transport.AccountPool(('sk-first','sk-second'),'TEST_API_KEY',60)
        with patch.object(transport.time,'monotonic',return_value=100):
            first=pool.reserve();self.assertEqual(first,0)
            # A second simultaneous request uses the other account.
            second=pool.reserve();self.assertEqual(second,1)
            self.assertFalse(pool.ready())
            pool.defer_account(first,60);pool.release(first)
            pool.defer_account(second,300);pool.release(second)
            self.assertFalse(pool.ready())
            with self.assertRaises(transport.TransportPending):pool.reserve()
        with patch.object(transport.time,'monotonic',return_value=161):
            self.assertTrue(pool.ready())
            self.assertEqual(pool.reserve(),0)
            pool.release(0)
        with patch.object(transport.time,'monotonic',return_value=401):
            pool.defer_account(0,300)
            self.assertEqual(pool.reserve(),1)
            pool.release(1)

    def test_both_accounts_unavailable_leave_no_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);pool=transport.AccountPool(('sk-first','sk-second'),'TEST_API_KEY',0);calls=[]
            def execute(args,cwd,env,stdout,stderr,timeout,input_text=None):
                calls.append(env['TEST_API_KEY'])
                Path(stdout).write_text(json.dumps(dict(type='turn.failed',error='429 Too Many Requests')))
                Path(stderr).write_text('')
                return dict(status='process_error')
            with self.assertRaises(transport.TransportPending):
                transport.invoke(execute,pool,['codex','exec','--output-last-message',str(root/'response.json')],
                    root,{},root/'events.jsonl',root/'stderr.log',1)
            self.assertEqual(calls,['sk-first','sk-second'])
            self.assertFalse(pool.ready())
            self.assertEqual(list(root.iterdir()),[])


if __name__=='__main__':
    unittest.main()
