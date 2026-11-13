"""Dependency-free stdio MCP tools for the native Codex conversation."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import threading

from runtime import ensure_runtime
if __name__ == '__main__':
    ensure_runtime()

import catalog
import jobs

_output_lock = threading.Lock()
_mutation_lock = threading.Lock()


def schema(properties, required=()):
    return dict(type='object', properties=properties, required=list(required), additionalProperties=False)


RUN_ID = dict(type='string', pattern='^[a-f0-9]{32}$')
CHOICES = dict(
    request_id=dict(type='string', pattern='^[a-f0-9]{32}$', description='Generate once before starting. Reuse the same UUID hex and arguments on a timeout; the run ID equals this value and no second worker is started.'),
    model=dict(type='string', enum=list(catalog.MODELS), description='The exact model used for all generation and proof roles.'),
    platform=dict(type='string', enum=['codesys', 'tia'], default='codesys'),
    task_id=dict(type='string', description='One catalog task, such as CP-003. Omit when supplying a prompt.'),
    prompt=dict(type='string', description='Custom requirements, including the requested public PLC interface.'),
    specification=dict(type='object', description='Fixed public contract for visible compilation of custom requirements: version, semantics, conventions and properties. Formal verification uses a catalog task_id.'),
    specification_visible=dict(type='boolean', default=False),
    clarification=dict(type='string', enum=['interactive', 'no_answer', 'answered'], default='interactive',
                       description='Interactive asks the user; answered uses the catalog answer bank; no_answer preserves provisional assumptions.'),
)


def tool(name, title, description, inputs, icon='formal', readonly=False):
    import base64
    raw = (Path(__file__).parent / 'assets' / (icon + '.svg')).read_bytes()
    return dict(name=name, title=title, description=description, inputSchema=inputs,
                annotations=dict(title=title, readOnlyHint=readonly, destructiveHint=False,
                                 idempotentHint=readonly, openWorldHint=not readonly),
                icons=[dict(src='data:image/svg+xml;base64,' + base64.b64encode(raw).decode(), mimeType='image/svg+xml')],
                _meta={'openai/toolInvocation/invoking': title, 'openai/toolInvocation/invoked': title})


def tools():
    return [
        tool('list_choices', 'PLC agents and models', 'List supported native desktop agents, exact models and progress states.', schema({}), readonly=True),
        *[tool('start_' + name, info['title'], info['description'] + ' Starts one new run and returns its ID immediately.',
               schema(CHOICES, ['model']), name) for name, info in catalog.AGENTS.items()],
        tool('read_run', 'PLC execution progress', 'Read actual progress and artifacts. Long-poll up to 25 seconds using after_revision. Clarification and website handoffs require follow-through.',
             schema(dict(run_id=RUN_ID, after_revision=dict(type='integer', minimum=0),
                         wait_seconds=dict(type='number', minimum=0, maximum=25)), ['run_id']), readonly=True),
        tool('answer_questions', 'Apply requirement clarification', 'Supply the user replies by Q1/Q2/Q3. Use an empty string only when the user declines. Never invent replies.',
             schema(dict(run_id=RUN_ID, answers=dict(type='object', additionalProperties=dict(type='string', maxLength=600))), ['run_id', 'answers']), 'intent'),
        tool('stop_run', 'Stop PLC execution', 'Request cancellation of this run and its owned model/compiler subprocess. Existing artifacts remain available.',
             schema(dict(run_id=RUN_ID), ['run_id']), 'compile'),
        tool('collect_web_result', 'Combine verification evidence', 'After the browser skill saves a fresh web-result.json, validate and combine it with the local PLCverif assessment.',
             schema(dict(run_id=RUN_ID), ['run_id']), 'formal'),
    ]


def invoke(name, args):
    definitions = {t['name']: t for t in tools()}
    if name not in definitions or not isinstance(args, dict):
        raise ValueError('Unknown tool or invalid arguments')
    spec = definitions[name]['inputSchema']
    if set(args) - set(spec['properties']) or set(spec['required']) - set(args):
        raise ValueError('Unexpected or missing tool arguments')
    if name == 'list_choices':
        return catalog.catalog()
    if name == 'read_run':
        return jobs.status(**args)
    with _mutation_lock:
        if name.startswith('start_'):
            return jobs.start(dict(args, agent=name[6:]))
        if name == 'answer_questions':
            return jobs.answer(**args)
        if name == 'stop_run':
            return jobs.cancel(**args)
        return jobs.finalize(**args)


def dispatch(message):
    method, params = message.get('method'), message.get('params', {})
    if method == 'initialize':
        return dict(protocolVersion=params.get('protocolVersion', '2024-11-05'), capabilities={'tools': {}},
                    serverInfo=dict(name='plc-mas', version='1.0.0'),
                    instructions='Use one selected model per run. Native plugin skills choose an agent and model. Continue polling active runs and relay real clarification questions.')
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return dict(tools=tools())
    if method == 'tools/call':
        try:
            value = invoke(params.get('name'), params.get('arguments', {}))
            return dict(content=[dict(type='text', text=json.dumps(value, ensure_ascii=False))], structuredContent=value, isError=False)
        except Exception as error:
            import re
            safe = re.sub(r'sk-[A-Za-z0-9_-]+', '[REDACTED]', str(error))
            return dict(content=[dict(type='text', text=safe)], isError=True)
    raise ValueError('Method not found')


def reply(message):
    if 'id' not in message:
        return
    # Metadata only: never log prompts, replies, contracts or credential values.
    label = message.get('method')
    label = label if isinstance(label, str) else 'unknown_method'
    if label == 'tools/call':
        params = message.get('params')
        name = params.get('name') if isinstance(params, dict) else None
        label = name if isinstance(name, str) and name in {t['name'] for t in tools()} else 'unknown_tool'
    if label not in {'initialize', 'ping', 'tools/list', 'unknown_tool'} | {t['name'] for t in tools()}:
        label = 'unknown_method'
    print('PLC-MAS received ' + label, file=sys.stderr, flush=True)
    try:
        value = dict(jsonrpc='2.0', id=message['id'], result=dispatch(message))
    except Exception:
        value = dict(jsonrpc='2.0', id=message['id'], error=dict(code=-32601, message='Method not found or invalid request'))
    with _output_lock:
        sys.stdout.write(json.dumps(value, ensure_ascii=True) + '\n')
        sys.stdout.flush()
    print('PLC-MAS replied ' + label, file=sys.stderr, flush=True)


if __name__ == '__main__':
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8', write_through=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for line in sys.stdin:
            try:
                message = json.loads(line)
                if isinstance(message, dict):
                    pool.submit(reply, message)
            except ValueError:
                with _output_lock:
                    print(json.dumps(dict(jsonrpc='2.0', id=None, error=dict(code=-32700, message='Invalid JSON'))), flush=True)
