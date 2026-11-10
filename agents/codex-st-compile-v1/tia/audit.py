"""Audit TIA context, visibility and same-task compiler repair inputs."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys


def _context_module():
    name = '_compile_v1_tia_context'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name('context.py'))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


context = _context_module()
ROOT = context.ROOT
select_context = context.select_context
sys.path.insert(0, str(ROOT / 'evaluation'))
from closeout import instruction_text, specification_text
from run import read_json, sha256, write_json


def tool_events(path):
    """Use the CODESYS agent's event policy without importing its runner."""
    kinds = {'command_execution', 'mcp_tool_call', 'web_search', 'file_change', 'collab_tool_call'}
    result = []
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('type') in ('item.started', 'item.updated', 'item.completed'):
            if event.get('item', {}).get('type') in kinds:
                result.append(event)
    return result


def expected_prompt(directory, task, config, source):
    """Rebuild the TIA input from evaluator sources and permitted artifacts."""
    if config.get('platform') != 'tia':
        raise ValueError('This auditor requires a TIA generation condition')
    text = instruction_text(source('evaluation/tia/adapter.py'))
    if config.get('platform_context'):
        text += '\n' + source(config['platform_context']).read_text(encoding='utf-8')
    text += ('\n\n<task>\n' + task['prompt'] + '\n</task>\n\n<invocation-environment>\n'
             + source('datasets/EXECUTION_CONTRACT.md').read_text(encoding='utf-8') + '\n</invocation-environment>\n')
    specification = None
    if config.get('formal_specification_visible', False):
        specification = specification_text(task, source('datasets/FORMAL_SPECIFICATIONS.md').read_text(encoding='utf-8'))
        text += '\n<formal-specification>\n' + specification + '</formal-specification>\n'
    if not config.get('output_schema', True):
        text += '\n<artifact-schema>\n' + source('evaluation/solution.schema.json').read_text(encoding='utf-8') + '\n</artifact-schema>\n'
    match = re.fullmatch(r'(.*attempt-)(\d+)', directory.name)
    if match is None:
        raise ValueError('Unexpected attempt directory: ' + str(directory))
    attempt = int(match.group(2))
    if attempt:
        previous = directory.with_name(match.group(1) + '%02d' % (attempt - 1))
        generation = read_json(previous / 'generation.json')
        if generation['status'] == 'artifact_error':
            response = previous / 'response.json'
            feedback = dict(response=response.read_text(encoding='utf-8') if response.exists() else '',
                            feedback=generation['error'])
        else:
            feedback = dict(solution=read_json(previous / 'solution.json'),
                            feedback=read_json(previous / 'tia/result.json'))
        text += '\nRepair the previous artifact using the following compiler feedback. Return the entire corrected artifact.\n' + json.dumps(feedback)
    return text, specification


def audit(source):
    source = (ROOT / source).resolve()
    manifest = read_json(source / 'manifest.json')
    if manifest['config'].get('platform') != 'tia':
        raise ValueError('This auditor requires a TIA generation condition')
    for name, expected in manifest['files'].items():
        if sha256(ROOT / name) != expected:
            raise ValueError('Recorded source changed: ' + name)
    for transition in manifest.get('transport_transitions', []):
        path = ROOT / transition['record']
        if sha256(path) != transition['sha256']:
            raise ValueError('Transport transition record changed')
        history = read_json(path)
        for item in history['original_manifests']:
            if sha256(ROOT / item['path']) != item['sha256']:
                raise ValueError('Original transport manifest changed')
        for name, digest in history['retained_results'].items():
            if sha256(ROOT / name) != digest:
                raise ValueError('Retained task result changed: ' + name)
    config = manifest['config']
    tasks = {task['id']: task for collection in config['collections']
             for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')}
    attempts, findings, threads = [], [], []
    for directory in sorted(source.glob('*/*attempt-*')):
        task = tasks[directory.parent.name]
        selected_context, selection = select_context(task['prompt'])
        local_findings = []
        if not (directory / 'context.md').exists() or (directory / 'context.md').read_text(encoding='utf-8') != selected_context:
            local_findings.append('Context text differs from public-question selection')
        if not (directory / 'context.json').exists() or read_json(directory / 'context.json') != selection:
            local_findings.append('Context selection record differs')
        instruction = directory / 'instruction.txt'
        if not instruction.exists():
            local_findings.append('Invocation was interrupted before prompt persistence')
        elif (directory / 'context.md').exists():
            local_config = dict(config, platform_context=(directory / 'context.md').as_posix())
            expected, specification = expected_prompt(directory, task, local_config, lambda name: ROOT / name)
            if instruction.read_text(encoding='utf-8') != expected:
                local_findings.append('Prompt differs from permitted inputs')
            spec_path = directory / 'specification.md'
            if (specification is None and spec_path.exists()) or (specification is not None and
                    (not spec_path.exists() or spec_path.read_text(encoding='utf-8') != specification)):
                local_findings.append('Formal visibility mismatch')
        events = directory / 'events.jsonl'
        if events.exists():
            if tool_events(events):
                local_findings.append('Tool activity was recorded')
            for line in events.read_text(encoding='utf-8', errors='replace').splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get('type') == 'thread.started':
                    threads.append(event['thread_id'])
        compiled = directory / 'tia/result.json'
        if compiled.exists() and read_json(compiled)['solution_sha256'] != sha256(directory / 'solution.json'):
            local_findings.append('Compiled artifact hash mismatch')
        relative = directory.relative_to(ROOT).as_posix()
        findings.extend(dict(attempt=relative, message=message) for message in local_findings)
        attempts.append(dict(path=relative, prompt_sha256=sha256(instruction) if instruction.exists() else None,
                             context_sha256=selection['context_sha256'], matched=not local_findings))
    if len(set(threads)) != len(threads):
        findings.append(dict(message='A conversation identifier was reused'))
    result = dict(status='pass' if not findings else 'fail', platform='tia', attempts=attempts, findings=findings,
                  conversation_ids=threads, matched_prompts=sum(row['matched'] for row in attempts))
    write_json(source / 'context-audit.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    result = audit(args.run)
    print(json.dumps({key: result[key] for key in ('status', 'matched_prompts', 'findings')}, indent=2))
    raise SystemExit(0 if result['status'] == 'pass' else 1)
