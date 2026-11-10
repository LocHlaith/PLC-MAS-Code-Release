"""One bounded planner call with structural and source-anchor validation."""
from __future__ import annotations

import json
import shutil

from common import AGENT, baseline, canonical, digest, read_text, tool_events, write_text
from clarification import validate_questions
from context import interface_rows, planner_prompt

DIMENSIONS = {'initialization', 'event_sampling', 'priority', 'state_transition', 'timing',
              'output_retention', 'data_and_numerics', 'platform_interface'}


def validate_schema(value, schema, location='$'):
    """Validate the deliberately small schema subset used by these plans."""
    expected = schema['type']
    types = {'object': dict, 'array': list, 'string': str}
    if type(value) is not types[expected]:
        raise ValueError(location + ': expected ' + expected)
    if 'enum' in schema and value not in schema['enum']:
        raise ValueError(location + ': invalid enumeration')
    if expected == 'object':
        if set(value) != set(schema['required']):
            raise ValueError(location + ': fields differ from schema')
        for key, child in value.items():
            validate_schema(child, schema['properties'][key], location + '.' + key)
    elif expected == 'array':
        for index, child in enumerate(value):
            validate_schema(child, schema['items'], location + '[' + str(index) + ']')


def validate_plan(plan, view, mode):
    schema = baseline.read_json(AGENT / ('intent.schema.json' if mode == 'evidence' else 'outline.schema.json'))
    validate_schema(plan, schema)
    if len(canonical(plan)) > 24000:
        raise ValueError('Plan exceeds 24000 characters')
    expected = [{k: r[k] for k in ('direction', 'name', 'type')} for r in interface_rows(view.question)]
    if plan['interface'] != expected:
        raise ValueError('Plan must copy the complete public interface in source order')
    if not plan['steps'] or not all(step.strip() for step in plan['steps']):
        raise ValueError('Plan needs nonempty implementation steps')
    if mode == 'outline':
        return
    decisions = plan['decisions']
    if len(decisions) != len(DIMENSIONS) or {d['dimension'] for d in decisions} != DIMENSIONS:
        raise ValueError('Each behavior dimension must occur exactly once')
    sources = view.sources()

    def anchors(items):
        if not items:
            raise ValueError('Relevant decisions and scenarios need source anchors')
        for anchor in items:
            quote = anchor['quote']
            if len(quote.strip()) < 12 or quote not in sources.get(anchor['source'], ''):
                raise ValueError('Anchor is absent from its permitted source')

    for decision in decisions:
        if not decision['choice'].strip() or not decision['reason'].strip():
            raise ValueError('Decisions need a choice and a reason')
        if decision['status'] != 'not_applicable':
            anchors(decision['anchors'])
        elif decision['anchors']:
            anchors(decision['anchors'])
        if decision['status'] in ('inferred', 'unresolved'):
            if not decision['alternative'].strip() or not decision['distinguishing_trace'].strip():
                raise ValueError('Inferences need an alternative and a distinguishing trace')
    if len(plan['scenarios']) < 2 or len(plan['scenarios']) > 6:
        raise ValueError('Plan needs two to six scenario sketches')
    for scenario in plan['scenarios']:
        if not scenario['inputs'].strip() or not scenario['expected'].strip():
            raise ValueError('Scenario sketches need inputs and expected observations')
        anchors(scenario['anchors'])
    validate_questions(plan['questions'], view)


