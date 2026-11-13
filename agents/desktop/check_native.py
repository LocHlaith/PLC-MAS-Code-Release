"""Exercise native Codex plugin discovery and MCP calls without a model request."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time

from catalog import ROOT, MODELS


def check(codex, current_home=False, run_id=None):
    context = nullcontext(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) if current_home else tempfile.TemporaryDirectory(prefix='plc-desktop-check-')
    with context as temporary:
        home = Path(temporary)
        if not current_home:
            (home / 'config.toml').write_text(
                '[projects.' + json.dumps(str(ROOT)) + ']\ntrust_level = "trusted"\n', encoding='utf-8')
        env = dict(os.environ, CODEX_HOME=str(home))
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen([codex, 'app-server'], cwd=ROOT, env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            inbox = queue.Queue()
            def collect():
                for line in process.stdout:
                    inbox.put(json.loads(line))
            thread = threading.Thread(target=collect, daemon=True)
            thread.start()
            serial = 0
            def call(method, params):
                nonlocal serial
                serial += 1
                process.stdin.write(json.dumps(dict(id=serial, method=method, params=params)) + '\n')
                process.stdin.flush()
                deadline = time.monotonic() + 50
                while time.monotonic() < deadline:
                    message = inbox.get(timeout=max(.01, deadline - time.monotonic()))
                    if message.get('id') == serial:
                        if 'error' in message:
                            raise RuntimeError(message['error'])
                        return message['result']
                raise TimeoutError(method)
            try:
                call('initialize', dict(clientInfo=dict(name='plc-integration-check', version='1.0.0'),
                                        capabilities=dict(experimentalApi=True)))
                session = call('thread/start', dict(cwd=str(ROOT), ephemeral=True,
                                approvalPolicy='never', sandbox='read-only'))
                thread_id = session['thread']['id']
                inventory = call('mcpServerStatus/list', dict(threadId=thread_id, serverName='plc_mas'))
                found = next(s for s in inventory['data'] if s['name'] == 'plc_mas')
                assert len(found['tools']) == 8, found
                catalog = call('mcpServer/tool/call', dict(threadId=thread_id, server='plc_mas',
                                                        tool='list_choices', arguments={}))
                assert not catalog.get('isError'), catalog
                value = catalog.get('structuredContent') or json.loads(catalog['content'][0]['text'])
                assert [m['id'] for m in value['models']] == list(MODELS)
                invalid = call('mcpServer/tool/call', dict(threadId=thread_id, server='plc_mas',
                    tool='start_formal', arguments=dict(model='invalid', task_id='CP-003')))
                assert invalid.get('isError'), invalid
                if run_id:
                    state = call('mcpServer/tool/call', dict(threadId=thread_id, server='plc_mas',
                        tool='read_run', arguments=dict(run_id=run_id)))
                    assert not state.get('isError'), state
                    value = state.get('structuredContent') or json.loads(state['content'][0]['text'])
                    polled = call('mcpServer/tool/call', dict(threadId=thread_id, server='plc_mas',
                        tool='read_run', arguments=dict(run_id=run_id, after_revision=value['revision'], wait_seconds=2)))
                    assert not polled.get('isError'), polled
                repeated = call('mcpServer/tool/call', dict(threadId=thread_id, server='plc_mas', tool='list_choices', arguments={}))
                assert not repeated.get('isError'), repeated
                return dict(status='pass', client='Codex app-server', tools=len(found['tools']),
                            models=list(MODELS), model_calls=0, persisted_chats=0,
                            configuration='current account' if current_home else 'isolated', run_read=bool(run_id))
            finally:
                process.terminate()
                process.wait(timeout=10)
                process.stdin.close()
                process.stdout.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex', required=True)
    parser.add_argument('--current-home', action='store_true', help='Read the current account configuration without changing it')
    parser.add_argument('--run-id', help='Also read and long-poll this existing run; never start or change it')
    args = parser.parse_args()
    print(json.dumps(check(args.codex, args.current_home, args.run_id), indent=2))
