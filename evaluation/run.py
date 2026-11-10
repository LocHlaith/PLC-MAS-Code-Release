"""Run the pinned Codex baseline with local CODESYS or TIA Portal compilation.

Python 3.10+, standard library only. CODESYS scripts use its IronPython engine.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
API_CREDENTIALS = {
    'deepseek_api_key': ('DeepSeek', 'DEEPSEEK_API_KEY', 'secrets/deepseek-api-key.txt'),
    'kimi_api_key': ('Kimi', 'KIMI_API_KEY', 'secrets/kimi-api-key.txt'),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')
    temporary.replace(path)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@contextmanager
def runtime_directory(root):
    # Inherited ACLs let the restricted-token sandbox read the public task files.
    # TemporaryDirectory may use a private ACL that excludes that token.
    directory = root / ('run-' + uuid.uuid4().hex)
    directory.mkdir()
    # Resolve Windows application-data redirection before passing paths to children.
    directory = directory.resolve()
    try:
        yield directory
    finally:
        if not directory.resolve().parent.samefile(root):
            raise RuntimeError('Unexpected runtime cleanup path')
        try:
            shutil.rmtree(directory)
        except OSError:
            # Background Codex plugin fetches can temporarily retain handles.
            # Cache cleanup must not discard a completed model artifact.
            print('Runtime cache retained because a child process still holds a file: ' + str(directory), flush=True)


def load_key(config=None):
    provider, variable, filename = API_CREDENTIALS[(config or {}).get('authentication', 'deepseek_api_key')]
    value = os.environ.get(variable)
    if not value:
        value = (ROOT / filename).read_text(encoding='utf-8-sig')
    matches = re.findall(r'sk-[A-Za-z0-9_-]+', value)
    if len(matches) != 1:
        raise ValueError('Expected exactly one ' + provider + ' API key; credential contents are suppressed')
    return matches[0]


def command_output(args):
    return subprocess.check_output(args, cwd=ROOT, text=True, encoding='utf-8', creationflags=CREATE_NO_WINDOW).strip()


def provider_config(config):
    return config.get('provider_config', 'baselines/codex/config.toml')


def model_catalog(config):
    return config.get('model_catalog', 'baselines/codex/models.json')


def validate_config(config):
    if type(config.get('formal_specification_visible', False)) is not bool:
        raise ValueError('formal_specification_visible must be a Boolean')
    provider_text = (ROOT / provider_config(config)).read_text(encoding='utf-8')
    for setting, expected in [('model', config['model']), ('model_reasoning_effort', config['reasoning_effort'])]:
        match = re.search(r'(?m)^' + setting + r'\s*=\s*("[^"\n]*")\s*$', provider_text)
        if not match or json.loads(match.group(1)) != expected:
            raise ValueError('Experiment and provider model settings must agree')
    if config.get('authentication', 'deepseek_api_key') not in ('chatgpt', *API_CREDENTIALS):
        raise ValueError('Unsupported authentication method')
    if not Path(config['codex_executable']).is_file():
        raise FileNotFoundError('Codex executable not found: ' + config['codex_executable'])
    if command_output([config['codex_executable'], '--version']) != config['codex_version']:
        raise RuntimeError('Codex executable version does not match the configured baseline')
    if command_output(['git', '-C', 'third_party/codex', 'rev-parse', 'HEAD']) != config['source_revision']:
        raise RuntimeError('Codex source revision does not match the configured baseline')


def codex_environment(config, runtime=None, key=None):
    env = os.environ.copy()
    configuration = (ROOT / provider_config(config)).read_text(encoding='utf-8')
    if config.get('authentication') == 'chatgpt':
        # Keep one credential cache so automatic token refresh survives attempts.
        # Never copy credentials into experiment evidence or ephemeral workspaces.
        default_home = Path(env['LOCALAPPDATA']) / 'PLC-MAS/codex-chatgpt'
        codex_home = Path(config.get('codex_home', default_home)).resolve()
    else:
        codex_home = runtime / 'codex-home'
        catalog = (ROOT / model_catalog(config)).as_posix()
        configuration = 'model_catalog_json = ' + json.dumps(catalog, ensure_ascii=False) + '\n' + configuration
        variable = API_CREDENTIALS[config.get('authentication', 'deepseek_api_key')][1]
        env[variable] = key
    codex_home.mkdir(parents=True, exist_ok=True)
    (codex_home / 'config.toml').write_text(configuration, encoding='utf-8')
    env['CODEX_HOME'] = str(codex_home)
    env['NO_COLOR'] = '1'
    return env


def codex_login_status(config, env):
    result = subprocess.run([config['codex_executable'], 'login', 'status'], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding='utf-8', timeout=30,
                            creationflags=CREATE_NO_WINDOW)
    if result.returncode != 0:
        return None
    message = result.stdout + result.stderr
    if 'Logged in using ChatGPT' in message:
        return 'chatgpt'
    if 'API key configured' in message:
        return 'api_key'
    return 'other'


def preflight(config):
    validate_config(config)
    authentication = config.get('authentication', 'deepseek_api_key')
    if config.get('authentication') == 'chatgpt':
        authentication = codex_login_status(config, codex_environment(config))
        if not authentication:
            raise RuntimeError('Codex login required. Run evaluation/run.py with the same --config and --login first.')
    if config.get('platform', 'codesys') == 'codesys':
        for name in ('codesys_executable', 'codesys_template'):
            if not (ROOT / config[name]).is_file():
                raise FileNotFoundError('Missing ' + name + ': ' + config[name])
    return authentication


def execute(args, cwd, env, stdout, stderr, timeout, input_text=None):
    started = time.monotonic()
    with open(stdout, 'wb') as out, open(stderr, 'wb') as err:
        process = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                                   stdout=out, stderr=err, creationflags=CREATE_NO_WINDOW)
        try:
            process.communicate(input=input_text.encode('utf-8') if input_text is not None else None, timeout=timeout)
            code = process.returncode
            status = 'completed' if code == 0 else 'process_error'
        except subprocess.TimeoutExpired:
            # Only terminate the process tree created for this particular attempt.
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
            process.wait()
            code, status = process.returncode, 'timeout'
    return {'status': status, 'exit_code': code, 'pid': process.pid,
            'elapsed_seconds': round(time.monotonic() - started, 3)}


def validate_solution(solution):
    if not isinstance(solution, dict) or not solution.get('pous'):
        raise ValueError('The artifact must contain at least one POU')
    names = set()
    for obj in solution['pous'] + solution['duts']:
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', obj['name']):
            raise ValueError('Object name must be an IEC identifier')
        name = obj['name'].lower()
        if name in names or name == 'plc_prg':
            raise ValueError('Duplicate or reserved object name: ' + obj['name'])
        names.add(name)
        if not isinstance(obj['declaration'], str) or not obj['declaration'].strip():
            raise ValueError('Each object requires a declaration')
    if solution['entry_point'].lower() not in {p['name'].lower() for p in solution['pous']}:
        raise ValueError('Entry point must name a supplied POU')
    for pou in solution['pous']:
        if pou['kind'] not in ('function_block', 'function', 'program'):
            raise ValueError('Unsupported POU kind')
        if not isinstance(pou['implementation'], str):
            raise ValueError('POU implementation must be text')


def compile_solution(solution_path, output, config):
    if config.get('platform', 'codesys') == 'tia':
        from tia.adapter import compile_solution as compile_tia
        return compile_tia(solution_path, output, config)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'result.json').unlink(missing_ok=True)
    request = {'solution': str(solution_path.resolve()),
               'template': str((ROOT / config['codesys_template']).resolve()),
               'project': str((output / 'candidate.project').resolve())}
    adapter_source = ROOT / 'evaluation/codesys/compile.py'
    shutil.copyfile(adapter_source, output / 'compile.py')
    request['adapter_sha256'] = sha256(output / 'compile.py')
    request['template_sha256'] = sha256(request['template'])
    write_json(output / 'request.json', request)
    env = os.environ.copy()
    for _, variable, _ in API_CREDENTIALS.values():
        env.pop(variable, None)
    env['PLC_MAS_COMPILE_REQUEST'] = str((output / 'request.json').resolve())
    env['PLC_MAS_COMPILE_RESULT'] = str((output / 'result.json').resolve())
    # CODESYS parses the raw Windows command line and requires quotes after '='.
    args = ('"' + config['codesys_executable'] + '" --profile="' + config['codesys_profile']
            + '" --noUI --culture=en --runscript="' + str((output / 'compile.py').resolve()) + '"')
    process = execute(args, ROOT, env, output / 'stdout.log', output / 'stderr.log',
                      config['compiler_timeout_seconds'])
    if process['status'] == 'completed' and (output / 'result.json').exists():
        result = read_json(output / 'result.json')
    else:
        result = {'status': 'infrastructure_error', 'error': 'CODESYS did not return a completed result'}
    result['process'] = process
    result['solution_sha256'] = sha256(solution_path)
    result['adapter_sha256'] = request['adapter_sha256']
    result['template_sha256'] = request['template_sha256']
    write_json(output / 'result.json', result)
    return result


def parse_events(path):
    events, usage, calls, errors, failed_calls = [], [], 0, [], 0
    # JSON strings can contain Unicode line separators. Only LF terminates a
    # JSONL record; splitlines() would silently drop such tool-output events.
    for line in path.read_text(encoding='utf-8', errors='replace').split('\n'):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        events.append(event)
        if event.get('type') == 'turn.completed':
            observed = event.get('usage')
            fields = ('input_tokens', 'cached_input_tokens', 'output_tokens')
            if isinstance(observed, dict) and all(isinstance(observed.get(field), int) for field in fields):
                usage.append(observed)
        if event.get('type') == 'item.completed' and event.get('item', {}).get('type') in (
                'command_execution', 'mcp_tool_call', 'web_search', 'file_change'):
            calls += 1
            failed_calls += event['item'].get('status') == 'failed'
        if event.get('type') in ('error', 'turn.failed'):
            errors.append(event)
    totals = {field: sum(u.get(field, 0) for u in usage)
              for field in ('input_tokens', 'cached_input_tokens', 'output_tokens')} if usage else None
    return {'usage': totals, 'tool_calls': calls, 'failed_tool_calls': failed_calls, 'errors': errors,
            'turn_completed': any(e.get('type') == 'turn.completed' for e in events)}


INSTRUCTION = '''Implement the PLC task in task.md using CODESYS V3.5 Structured Text.
The question and invocation environment are included below and mirrored in task.md
and execution.md. Use this supplied context without calling tools.
Return the complete artifact as JSON conforming to solution.schema.json.
The declaration field contains the POU header and VAR sections. The implementation
field contains only its body: omit END_FUNCTION_BLOCK, END_FUNCTION and END_PROGRAM.
DUT declarations contain the full TYPE ... END_TYPE definition. Use an empty duts
array if none is needed. The template provides the Standard library and IEC built-ins.
Do not name any POU PLC_PRG; that name belongs to the compiler host. Preserve the
requested public interface. If no entry-point name is specified, use FB_<task ID
with hyphens replaced by underscores>. Do not weaken interfaces to obtain compilation.
The host will import every POU, force linking and rebuild the application in CODESYS.
Do not claim compilation or test success yourself. Report platform incompatibilities
in notes. Do not use web search or other agents. Output the JSON as your final response.
'''


def formal_context(task):
    """Select the contract and its semantics without copying evaluator cases."""
    specification = task['formal_specification']
    contract = {name: specification[name]
                for name in ('version', 'semantics', 'conventions', 'properties')}
    source = (ROOT / 'datasets/FORMAL_SPECIFICATIONS.md').read_text(encoding='utf-8')
    sections = re.split(r'(?m)(?=^## )', source)
    headings = ('## Trace and scan semantics', '## State observers', '## Time and numeric predicates')
    selected = [section.strip() for section in sections if section.split('\n', 1)[0] in headings]
    if len(selected) != len(headings):
        raise ValueError('Shared specification semantics sections are missing')
    return '# Formal specification\n\n' + '\n\n'.join(selected) + '\n\n## Task contract\n\n' + json.dumps(contract, indent=2, ensure_ascii=True) + '\n'


def generate(task, attempt_dir, previous, config, key, runtime):
    workspace = runtime / 'workspace'
    workspace.mkdir(parents=True)
    # Select the public field directly: private packages must never be filtered
    # by heading and then reused as generation input.
    question = task['prompt']
    if any(marker in question for marker in ('## Formal specification', '## Manual test cases',
            '## Illustrative acceptance cases', '## Interpretation')):
        raise ValueError('Private evaluator material in generation input')
    if hashlib.sha256(question.encode('utf-8')).hexdigest() != task['prompt_sha256']:
        raise ValueError('Public question hash mismatch')
    (workspace / 'task.md').write_text(question, encoding='utf-8')
    shutil.copy2(ROOT / 'datasets/EXECUTION_CONTRACT.md', workspace / 'execution.md')
    shutil.copy2(ROOT / 'evaluation/solution.schema.json', workspace / 'solution.schema.json')
    instruction = INSTRUCTION
    if config.get('platform', 'codesys') == 'tia':
        from tia.adapter import INSTRUCTION as instruction
    if config.get('platform_context'):
        instruction += '\n' + (ROOT / config['platform_context']).read_text(encoding='utf-8')
    prompt = instruction + '\n\n<task>\n' + question + '\n</task>\n\n<invocation-environment>\n' + (workspace / 'execution.md').read_text(encoding='utf-8') + '\n</invocation-environment>\n'
    if config.get('formal_specification_visible', False):
        specification = formal_context(task)
        (workspace / 'specification.md').write_text(specification, encoding='utf-8')
        shutil.copy2(workspace / 'specification.md', attempt_dir / 'specification.md')
        prompt += '\n<formal-specification>\n' + specification + '</formal-specification>\n'
    if not config.get('output_schema', True):
        prompt += '\n<artifact-schema>\n' + (workspace / 'solution.schema.json').read_text(encoding='utf-8') + '\n</artifact-schema>\n'
    if previous:
        write_json(workspace / 'previous.json', previous)
        prompt += '\nRepair the previous artifact using the following compiler feedback. Return the entire corrected artifact.\n' + json.dumps(previous)
    (attempt_dir / 'instruction.txt').write_text(prompt, encoding='utf-8')
    shutil.copy2(workspace / 'task.md', attempt_dir / 'task.md')
    env = codex_environment(config, runtime, key)
    args = [config['codex_executable'], 'exec', '--skip-git-repo-check', '--ephemeral',
            '--json', '--color', 'never', '--cd', str(workspace)]
    # The external harness owns compilation. Generation needs no host reads.
    for feature in ('shell_tool', 'view_image', 'memories', 'external_agent_memory_import'):
        args += ['-c', 'features.' + feature + '=false']
    if config.get('output_schema', True):
        args += ['--output-schema', str(workspace / 'solution.schema.json')]
    args += ['--output-last-message', str((attempt_dir / 'response.json').resolve()), '-']
    process = execute(args, workspace, env, attempt_dir / 'events.jsonl', attempt_dir / 'stderr.log',
                      config['generation_timeout_seconds'], input_text=prompt)
    for path in (attempt_dir / 'events.jsonl', attempt_dir / 'stderr.log', attempt_dir / 'response.json'):
        if path.exists():
            content = path.read_text(encoding='utf-8', errors='replace')
            if key and key in content:
                path.write_text(content.replace(key, '[REDACTED]'), encoding='utf-8')
    result = {'process': process, **parse_events(attempt_dir / 'events.jsonl')}
    if result['tool_calls']:
        result['status'] = 'generation_error'
        result['error'] = 'Tool activity violates the supplied-context condition'
    elif process['status'] != 'completed' or not result['turn_completed']:
        result['status'] = 'generation_error'
    else:
        try:
            solution = read_json(attempt_dir / 'response.json')
            validate_solution(solution)
            write_json(attempt_dir / 'solution.json', solution)
            result['status'] = 'pass'
            result['solution_sha256'] = sha256(attempt_dir / 'solution.json')
        except (ValueError, KeyError, TypeError, OSError) as error:
            result['status'] = 'artifact_error'
            result['error'] = str(error)
    write_json(attempt_dir / 'generation.json', result)
    return result


def summarize(records, planned):
    measured = [r for r in records if r.get('generation_metrics_available', True)]
    first = sum(bool(r['attempts']) and r['attempts'][0].get('compile', {}).get('status') == 'pass' for r in measured)
    final = sum(r['status'] == 'compiled' for r in records)
    attempted = sum(len(r['attempts']) for r in measured)
    usage = [a['generation']['usage'] for r in measured for a in r['attempts'] if a['generation'].get('usage') is not None]
    completed = len(records)
    latency = [r['elapsed_seconds'] for r in measured if r.get('elapsed_seconds') is not None]
    test_cases = [t for r in records for t in r.get('tests', [])]
    assessed = [t for t in test_cases if t['status'] in ('pass', 'fail')]
    assessed_tasks = [r for r in records if r.get('tests') and all(t['status'] in ('pass', 'fail') for t in r['tests'])]
    return {'planned_tasks': planned, 'completed_tasks': completed, 'pending_tasks': planned - completed,
            'first_compile_passes': first, 'final_compile_passes': final,
            'generation_tasks_measured': len(measured),
            'first_compile_rate_completed': first / len(measured) if measured else None,
            'final_compile_rate_completed': final / completed if completed else None,
            'first_compile_rate_all_tasks': first / planned if len(measured) == planned else None,
            'final_compile_rate_all_tasks': final / planned if completed == planned else None,
            'generation_attempts': attempted,
            'repair_attempts': sum(max(0, len(r['attempts']) - 1) for r in measured),
            'mean_repairs_completed': sum(max(0, len(r['attempts']) - 1) for r in measured) / len(measured) if measured else None,
            'median_task_seconds': statistics.median(latency) if latency else None,
            'total_task_seconds': sum(latency),
            'token_usage': {k: sum(u[k] for u in usage) for k in ('input_tokens', 'cached_input_tokens', 'output_tokens')} if usage else None,
            'attempts_with_token_usage': len(usage),
            'tool_calls': sum(a['generation']['tool_calls'] for r in measured for a in r['attempts']),
            'failed_tool_calls': sum(a['generation'].get('failed_tool_calls', 0) for r in measured for a in r['attempts']),
            'infrastructure_errors': sum(r['status'] == 'infrastructure_error' for r in records),
            'infrastructure_failure_rate_all_tasks': sum(r['status'] == 'infrastructure_error' for r in records) / planned if completed == planned else None,
            'tests_planned': 10 * planned, 'tests_in_completed_tasks': len(test_cases), 'tests_assessed': len(assessed),
            'test_case_pass_rate': sum(t['status'] == 'pass' for t in assessed) / (10 * planned) if planned else None,
            'functional_tasks_assessed': len(assessed_tasks),
            'functional_task_pass_rate': sum(all(t['status'] == 'pass' for t in r['tests']) for r in assessed_tasks) / planned if planned else None,
            'formal_verification': 'not_run'}


def run(args):
    config = read_json(ROOT / args.config)
    platform = config.get('platform', 'codesys')
    if platform not in ('codesys', 'tia'):
        raise ValueError('Unsupported compiler platform: ' + platform)
    authentication = preflight(config)
    if config['repetitions'] != 1:
        raise ValueError('Use separate run IDs for repeated experiments')
    records = []
    tasks = [task for collection in config['collections']
             for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')]
    if args.tasks:
        selected = args.tasks.split(',')
        by_id = {task['id']: task for task in tasks}
        tasks = [by_id[name] for name in selected]
    run_id = args.run_id or 'agent'
    if not re.fullmatch(r'[A-Za-z0-9_-]+', run_id):
        raise ValueError('Run ID must contain only letters, digits, underscores or hyphens')
    from layout import condition_dir
    output = condition_dir(platform, config.get('results_directory')) / run_id
    key = None if config.get('authentication') == 'chatgpt' else load_key(config)
    resume = getattr(args, 'resume', False)
    if not resume:
        output.mkdir(parents=True, exist_ok=False)
    tracked_files = ['evaluation/run.py', args.config, 'evaluation/solution.schema.json',
                     'evaluation/layout.py', provider_config(config),
                     'datasets/EXECUTION_CONTRACT.md', 'datasets/FORMAL_SPECIFICATIONS.md']
    if config.get('authentication') != 'chatgpt':
        tracked_files.append(model_catalog(config))
    if platform == 'tia':
        from tia.adapter import build_bridge
        bridge = build_bridge(config)
        tracked_files += ['evaluation/tia/adapter.py', 'evaluation/tia/Bridge.cs']
        tracked_files += [p.relative_to(ROOT).as_posix() for p in
                          (ROOT / config['tia_template']).parent.rglob('*') if p.is_file()]
    else:
        tracked_files += ['evaluation/codesys/compile.py', config['codesys_template']]
    if config.get('platform_context'):
        tracked_files.append(config['platform_context'])
    tracked_files += ['datasets/' + collection + '/tasks.json' for collection in config['collections']]
    visible = config.get('formal_specification_visible', False)
    metadata = {'started_at': now(), 'pid': os.getpid(), 'status': 'running', 'config': config,
                'task_ids': [t['id'] for t in tasks], 'codex_version': command_output([config['codex_executable'], '--version']),
                'codex_sha256': sha256(config['codex_executable']),
                'codex_source_revision': command_output(['git', '-C', 'third_party/codex', 'rev-parse', 'HEAD']),
                'project_revision': command_output(['git', 'rev-parse', 'HEAD']),
                'files': {name: sha256(ROOT / name) for name in tracked_files},
                'platform': platform, 'authentication_method': authentication,
                'context_policy': 'Question, invocation environment, artifact schema, compiler feedback' + (' and formal specification' if visible else '') + '; shell, image and memory tools disabled; tool activity rejects the attempt',
                'formal_specification_visible': visible, 'test_cases_visible': False,
                'python_version': sys.version, 'repetitions': config['repetitions']}
    if platform == 'tia':
        metadata['tia_bridge_sha256'] = sha256(bridge)
        metadata['tia_api_sha256'] = {name: sha256(Path(config['tia_api_directory']) / name)
                                    for name in ('Siemens.Engineering.Base.dll', 'Siemens.Engineering.Step7.dll')}
    if metadata['codex_source_revision'] != config['source_revision']:
        raise RuntimeError('Codex source revision does not match the configured baseline')
    if metadata['codex_version'] != config['codex_version']:
        raise RuntimeError('Codex executable version does not match the configured baseline')
    attempt_prefix = ''
    pending = tasks
    if resume:
        original = read_json(output / 'manifest.json')
        if original['status'] != 'failed':
            raise ValueError('Only a stopped generation run can be resumed')
        if any(original[field] != metadata[field] for field in
               ('config', 'task_ids', 'codex_sha256', 'codex_source_revision', 'authentication_method')):
            raise ValueError('Resume requires the original conditions and complete task list')
        if any(metadata['files'].get(name) != digest for name, digest in original['files'].items()
               if name != 'evaluation/run.py'):
            raise ValueError('Experiment inputs changed since the original run')
        pending = []
        for task in tasks:
            path = output / task['id'] / 'result.json'
            record = read_json(path) if path.exists() else None
            if record and record['status'] != 'infrastructure_error':
                records.append(record)
            else:
                pending.append(task)
        history = original.get('resumptions', [])
        attempt_prefix = 'resume-%02d-' % (len(history) + 1)
        previous_manifest = {name: value for name, value in original.items() if name != 'resumptions'}
        metadata['resumptions'] = history + [dict(started_at=metadata['started_at'],
            task_ids=[task['id'] for task in pending], previous_manifest=previous_manifest)]
        metadata['started_at'] = original['started_at']
    write_json(output / 'manifest.json', metadata)
    write_json(output / 'summary.json', summarize(records, len(tasks)))
    write_json(output / 'status.json', {'status': 'running', 'pid': os.getpid(), 'started_at': now()})
    try:
        consecutive_errors = 0
        runtime_root = Path(os.environ['LOCALAPPDATA']) / 'PLC-MAS/runtime'
        runtime_root.mkdir(parents=True, exist_ok=True)
        for task in pending:
            started = time.monotonic()
            record = {'task_id': task['id'], 'collection': task['collection'], 'difficulty': task['difficulty'],
                      'prompt_sha256': task['prompt_sha256'], 'evaluation_prompt_sha256': task['evaluation_prompt_sha256'],
                      'attempts': [], 'status': 'failed',
                      'tests': [dict(t, status='pending', evidence=None) for t in task['formal_specification']['test_cases']]}
            folder = output / task['id']
            folder.mkdir(exist_ok=resume)
            if resume and (folder / 'result.json').exists():
                shutil.copyfile(folder / 'result.json', folder / (attempt_prefix + 'previous-result.json'))
            previous = None
            for attempt in range(config['max_repairs'] + 1):
                write_json(output / 'status.json', {'status': 'running', 'phase': 'generation', 'pid': os.getpid(),
                    'task_id': task['id'], 'attempt': attempt, 'updated_at': now(), 'completed_tasks': len(records)})
                attempt_dir = folder / (attempt_prefix + 'attempt-%02d' % attempt)
                attempt_dir.mkdir()
                with runtime_directory(runtime_root) as runtime:
                    generation = generate(task, attempt_dir, previous, config, key, runtime)
                entry = {'attempt': attempt, 'generation': generation}
                if resume:
                    entry['artifact_directory'] = attempt_dir.name
                record['attempts'].append(entry)
                if generation['status'] == 'generation_error':
                    record['status'] = 'infrastructure_error'
                    break
                if generation['status'] == 'artifact_error':
                    previous = {'response': (attempt_dir / 'response.json').read_text(encoding='utf-8') if (attempt_dir / 'response.json').exists() else '',
                                'feedback': generation['error']}
                    continue
                write_json(output / 'status.json', {'status': 'running', 'phase': 'compilation', 'pid': os.getpid(),
                    'task_id': task['id'], 'attempt': attempt, 'updated_at': now(), 'completed_tasks': len(records)})
                compiled = compile_solution(attempt_dir / 'solution.json', attempt_dir / platform, config)
                entry['compile'] = compiled
                if platform == 'tia':
                    from tia.adapter import screen_interface
                    entry['interface_screen'] = screen_interface(task, read_json(attempt_dir / 'solution.json'))
                    record['interface_screen'] = entry['interface_screen']
                if compiled['status'] == 'pass':
                    record['status'] = 'compiled'
                    break
                if compiled['status'] == 'infrastructure_error':
                    record['status'] = 'infrastructure_error'
                    break
                previous = {'solution': read_json(attempt_dir / 'solution.json'), 'feedback': compiled}
            record['elapsed_seconds'] = round(time.monotonic() - started, 3)
            record['finished_at'] = now()
            write_json(folder / 'result.json', record)
            records.append(record)
            write_json(output / 'summary.json', summarize(records, len(tasks)))
            print(task['id'] + ': ' + record['status'], flush=True)
            consecutive_errors = consecutive_errors + 1 if record['status'] == 'infrastructure_error' else 0
            if consecutive_errors >= 3:
                raise RuntimeError('Stopped after three consecutive infrastructure errors')
        if resume and any(record['status'] == 'infrastructure_error' for record in records):
            raise RuntimeError('Infrastructure errors remain after resumption')
        metadata['status'] = 'completed'
    except Exception as error:
        metadata['status'] = 'failed'
        metadata['error'] = str(error).replace(key, '[REDACTED]') if key else str(error)
        raise
    finally:
        metadata['finished_at'] = now()
        write_json(output / 'manifest.json', metadata)
        write_json(output / 'status.json', {'status': metadata['status'], 'pid': os.getpid(),
            'completed_tasks': len(records), 'planned_tasks': len(tasks), 'updated_at': now(),
            'error': metadata.get('error')})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='evaluation/config.codesys.deepseek-v4-pro.json')
    parser.add_argument('--run-id')
    parser.add_argument('--resume', action='store_true', help='Retry missing tasks and infrastructure errors in a stopped run')
    parser.add_argument('--tasks', help='Comma-separated task IDs; omit for all 50 tasks')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--login', action='store_true', help='Sign in to the isolated ChatGPT account cache')
    action.add_argument('--login-status', action='store_true', help='Check cached login without generating code')
    action.add_argument('--preflight', action='store_true', help='Check versions, paths and login without starting a run')
    parser.add_argument('--device-auth', action='store_true', help='Use device-code authentication with --login')
    args = parser.parse_args()
    if args.device_auth and not args.login:
        parser.error('--device-auth requires --login')
    if args.login or args.login_status:
        config = read_json(ROOT / args.config)
        if config.get('authentication') != 'chatgpt':
            parser.error('Select a ChatGPT account configuration for login commands')
        validate_config(config)
        env = codex_environment(config)
        if args.login:
            print('Account cache: ' + env['CODEX_HOME'], flush=True)
            command = [config['codex_executable'], 'login'] + (['--device-auth'] if args.device_auth else [])
            sys.exit(subprocess.call(command, cwd=ROOT, env=env))
        authentication = codex_login_status(config, env)
        labels = {'chatgpt': 'Logged in using ChatGPT', 'api_key': 'Logged in using an API key',
                  'other': 'Logged in using another authentication method'}
        print(labels.get(authentication, 'Not logged in'))
        sys.exit(0 if authentication else 1)
    elif args.preflight:
        preflight(read_json(ROOT / args.config))
        print('Preflight passed: pinned Codex and configured prerequisites checked')
    else:
        run(args)