def reuse_plan(source, folder, view, mode):
    """Copy only pre-answer planner evidence; never read another arm's candidate."""
    original = baseline.read_json(source / 'generation.json')
    if original.get('reused_from'):
        raise ValueError('The paired source must be a fresh planner invocation')
    if read_text(source / 'instruction.txt') != planner_prompt(view, mode):
        raise ValueError('Paired planner prompt differs')
    if baseline.read_json(source / 'sources.json') != view.sources() or original['source_hashes'] != view.hashes():
        raise ValueError('Paired planner sources differ')
    if baseline.read_json(source / 'source-hashes.json') != view.hashes():
        raise ValueError('Paired planner source hashes differ')
    if tool_events(source / 'events.jsonl'):
        if original['status'] != 'context_violation':
            raise ValueError('Unrecorded tool use in paired planner')
    plan = None
    if original['status'] == 'pass':
        plan = baseline.read_json(source / 'plan.json')
        validate_plan(plan, view, mode)
        if plan != baseline.read_json(source / 'response.json') or baseline.sha256(source / 'plan.json') != original['plan_sha256']:
            raise ValueError('Paired planner response or hash differs')
    elif original['status'] not in ('invalid_plan', 'generation_error', 'context_violation'):
        raise ValueError('Unknown paired planner status')
    folder.mkdir()
    names = ('instruction.txt', 'sources.json', 'source-hashes.json', 'response.json',
             'plan.json', 'events.jsonl', 'stderr.log', 'transport.json')
    hashes = {'generation.json': baseline.sha256(source / 'generation.json')}
    for name in names:
        path = source / name
        if path.exists():
            hashes[name] = baseline.sha256(path)
            shutil.copy2(path, folder / name)
    result = dict(original, reused_from=source.as_posix(), reused_files=hashes)
    baseline.write_json(folder / 'generation.json', result)
    return plan, result


def generate_plan(view, folder, config, key, runtime):
    folder.mkdir(exist_ok=False)
    mode = config['planning_mode']
    prompt = planner_prompt(view, mode)
    schema = AGENT / ('intent.schema.json' if mode == 'evidence' else 'outline.schema.json')
    write_text(folder / 'instruction.txt', prompt)
    baseline.write_json(folder / 'sources.json', view.sources())
    baseline.write_json(folder / 'source-hashes.json', view.hashes())
    workspace = runtime / 'workspace'
    workspace.mkdir()
    write_text(workspace / 'sources.json', canonical(view.sources()) + '\n')
    shutil.copy2(schema, workspace / 'plan.schema.json')
    env = baseline.codex_environment(config, runtime, key)
    args = [config['codex_executable'], 'exec', '--skip-git-repo-check', '--ephemeral',
            '--json', '--color', 'never', '--cd', str(workspace)]
    for feature in ('shell_tool', 'view_image', 'memories', 'external_agent_memory_import'):
        args += ['-c', 'features.' + feature + '=false']
    if config.get('output_schema', True):
        args += ['--output-schema', str(workspace / 'plan.schema.json')]
    args += ['--output-last-message', str((folder / 'response.json').resolve()), '-']
    process = baseline.execute(args, workspace, env, folder / 'events.jsonl', folder / 'stderr.log',
                               config['generation_timeout_seconds'], input_text=prompt)
    for name in ('events.jsonl', 'stderr.log', 'response.json'):
        path = folder / name
        if path.exists() and key:
            write_text(path, read_text(path).replace(key, '[REDACTED]'))
    observed = tool_events(folder / 'events.jsonl')
    result = dict(process=process, **baseline.parse_events(folder / 'events.jsonl'), mode=mode,
                  source_hashes=view.hashes(), prompt_sha256=digest(prompt), tool_event_count=len(observed))
    plan = None
    if observed:
        result.update(status='context_violation', error='Planner used a forbidden tool')
    elif process['status'] != 'completed' or not result['turn_completed']:
        result['status'] = 'generation_error'
    else:
        try:
            candidate = baseline.read_json(folder / 'response.json')
            validate_plan(candidate, view, mode)
            plan = candidate
            baseline.write_json(folder / 'plan.json', plan)
            result.update(status='pass', plan_sha256=baseline.sha256(folder / 'plan.json'))
        except (OSError, ValueError, KeyError, TypeError) as error:
            # Invalid model plans do not become coder instructions. There is no
            # hidden retry: record the cost and use the inherited context only.
            result.update(status='invalid_plan', error=str(error), fallback='compiler_context_only')
    baseline.write_json(folder / 'generation.json', result)
    return plan, result
