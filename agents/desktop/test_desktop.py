"""Native integration boundary and lifecycle checks; no provider calls."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import catalog
import jobs
import server
import worker
import install
import launch
import runtime
from build_plugins import build


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.work = self.root / ('a' * 32)
        self.work.mkdir()
        self.runs = patch.object(jobs, 'RUNS', self.root)
        self.runs.start()
        jobs.write(self.work / 'request.json', dict(agent_id='codex-st-intent-v1', model='gpt-6.1-sol', platform='codesys', task={'id': 'fixture'}))

    def tearDown(self):
        self.runs.stop()
        self.temp.cleanup()

    def test_all_model_agent_routes_and_platforms(self):
        for agent in catalog.AGENTS:
            for model in catalog.MODELS:
                for platform in (['codesys'] if agent == 'formal' else ['codesys', 'tia']):
                    value = catalog.request(dict(agent=agent, model=model, platform=platform, task_id='CP-003'))
                    self.assertEqual(value['config']['model'], model)
                    self.assertEqual(value['config']['agent'], catalog.AGENTS[agent]['id'])
                    self.assertEqual(value['config'].get('platform', 'codesys'), platform)
                    self.assertEqual(value['task']['formal_specification']['test_cases'], [])

    def test_selection_rejects_silent_fallback(self):
        for changes in [dict(model='gpt-5'), dict(platform='tia', agent='formal'),
                        dict(agent='intent', specification_visible=True), dict(task_id='../secrets'),
                        dict(prompt='x'), dict(clarification='anything')]:
            with self.assertRaises(ValueError):
                catalog.request(dict(dict(agent='compile', model='gpt-6.1-sol', task_id='CP-003'), **changes))

    def test_public_projection_drops_answers_and_unknown_fields(self):
        task = dict(id='CUSTOM', prompt='public', test_cases=['SECRET'], reference='SECRET',
                    formal_specification=dict(version='1', properties=[dict(id='P1')], test_cases=['SECRET'], oracle='SECRET'))
        result = catalog.public_task(task)
        self.assertNotIn('SECRET', json.dumps(result))
        self.assertEqual(result['formal_specification']['properties'][0]['id'], 'P1')

    def test_custom_formal_requires_contract(self):
        with self.assertRaises(ValueError):
            catalog.request(dict(agent='formal', model='gpt-6.1-sol', prompt='Write an interlock.'))

    def test_configuration_cannot_replace_the_selected_model(self):
        with patch.object(catalog, 'read', return_value=dict(agent='codex-st-compile-v1', model='different')):
            with self.assertRaises(ValueError):
                catalog.request(dict(agent='compile', model='gpt-6.1-sol', prompt='A fixed interface.'))

    def test_job_id_cannot_escape(self):
        for name in ['../x', '/tmp', 'a' * 32 + '/..', 'unknown']:
            with self.assertRaises(ValueError):
                jobs.folder(name)

    def test_clarification_blocks_and_forwards_user_reply(self):
        questions = [dict(id='Q1', question='Reset first?', alternatives=['Yes', 'No'])]
        def original(task, questions, policy):
            return dict(transcript=[dict(id='Q1', question='Reset first?', answer='unavailable', status='unavailable')],
                        routing=[dict(id='Q1', disposition='withheld', answer_characters=0)])
        result = []
        thread = threading.Thread(target=lambda: result.append(worker.responder(self.work, 'interactive', original)({}, questions, 'no_answer')))
        thread.start()
        for _ in range(100):
            if (self.work / 'status.json').exists():
                break
            time.sleep(.01)
        self.assertTrue(thread.is_alive())
        with self.assertRaises(ValueError):
            jobs.answer(self.work.name, {'Q2': 'Yes'})
        jobs.answer(self.work.name, {'Q1': 'Yes, reset takes priority.'})
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result[0]['transcript'][0]['answer'], 'Yes, reset takes priority.')
        self.assertEqual(result[0]['answered'], 1)

    def test_long_poll_returns_changed_phase(self):
        first = jobs.phase(self.work, 'generation')
        timer = threading.Timer(.2, lambda: jobs.phase(self.work, 'compilation'))
        timer.start()
        result = jobs.status(self.work.name, first['revision'], 2)
        timer.join()
        self.assertEqual(result['phase'], 'compilation')

    def test_cancel_owned_child_process(self):
        jobs.phase(self.work, 'generation')
        timer = threading.Timer(.3, lambda: jobs.cancel(self.work.name))
        timer.start()
        start = time.monotonic()
        with self.assertRaises(worker.Cancelled):
            worker.execution(self.work)([sys.executable, '-c', 'import time; time.sleep(20)'], self.root, None,
                                        self.root / 'stdout', self.root / 'stderr', 30)
        timer.join()
        self.assertLess(time.monotonic() - start, 5)

    def test_process_exit_is_not_success(self):
        result = worker.execution(self.work)([sys.executable, '-c', 'raise SystemExit(7)'], self.root, None,
                                             self.root / 'stdout', self.root / 'stderr', 5)
        self.assertEqual(result['status'], 'process_error')
        self.assertEqual(result['exit_code'], 7)

    def test_web_pending_cannot_complete(self):
        jobs.write(self.work / 'candidate/formal/handoff.json', dict(output_directory='web/attempt-01'))
        jobs.phase(self.work, 'awaiting_web')
        with self.assertRaises(ValueError):
            jobs.finalize(self.work.name)
        self.assertEqual(jobs.status(self.work.name)['phase'], 'awaiting_web')
        self.assertTrue(jobs.cancel(self.work.name)['cancellation_requested'])
        self.assertEqual(jobs.status(self.work.name)['phase'], 'cancelled')

    def test_web_collection_uses_frozen_attempt_directory(self):
        job = self.work / 'candidate/formal'
        jobs.write(job / 'handoff.json', dict(output_directory='web/attempt-01'))
        jobs.write(job / 'web/attempt-01/web-result.json', {})
        jobs.write(job / 'formal-summary.json', dict(jobs=1, results=[dict(web=dict(evidence='web/attempt-01/web-result.json', status='BLOCKED'))]))
        jobs.write(self.work / 'outcome.json', dict(status='compiled'))
        jobs.phase(self.work, 'awaiting_web')
        self.assertEqual(Path(jobs.status(self.work.name)['web_handoff']['output_directory']), job / 'web/attempt-01')
        with patch.object(jobs.subprocess, 'run', return_value=SimpleNamespace(returncode=0)):
            result = jobs.finalize(self.work.name)
        self.assertEqual(result['phase'], 'completed')
        self.assertEqual(result['outcome']['formal']['results'][0]['web']['status'], 'BLOCKED')

    def test_desktop_auth_never_rewrites_login_configuration(self):
        config = self.root / 'config.toml'
        config.write_text('[mcp_servers.private]\ncommand="preserve"\n', encoding='utf-8')
        before = config.read_bytes()
        base = SimpleNamespace(provider_config=lambda _: 'baselines/codex/config.chatgpt.toml')
        with patch.dict(os.environ, PLC_MAS_CHATGPT_HOME=str(self.root)):
            overrides = worker.desktop_auth(base, dict(authentication='chatgpt'))
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual(base.codex_environment({})['CODEX_HOME'], str(self.root))
        self.assertIn('"model"="gpt-6.1-sol"', overrides)
        self.assertIn('"mcp_servers"."private"."enabled"=false', overrides)

    def test_real_agent_routes_with_simulated_external_operations(self):
        fixture = Path(__file__).with_name('route_fixture.py')
        for agent in catalog.AGENTS:
            for platform in (['codesys'] if agent == 'formal' else ['codesys', 'tia']):
                for model in catalog.MODELS:
                    with self.subTest(agent=agent, platform=platform, model=model):
                        result = subprocess.run([sys.executable, '-B', str(fixture), agent, model, platform],
                            capture_output=True, text=True, encoding='utf-8', timeout=30)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_installer_preserves_other_configuration(self):
        original = '[mcp_servers.existing]\ncommand = "preserve"\n'
        value = install.configuration(original, self.root, sys.executable)
        self.assertTrue(value.startswith(original.strip()))
        self.assertEqual(value, install.configuration(value, self.root, sys.executable))
        with self.assertRaises(ValueError):
            install.configuration('[mcp_servers.plc_mas]\ncommand="existing"\n')

    def test_stdio_handshake_catalog_and_validation(self):
        messages = [dict(jsonrpc='2.0', id=1, method='initialize', params=dict(protocolVersion='2024-11-05')),
                    dict(jsonrpc='2.0', id=2, method='tools/list'),
                    dict(jsonrpc='2.0', id=3, method='tools/call', params=dict(name='start_formal', arguments=dict(model='invalid', task_id='CP-003')))]
        process = subprocess.run([sys.executable, '-B', str(Path(server.__file__))],
                                 input=''.join(json.dumps(m) + '\n' for m in messages), capture_output=True, text=True, timeout=10)
        self.assertEqual(process.returncode, 0, process.stderr)
        replies = {row['id']: row for row in map(json.loads, process.stdout.splitlines())}
        self.assertEqual(replies[1]['result']['serverInfo']['name'], 'plc-mas')
        self.assertEqual(len(replies[2]['result']['tools']), 8)
        self.assertTrue(replies[3]['result']['isError'])

    def test_generated_plugins_match_sources(self):
        self.assertEqual(build(check=True), 37)

    def test_runtime_probe_rejects_mislabelled_python(self):
        info = dict(executable='labelled-3.13/python.exe', version=[3, 10, 19],
                    implementation='CPython', compiler='MSC v.1944')
        with patch.object(runtime.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout=json.dumps(info))):
            self.assertIsNone(runtime.probe(info['executable']))
        with patch.object(runtime.subprocess, 'run', return_value=SimpleNamespace(returncode=1, stdout='')):
            self.assertIsNone(runtime.probe('missing-tomllib/python.exe'))

    def test_retries_share_one_worker_and_reject_changed_inputs(self):
        args = dict(agent='intent', model='gpt-6.1-sol', task_id='CP-003', request_id='b' * 32)
        runtime.select_runtime()  # Probe real Python before replacing the worker's process boundary.
        with patch.object(jobs.subprocess, 'Popen', return_value=SimpleNamespace(pid=12345)) as spawn:
            first = jobs.start(args)
            second = jobs.start(args)
            self.assertEqual(first['run_id'], args['request_id'])
            self.assertEqual(second['run_id'], first['run_id'])
            self.assertEqual(spawn.call_count, 1)
            self.assertIn('launch.py', ' '.join(spawn.call_args.args[0]))
            with self.assertRaises(ValueError):
                jobs.start(dict(args, model='kimi-k3.1-pro'))
        for invalid in ('../escape', '', 'A' * 32):
            with self.assertRaises(ValueError):
                jobs.start(dict(args, request_id=invalid))

    def test_worker_spawn_and_import_failures_are_terminal(self):
        args = dict(agent='intent', model='gpt-6.1-sol', task_id='CP-003', request_id='c' * 32)
        runtime.select_runtime()
        with patch.object(jobs.subprocess, 'Popen', side_effect=OSError('unavailable')):
            self.assertEqual(jobs.start(args)['phase'], 'failed')
        jobs.phase(self.work, 'queued')
        with patch.dict(sys.modules, worker=None), patch('sys.stderr', io.StringIO()):
            self.assertEqual(launch.launch(self.work), 1)
        self.assertEqual(jobs.status(self.work.name)['phase'], 'failed')

    def test_bootstrap_retains_redirected_stdio(self):
        script = ('import sys; sys.path.insert(0,' + repr(str(Path(__file__).parent.resolve())) + '); '
                  'import runtime; runtime.supported=lambda info: False; '
                  'runtime.select_runtime=lambda: dict(executable=sys.executable); '
                  'sys.argv=[' + repr(str(Path(server.__file__))) + ']; runtime.ensure_runtime()')
        message = json.dumps(dict(jsonrpc='2.0', id=1, method='initialize', params=dict(protocolVersion='2025-06-18')))
        result = subprocess.run([sys.executable, '-B', '-c', script], input=message + '\n',
                                capture_output=True, text=True, encoding='utf-8', timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['result']['serverInfo']['name'], 'plc-mas')

    def test_open_stdio_connection_unicode_and_concurrent_poll(self):
        state = jobs.phase(self.work, 'queued')
        script = ('import sys,runpy; sys.path.insert(0,' + repr(str(Path(__file__).parent.resolve())) + '); '
                  'import jobs; from pathlib import Path; jobs.RUNS=Path(' + repr(str(self.root)) + '); '
                  'runpy.run_module("server",run_name="__main__")')
        process = subprocess.Popen([sys.executable, '-u', '-B', '-c', script], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8')
        inbox = queue.Queue()
        def collect():
            for line in process.stdout:
                inbox.put(json.loads(line))
        reader = threading.Thread(target=collect, daemon=True)
        reader.start()
        def send(ident, method, **params):
            process.stdin.write(json.dumps(dict(jsonrpc='2.0', id=ident, method=method, params=params), ensure_ascii=False) + '\n')
            process.stdin.flush()
        try:
            send(1, 'initialize', protocolVersion='2025-06-18')
            self.assertEqual(inbox.get(timeout=5)['id'], 1)
            send(2, 'tools/call', name='read_run', arguments=dict(run_id=self.work.name, after_revision=state['revision'], wait_seconds=2))
            send(3, 'tools/call', name='list_choices', arguments={}, _meta={'label': '中文连接检查'})
            reply = inbox.get(timeout=1.5)
            self.assertEqual(reply['id'], 3)
            self.assertFalse(reply['result']['isError'])
            self.assertEqual(inbox.get(timeout=4)['id'], 2)
            send(4, 'ping')
            self.assertEqual(inbox.get(timeout=2)['id'], 4)
        finally:
            process.stdin.close()
            process.wait(timeout=5)
            reader.join(timeout=2)
            process.stdout.close()


if __name__ == '__main__':
    unittest.main()
