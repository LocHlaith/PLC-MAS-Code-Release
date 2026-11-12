"""Native desktop choices and public request validation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
MODELS = ('gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro')
AGENTS = {
    'compile': dict(id='codex-st-compile-v1', title='Compiler context', color='#2F8F83',
                    description='Select dialect guidance, generate ST/SCL and repair native compiler errors.'),
    'intent': dict(id='codex-st-intent-v1', title='Intent clarification', color='#B86758',
                   description='Plan behavior, clarify ambiguous requirements, then generate and compile.'),
    'formal': dict(id='codex-st-formal-v1', title='Formal verification', color='#7C5CFF',
                   description='Plan and compile, then check a fixed candidate with PLCverif and PLCModelChecker.'),
}
PHASES = {
    'queued': ('Queued', 'clock'),
    'preflight': ('Checking model and engineering tools', 'settings'),
    'planning': ('Interpreting requirements', 'intent'),
    'clarification': ('Waiting for requirement clarification', 'intent'),
    'generation': ('Generating the candidate', 'compile'),
    'repair': ('Repairing compiler diagnostics', 'compile'),
    'compiler_wait': ('Waiting for the native compiler', 'compile'),
    'compilation': ('Compiling with the native engineering tool', 'compile'),
    'proof': ('Constructing PLCverif obligations', 'formal'),
    'native_verification': ('Running PLCverif', 'formal'),
    'review': ('Reviewing source/model correspondence', 'formal'),
    'awaiting_web': ('Ready for PLCModelChecker', 'formal'),
    'completed': ('Run completed', 'check'),
    'failed': ('Run failed', 'alert'),
    'cancelled': ('Run stopped', 'stop'),
}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def config_path(agent, model, platform):
    base = ROOT / 'agents' / AGENTS[agent]['id']
    if platform == 'tia':
        base /= 'tia'
    name = model if agent == 'compile' else ('no-answer-' if agent == 'intent' else 'hidden-answered-') + model
    return base / 'configs' / (name + '.json')


def public_task(task):
    """Private acceptance cases never enter desktop messages or job requests."""
    result = {k: task[k] for k in ('id', 'collection', 'difficulty', 'prompt', 'prompt_sha256',
                                  'evaluation_prompt_sha256', 'entry_point', 'interface') if k in task}
    allowed = ('version', 'semantics', 'conventions', 'properties', 'interpretation', 'contract', 'semantics_sha256')
    result['formal_specification'] = {k: task['formal_specification'][k] for k in allowed if k in task['formal_specification']}
    result['formal_specification']['test_cases'] = []
    return result


def request(args):
    allowed = {'agent', 'model', 'platform', 'task_id', 'prompt', 'specification',
               'specification_visible', 'clarification'}
    if set(args) - allowed:
        raise ValueError('Unknown request fields: ' + ', '.join(sorted(set(args) - allowed)))
    agent, model, platform = args.get('agent'), args.get('model'), args.get('platform', 'codesys')
    if agent not in AGENTS or model not in MODELS or platform not in ('codesys', 'tia'):
        raise ValueError('Choose a listed agent, model and platform')
    if agent == 'formal' and platform != 'codesys':
        raise ValueError('The desktop formal workflow currently targets CODESYS')
    visible = args.get('specification_visible', False)
    if type(visible) is not bool or (agent == 'intent' and visible):
        raise ValueError('Intent clarification uses hidden specifications; visibility must be Boolean')
    clarification = args.get('clarification', 'interactive')
    if clarification not in ('interactive', 'no_answer', 'answered'):
        raise ValueError('Unknown clarification policy')
    task_id, prompt = args.get('task_id'), args.get('prompt')
    if bool(task_id) == bool(prompt):
        raise ValueError('Supply exactly one task_id or prompt')
    if task_id:
        if not isinstance(task_id, str) or not re.fullmatch(r'(CP|LP|PC)-\d{3}', task_id):
            raise ValueError('Invalid task identifier')
        collection = {'CP': 'course_public', 'LP': 'library_primitives', 'PC': 'process_control'}[task_id[:2]]
        task = next((t for t in read(ROOT / 'datasets' / collection / 'tasks.json') if t['id'] == task_id), None)
        if task is None:
            raise ValueError('Unknown task')
        task = public_task(task)
        if args.get('specification') is not None:
            raise ValueError('A catalog task already has a fixed contract')
    else:
        if agent == 'formal':
            raise ValueError('Formal verification requires a catalog task_id with its fixed PLC-MAS contract')
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 60000:
            raise ValueError('The prompt must contain 1 to 60000 characters')
        if clarification == 'answered':
            raise ValueError('Custom requirements use interactive clarification or no_answer')
        spec = args.get('specification')
        if (agent == 'formal' or visible) and not spec:
            raise ValueError('Supply a fixed public specification for formal verification or visible generation')
        if spec is not None:
            if not isinstance(spec, dict) or any(k not in spec for k in ('version', 'semantics', 'conventions', 'properties')):
                raise ValueError('A specification needs version, semantics, conventions and properties')
            props = spec['properties']
            if not isinstance(props, list) or not props or any(not isinstance(p, dict) or not p.get('id') for p in props):
                raise ValueError('Properties need nonempty unique identifiers')
            if len({p['id'] for p in props}) != len(props):
                raise ValueError('Duplicate property identifiers')
        digest = hashlib.sha256(prompt.encode('utf-8')).hexdigest()
        task = public_task(dict(id='CUSTOM-' + digest[:12], collection='custom', difficulty='unspecified',
                               prompt=prompt, prompt_sha256=digest, evaluation_prompt_sha256=digest,
                               formal_specification=spec or {}))
    config = read(config_path(agent, model, platform))
    if (config.get('model') != model or config.get('agent') != AGENTS[agent]['id']
            or config.get('platform', 'codesys') != platform):
        raise ValueError('The selected configuration does not match the requested agent, model and platform')
    config['formal_specification_visible'] = visible
    return dict(agent=agent, agent_id=AGENTS[agent]['id'], model=model, platform=platform,
                clarification=clarification, task=task, config=config)


def catalog():
    return dict(agents=AGENTS, models=[dict(id=m, reasoning='high' if m.startswith('deepseek') else 'max') for m in MODELS],
                platforms=['codesys', 'tia'], formal_platforms=['codesys'], phases=PHASES,
                model_selection='Select a model skill inside the agent plugin, or supply model to start_compile, start_intent or start_formal.')
