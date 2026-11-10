"""Rebuild CODESYS reports and audit saved model inputs and event streams."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from layout import artifact_dir
from report import agent_data, export, functional_data
from run import ROOT, parse_events, read_json, sha256, write_json


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def save_json(path, value, check):
    if check:
        if read_json(path) != value:
            raise ValueError('Stale audit output: ' + relative(path))
    else:
        write_json(path, value)


def snapshot_inputs(folder, jobs, check):
    """Resolve each recorded input hash from an existing snapshot, worktree or Git."""
    versions = {}
    for job in jobs:
        manifest = read_json(ROOT / job['source'] / 'manifest.json')
        manifests = [manifest] + [item['previous_manifest'] for item in manifest.get('resumptions', [])]
        for task_id, digest in manifest.get('task_inputs', {}).items():
            path = ROOT / job['source'] / task_id / 'input-manifest.json'
            if sha256(path) != digest:
                raise ValueError('Task input manifest changed: ' + relative(path))
            manifests.append(read_json(path))
        for record in manifests:
            for name, digest in record['files'].items():
                versions.setdefault((name, digest), []).append(record['project_revision'])
    entries = []
    counts = Counter(name for name, _ in versions)
    for (name, digest), revisions in sorted(versions.items()):
        local = Path(name)
        if name.startswith('evaluation/batches/') and '/configs/' in name:
            local = Path('configs') / local.name
        if counts[name] > 1:
            local = local.with_name(local.stem + '.' + digest[:12] + local.suffix)
        target = folder / 'inputs' / local
        if target.exists():
            if sha256(target) != digest:
                raise ValueError('Archived input hash mismatch: ' + relative(target))
        elif check:
            raise FileNotFoundError(target)
        else:
            current = ROOT / name
            data = current.read_bytes() if current.exists() else b''
            if hashlib.sha256(data).hexdigest() != digest:
                for revision in dict.fromkeys(revisions):
                    result = subprocess.run(['git', 'show', revision + ':' + name], cwd=ROOT,
                                            capture_output=True, check=False)
                    if result.returncode == 0 and hashlib.sha256(result.stdout).hexdigest() == digest:
                        data = result.stdout
                        break
                else:
                    raise ValueError('Cannot recover recorded input: ' + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        entries.append(dict(original=name, sha256=digest, snapshot=relative(target),
                            recorded_revisions=sorted(set(revisions))))
    index = dict(method='Exact SHA-256 match against generation manifests and resumption history', files=entries)
    save_json(folder / 'inputs/manifest.json', index, check)
    return {(entry['original'], entry['sha256']): ROOT / entry['snapshot'] for entry in entries}


def instruction_text(source):
    tree = ast.parse(source.read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'INSTRUCTION'
                                                 for target in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError('Runner instruction is missing')


def specification_text(task, semantics):
    headings = ('## Trace and scan semantics', '## State observers', '## Time and numeric predicates')
    sections = re.split(r'(?m)(?=^## )', semantics)
    selected = [section.strip() for section in sections if section.split('\n', 1)[0] in headings]
    if len(selected) != 3:
        raise ValueError('Shared specification sections are missing')
    contract = {name: task['formal_specification'][name]
                for name in ('version', 'semantics', 'conventions', 'properties')}
    return ('# Formal specification\n\n' + '\n\n'.join(selected) + '\n\n## Task contract\n\n'
            + json.dumps(contract, indent=2, ensure_ascii=True) + '\n')


def expected_prompt(directory, task, config, source):
    text = instruction_text(source('evaluation/run.py'))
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
                            feedback=read_json(previous / 'codesys/result.json'))
        text += '\nRepair the previous artifact using the following compiler feedback. Return the entire corrected artifact.\n' + json.dumps(feedback)
    return text, specification


def audit_condition(job, snapshots):
    root = ROOT / job['source']
    manifest = read_json(root / 'manifest.json')
    source = lambda name: snapshots[(name, manifest['files'][name])]
    tasks = {task['id']: task for collection in manifest['config']['collections']
             for task in read_json(source('datasets/' + collection + '/tasks.json'))}
    active = {artifact_dir(root / task_id, attempt)
              for task_id in manifest['task_ids']
              for attempt in read_json(root / task_id / 'result.json')['attempts']}
    rows, findings, evidence = [], [], {}
    for events_path in sorted(root.glob('*/*/events.jsonl')):
        directory = events_path.parent
        task = tasks[directory.parent.name]
        task_id = directory.parent.name
        record_inputs = manifest
        if task_id in manifest.get('task_inputs', {}):
            path = root / task_id / 'input-manifest.json'
            if sha256(path) != manifest['task_inputs'][task_id]:
                raise ValueError('Task input manifest hash mismatch')
            record_inputs = read_json(path)
            name = 'datasets/' + task['collection'] + '/tasks.json'
            task = next(t for t in read_json(snapshots[(name, record_inputs['files'][name])]) if t['id'] == task_id)
        source = lambda name: snapshots[(name, record_inputs['files'][name])]
        expected, specification = expected_prompt(directory, task, manifest['config'], source)
        issues = []
        if (directory / 'instruction.txt').read_text(encoding='utf-8') != expected:
            issues.append('Saved prompt differs from the complete allowed input reconstruction')
        if (directory / 'task.md').read_text(encoding='utf-8') != task['prompt']:
            issues.append('Question differs from its archived record')
        spec_path = directory / 'specification.md'
        if specification is None and spec_path.exists():
            issues.append('Hidden condition includes a specification file')
        if specification is not None and (not spec_path.exists() or spec_path.read_text(encoding='utf-8') != specification):
            issues.append('Visible contract differs from the allowed fields and shared semantics')
        prompt_matches = not issues
        event_types, item_types, tools, errors, thread_ids = Counter(), Counter(), [], [], []
        for number, line in enumerate(events_path.read_text(encoding='utf-8').split('\n'), 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                issues.append('Malformed JSONL record at line ' + str(number))
                continue
            event_types[event['type']] += 1
            if event['type'] == 'thread.started':
                thread_ids.append(event['thread_id'])
            item = event.get('item', {})
            if item.get('type'):
                item_types[item['type']] += 1
                if item['type'] not in ('agent_message', 'reasoning', 'todo_list', 'error'):
                    tools.append(dict(line=number, event=event))
            if event['type'] not in ('thread.started', 'turn.started', 'turn.completed', 'turn.failed',
                                     'error', 'item.started', 'item.updated', 'item.completed'):
                issues.append('Unrecognized event type at line ' + str(number))
            if event['type'] in ('error', 'turn.failed'):
                errors.append(dict(line=number, event=event))
        if tools:
            issues.append('Tool or unknown item activity requires review')
        if len(thread_ids) != 1:
            issues.append('Invocation has an unexpected thread count')
        recorded = read_json(directory / 'generation.json')
        parsed = parse_events(events_path)
        for name in ('tool_calls', 'failed_tool_calls', 'usage', 'errors', 'turn_completed'):
            if recorded[name] != parsed[name]:
                issues.append('Generation metric disagrees with event stream: ' + name)
        for name in ('instruction.txt', 'task.md', 'specification.md', 'events.jsonl', 'generation.json',
                     'response.json', 'solution.json', 'stderr.log'):
            path = directory / name
            if path.exists():
                evidence[relative(path)] = sha256(path)
        rows.append(dict(task_id=task['id'], attempt=directory.name, active=directory in active,
                         prompt_matches_allowed_input=prompt_matches, events=relative(events_path),
                         event_types=dict(sorted(event_types.items())), item_types=dict(sorted(item_types.items())),
                         thread_ids=thread_ids, tool_events=tools, process_errors=errors, generation_status=recorded['status']))
        findings.extend(dict(task_id=task['id'], attempt=directory.name, issue=issue) for issue in issues)
    observed = {ROOT / row['events'] for row in rows}
    for directory in active:
        if directory / 'events.jsonl' not in observed:
            findings.append(dict(task_id=directory.parent.name, attempt=directory.name, issue='Missing event stream'))
    return dict(id=job['id'], formal_specification_visible=manifest['formal_specification_visible'],
                invocations=len(rows), active_invocations=sum(row['active'] for row in rows),
                tool_event_count=sum(len(row['tool_events']) for row in rows),
                matched_prompt_count=sum(row['prompt_matches_allowed_input'] for row in rows),
                findings=findings, attempts=rows, evidence_hashes=evidence)


def closeout(folder, check=False):
    batch = read_json(folder / 'manifest.json')
    jobs = batch['jobs']
    snapshots = snapshot_inputs(folder, jobs, check)
    audits = [audit_condition(job, snapshots) for job in jobs]
    thread_ids = [thread for item in audits for attempt in item['attempts'] for thread in attempt['thread_ids']]
    shared_threads = [thread for thread, count in Counter(thread_ids).items() if count > 1]
    audit = dict(status='pass' if not shared_threads and all(not item['findings'] for item in audits) else 'review_required',
                 method='Reconstruct every saved prompt from hashed inputs and same-task repair artifacts, then inspect every JSONL event including retired attempts',
                 invocations=sum(item['invocations'] for item in audits),
                 active_invocations=sum(item['active_invocations'] for item in audits),
                 matched_prompt_count=sum(item['matched_prompt_count'] for item in audits),
                 tool_event_count=sum(item['tool_event_count'] for item in audits), conditions=audits)
    audit['unique_threads'] = len(set(thread_ids))
    audit['shared_threads'] = shared_threads
    save_json(folder / 'context-audit.json', audit, check)
    if audit['status'] != 'pass':
        raise ValueError('Context audit requires review. Inspect context-audit.json before rebuilding reports.')
    conditions, exceptions = [], []
    dataset = relative(folder / 'inputs/datasets')
    for job in jobs:
        agent, functional = ROOT / job['source'], ROOT / job['functional']
        generation = read_json(agent / 'manifest.json')
        execution = read_json(functional / 'manifest.json')
        for task_id in generation['task_ids']:
            task = read_json(agent / task_id / 'result.json')
            observed = read_json(functional / task_id / 'result.json')
            if observed['status'] != 'no_compiled_candidate':
                start = observed.get('started_at', execution['started_at'])
                if datetime.fromisoformat(start) < datetime.fromisoformat(task['finished_at']):
                    raise ValueError('Functional execution preceded candidate generation: ' + task_id)
        for name, digest in execution['files'].items():
            if sha256(functional / 'sources' / name) != digest:
                raise ValueError('Functional source snapshot differs from its manifest')
        for task_id, sources in execution.get('task_sources', {}).items():
            for name, entry in sources.items():
                if sha256(ROOT / entry['snapshot']) != entry['sha256']:
                    raise ValueError('Functional task source snapshot changed: ' + task_id + ': ' + name)
        generated = agent_data('codesys', agent, dataset)
        tested = functional_data('codesys', agent, functional)
        export(agent, 'codesys', 'agent', generated, check, functional, dataset)
        export(functional, 'codesys', 'functional', tested, check, agent, dataset)
        if not check:
            export(agent, 'codesys', 'agent', generated, True, functional, dataset)
            export(functional, 'codesys', 'functional', tested, True, agent, dataset)
        errors = []
        for row in tested[1]:
            if row['status'] != 'completed':
                result = read_json(ROOT / row['evidence'])
                error = dict(task_id=row['task_id'], status=row['status'], error=result.get('error'),
                             evidence=row['evidence'], sha256=sha256(ROOT / row['evidence']))
                errors.append(error)
        exceptions.extend(dict(condition=job['id'], **error) for error in errors)
        conditions.append(dict(id=job['id'], model=job['model'], formal_specification_visible=job['formal_specification_visible'],
                               generation=generated[0], functional=tested[0], resumption_tasks=[
                                   task for item in generation.get('resumptions', []) for task in item['task_ids']],
                               source=job['source'], output=job['functional'], report_check='pass'))
    result = dict(status='closed_with_unassessed_cases' if exceptions else 'closed',
                  batch_status=batch['status'], context_audit=audit['status'], conditions=conditions,
                  exceptions=exceptions, functional_tests_after_generation=True,
                  source_files={relative(Path(__file__)): sha256(__file__), 'evaluation/report.py': sha256(ROOT / 'evaluation/report.py')})
    save_json(folder / 'closeout.json', result, check)
    report = render_report(result, audit, folder)
    if check:
        if (folder / 'report.md').read_text(encoding='utf-8') != report:
            raise ValueError('Stale batch report')
    else:
        (folder / 'report.md').write_text(report, encoding='utf-8')
    print('Closeout ' + result['status'] + ', context audit ' + audit['status'] + ', ' + str(audit['invocations']) + ' invocations')


def render_report(result, audit, folder):
    conditions = result['conditions']
    assessed = sum(item['functional']['assessed_cases'] for item in conditions)
    planned = sum(item['functional']['planned_cases'] for item in conditions)
    lines = ['# CODESYS specification visibility experiment', '',
             f"Six conditions cover 50 tasks and 500 acceptance cases each. Native execution assessed {assessed:,} of {planned:,} planned cases. "
             'All planned cases remain in the functional pass-rate denominator.', '',
             '## Conditions', '',
             'Codex CLI 0.166.0 used source revision `6ff1e1ca3b30fc8b914720681fcf5fe62e95f856`. '
             'The target was CODESYS V3.5 SP22 Patch 4, build 3.5.22.40, in local simulation. '
             'Each task allowed one initial candidate and at most two compiler-guided repairs. '
             'GPT used max reasoning with ChatGPT authentication, DeepSeek used high reasoning, and Kimi used max reasoning. '
             'Each task had ten private cases. Generation used fresh external workspaces and ephemeral conversations with shell, image and memory tools disabled.', '',
             'The hidden condition supplied the question, invocation environment, artifact schema, platform context and compiler feedback. '
             'The visible condition additionally supplied the formal contract and shared semantics. '
             'Functional execution followed generation of each evaluated candidate.', '',
             '## Results', '',
             '| Specification | Model | Initial / final compilation | Passed / planned cases | Assessed cases | Case pass rate | Passed / planned tasks | Task pass rate |',
             '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for item in conditions:
        g, f = item['generation'], item['functional']
        visibility = 'visible' if item['formal_specification_visible'] else 'hidden'
        assert f['planned_cases'] == 500 and f['planned_tasks'] == 50
        lines.append(f"| {visibility} | {item['model']} | {g['first_compile_passes']} / {g['final_compile_passes']} of 50 | {f['passed_cases']} / 500 | {f['assessed_cases']} | {f['case_pass_rate']:.2%} | {f['passed_tasks']} / 50 | {f['task_pass_rate']:.2%} |")
    lines += ['', 'Compilation and functional task rates use all 50 planned tasks. Functional case rates use all 500 planned cases per condition. '
              'Unassessed cases contribute no passes and remain in the denominator. '
              'One run per condition supports a descriptive comparison; reasoning settings and authentication differ across models.', '',
              '## Context audit', '',
              f"The audit reconstructed {audit['invocations']} saved prompts and matched {audit['matched_prompt_count']} to the permitted inputs. "
              f"It found {audit['tool_event_count']} tool events and {audit['unique_threads']} distinct conversation identifiers. "
              'Exact comparison checks the public question, allowed formal fields and same-task compiler repair feedback against hashed inputs. '
              'No recorded event indicates a read of private tests or another candidate. The audit covers saved prompts and CLI telemetry.', '',
              '## Unassessed tasks', '',
              '| Condition | Task | Outcome | Evidence |', '| --- | --- | --- | --- |']
    for item in result['exceptions']:
        link = Path(os.path.relpath(ROOT / item['evidence'], folder)).as_posix()
        outcome = {'no_compiled_candidate': 'No compiled candidate', 'harness_compile_error': 'Test-host compilation error',
                   'infrastructure_error': 'Native execution error'}.get(item['status'], item['status'])
        lines.append(f"| {item['condition']} | {item['task_id']} | {outcome} | [result]({link}) |")
    lines += ['', 'CP-018 requires a generic VARIANT interface unavailable in the installed compiler template. '
              'Compiler diagnostics and native execution errors remain attached to their candidates. '
              'Assertion-level expected and observed values appear in the condition reports.', '',
              '## Evidence', '',
              'The [context audit](context-audit.json), [closeout record](closeout.json) and [input manifest](inputs/manifest.json) '
              'record the checked artifacts and hashes. The [test expectation audit](../../../datasets/reports/test_case_validation.json) '
              'covers all 500 authored cases with independent scan recurrences.', '']
    for item in conditions:
        generation = Path(os.path.relpath(ROOT / item['source'] / 'report.md', folder)).as_posix()
        functional = Path(os.path.relpath(ROOT / item['output'] / 'report.md', folder)).as_posix()
        lines.append(f"- {item['id']}: [generation]({generation}), [functional]({functional})")
    command = 'py -3 -B evaluation/closeout.py --batch ' + relative(folder) + ' --check'
    lines += ['', '```powershell', command, '```', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    closeout((ROOT / args.batch).resolve(), args.check)


if __name__ == '__main__':
    main()
