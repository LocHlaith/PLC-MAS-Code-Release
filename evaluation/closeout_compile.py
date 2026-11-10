"""Validate and summarize the completed CODESYS compiler-context experiment."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path

from closeout import expected_prompt, relative, save_json, snapshot_inputs
from layout import artifact_dir
from report import agent_data, export, functional_data
from run import ROOT, parse_events, read_json, sha256


def audit_condition(job, snapshots):
    output = ROOT / job['source']
    manifest = read_json(output / 'manifest.json')

    def source(name):
        return snapshots[(name, manifest['files'][name])]

    selector_path = source('agents/codex-st-compile-v1/context.py')
    spec = importlib.util.spec_from_file_location('archived_compile_context', selector_path)
    selector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(selector)
    tasks = {task['id']: task for collection in manifest['config']['collections']
             for task in read_json(source('datasets/' + collection + '/tasks.json'))}
    active = {artifact_dir(output / task_id, attempt)
              for task_id in manifest['task_ids']
              for attempt in read_json(output / task_id / 'result.json')['attempts']}
    if active != set(output.glob('*/attempt-*')):
        raise ValueError('Attempt directories differ from task records: ' + job['id'])
    attempts, threads, evidence, findings = [], [], {}, []
    for directory in sorted(active):
        task = tasks[directory.parent.name]
        context, selection = selector.select_context(task['prompt'])
        issues = []
        if (directory / 'context.md').read_text(encoding='utf-8') != context:
            issues.append('Context text differs from public-question selection')
        if read_json(directory / 'context.json') != selection:
            issues.append('Context selection differs from archived inputs')
        local_config = dict(manifest['config'], platform_context=str(directory / 'context.md'))
        prompt, specification = expected_prompt(directory, task, local_config,
            lambda name: Path(name) if Path(name).is_absolute() else source(name))
        if (directory / 'instruction.txt').read_text(encoding='utf-8') != prompt:
            issues.append('Prompt differs from permitted inputs')
        if (directory / 'task.md').read_text(encoding='utf-8') != task['prompt']:
            issues.append('Public question differs from the archived task')
        spec_path = directory / 'specification.md'
        if (specification is None and spec_path.exists()) or (specification is not None and
                (not spec_path.exists() or spec_path.read_text(encoding='utf-8') != specification)):
            issues.append('Formal specification visibility mismatch')
        events_path = directory / 'events.jsonl'
        events = [json.loads(line) for line in events_path.read_text(encoding='utf-8').split('\n') if line.strip()]
        identifiers = [event['thread_id'] for event in events if event['type'] == 'thread.started']
        if len(identifiers) != 1:
            issues.append('Invocation must have exactly one conversation identifier')
        tools = [event for event in events if event.get('item', {}).get('type') not in
                 (None, 'agent_message', 'reasoning', 'todo_list', 'error')]
        if tools:
            issues.append('Tool or unknown item activity was recorded')
        if any(event['type'] not in ('thread.started', 'turn.started', 'turn.completed', 'turn.failed',
                                     'error', 'item.started', 'item.updated', 'item.completed') for event in events):
            issues.append('Unknown event type was recorded')
        parsed, recorded = parse_events(events_path), read_json(directory / 'generation.json')
        for name in ('tool_calls', 'failed_tool_calls', 'usage', 'errors', 'turn_completed'):
            if parsed[name] != recorded[name]:
                issues.append('Event metric differs: ' + name)
        threads.extend(identifiers)
        for name in ('context.md', 'context.json', 'instruction.txt', 'task.md', 'specification.md',
                     'events.jsonl', 'generation.json', 'response.json', 'solution.json', 'stderr.log'):
            path = directory / name
            if path.exists():
                evidence[relative(path)] = sha256(path)
        attempts.append(dict(task_id=task['id'], attempt=directory.name, matched=not issues,
                             tool_events=len(tools), conversation_ids=identifiers))
        findings.extend(dict(task_id=task['id'], attempt=directory.name, issue=issue) for issue in issues)
    return dict(id=job['id'], invocations=len(attempts), matched_prompts=sum(a['matched'] for a in attempts),
                tool_events=sum(a['tool_events'] for a in attempts), conversation_ids=threads,
                attempts=attempts, findings=findings, evidence_hashes=evidence)


def render(result, folder):
    totals, audit = result['totals'], result['context_audit']
    lines = ['# CODESYS compiler-context experiment', '',
        f"All six conditions completed 50 tasks each. Initial compilation passed for {totals['initial_compilation']}/300 "
        f"tasks; final compilation passed for {totals['final_compilation']}/300. Native simulation assessed "
        f"{totals['assessed_cases']:,}/3,000 cases, with {totals['passed_cases']:,} case passes and "
        f"{totals['passed_tasks']}/300 tasks passing all ten cases.", '',
        '## Conditions', '',
        '`codex-st-compile-v1` augments Codex CLI 0.166.0 with public-question-selected CODESYS language notes. '
        'Each task allowed one initial submission and at most two compiler-guided repairs. '
        'The target was CODESYS V3.5 SP22 Patch 4, build 3.5.22.40, in local simulation. '
        'GPT and Kimi used max reasoning; DeepSeek used high reasoning. GPT used ChatGPT authentication, '
        'and the other models used API keys. Tests used the current contract profile and a 10 ms simulation task.', '',
        'Hidden conditions supplied the question, invocation environment, artifact schema, selected dialect notes '
        'and same-task compiler feedback. Visible conditions also supplied the formal contract and shared semantics. '
        'Every invocation used a fresh external workspace and conversation. Private tests began after all six '
        'generation conditions finished.', '',
        '## Results', '',
        '| Specification | Model | Initial / final compilation, of 50 | Repairs | Passed / assessed / planned cases | Case pass rate | Passed / planned tasks | Task pass rate |',
        '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for row in result['conditions']:
        g, f = row['generation'], row['functional']
        visibility = 'visible' if row['formal_specification_visible'] else 'hidden'
        lines.append(f"| {visibility} | {row['model']} | {g['first_compile_passes']} / {g['final_compile_passes']} | "
                     f"{g['repair_attempts']} | {f['passed_cases']} / {f['assessed_cases']} / 500 | "
                     f"{f['case_pass_rate']:.2%} | {f['passed_tasks']} / 50 | {f['task_pass_rate']:.2%} |")
    lines += ['', 'Rates retain all 50 planned tasks and 500 planned cases per condition. '
        'Compilation failures and unassessed cases contribute no passes. First-attempt compilation uses attempt 00; '
        'repairs do not replace that measurement.', '', '## Context audit', '',
        f"The audit reconstructed {audit['invocations']} prompts from archived inputs and matched all "
        f"{audit['matched_prompts']}. It found {audit['tool_events']} tool events and "
        f"{audit['unique_conversations']} distinct conversation identifiers. It checked the public question, "
        'selected language notes, formal visibility, same-task repair feedback and saved event metrics. '
        'Candidate hashes and native results also passed all twelve generation and functional report checks. '
        'This evidence covers saved prompts and CLI telemetry.', '', '## Unassessed tasks', '',
        '| Condition | Task | Outcome | Evidence |', '| --- | --- | --- | --- |']
    for row in result['unassessed']:
        link = Path(os.path.relpath(ROOT / row['evidence'], folder)).as_posix()
        lines.append(f"| {row['condition']} | {row['task_id']} | {row['status'].replace('_', ' ')} | [result]({link}) |")
    lines += ['', 'CP-018 has no compiled candidate in any condition. The requested VARIANT interface is unavailable '
        'in the qualified compiler template. Hidden DeepSeek PC-009 ended with a generation transport timeout, '
        'so its ten cases have no candidate. No native execution error occurred among the 293 compiled candidates.', '',
        '## Interpretation', '',
        'The [six-condition baseline](../codex-0.166.0-codesys-specification-visibility/report.md) '
        'recorded 281/300 initial and 294/300 final compilation passes; this agent '
        'recorded 289/300 and 293/300. Initial acceptance increased by eight tasks, while final acceptance '
        'did not increase. These are single-run, in-sample observations: the language guide was developed using '
        'baseline diagnostic categories. They do not establish a generalization benefit.', '',
        'All public questions match the baseline. The visible contracts for CP-008 and CP-009 include numerical '
        'errata E001/E002; the remaining 48 contracts match. These two tasks require separate treatment when '
        'attributing changes solely to the agent. Functional evaluation uses the current contract profile.', '',
        'LP-003 fails T07/T08 in every condition. The expected scientific-notation strings trigger exact equality '
        'in the current test generator, and the saved observations differ only at floating-point precision. '
        'The twelve case failures remain in the reported scores; they should be interpreted with the '
        '[measurement review](../../analysis/intent-design-20261107/report.md#measurement-issues). '
        'The saved tests and candidates were not changed during closeout.', '', '## Evidence', '',
        'The [closeout record](closeout.json), [context audit](context-audit.json), '
        '[input index](inputs/manifest.json) and [batch manifest](manifest.json) retain checked hashes and coverage. '
        'Condition reports contain assertion-level observations, elapsed time and reported tokens.', '']
    for row in result['conditions']:
        generation = Path(os.path.relpath(ROOT / row['source'] / 'report.md', folder)).as_posix()
        functional = Path(os.path.relpath(ROOT / row['output'] / 'report.md', folder)).as_posix()
        lines.append(f"- {row['id']}: [generation]({generation}), [functional]({functional})")
    lines += ['', '```powershell', 'py -3 -B evaluation/closeout_compile.py --batch ' + relative(folder) + ' --check', '```', '']
    return '\n'.join(lines)


def closeout(folder, check=False):
    batch = read_json(folder / 'manifest.json')
    if batch['agent'] != 'codex-st-compile-v1' or batch['status'] != 'completed' or len(batch['jobs']) != 6:
        raise ValueError('Expected a completed six-condition compiler-context batch')
    for entry in batch['snapshots']:
        if sha256(ROOT / entry['snapshot']) != entry['sha256']:
            raise ValueError('Batch snapshot changed: ' + entry['original'])
    for entry in batch['qualifications'].values():
        if sha256(ROOT / entry['path']) != entry['sha256'] or read_json(ROOT / entry['path'])['status'] != 'pass':
            raise ValueError('Native qualification evidence changed')
    snapshots = snapshot_inputs(folder, batch['jobs'], check)
    audits = [audit_condition(job, snapshots) for job in batch['jobs']]
    identifiers = [identifier for audit in audits for identifier in audit['conversation_ids']]
    duplicate_ids = [key for key, count in Counter(identifiers).items() if count > 1]
    audit = dict(status='pass' if not duplicate_ids and all(not a['findings'] for a in audits) else 'review_required',
                 invocations=sum(a['invocations'] for a in audits), matched_prompts=sum(a['matched_prompts'] for a in audits),
                 tool_events=sum(a['tool_events'] for a in audits), unique_conversations=len(set(identifiers)),
                 duplicate_conversations=duplicate_ids, conditions=audits)
    save_json(folder / 'context-audit.json', audit, check)
    if audit['status'] != 'pass':
        raise ValueError('Review the batch context audit findings')
    generation_end = max(datetime.fromisoformat(read_json(ROOT / job['source'] / 'manifest.json')['finished_at'])
                         for job in batch['jobs'])
    conditions, unassessed = [], []
    totals = dict(initial_compilation=0, final_compilation=0, assessed_cases=0, passed_cases=0, passed_tasks=0)
    for job in batch['jobs']:
        if any(stage['status'] != 'completed' for stage in job['stages'].values()):
            raise ValueError('A condition stage did not complete: ' + job['id'])
        agent, functional = ROOT / job['source'], ROOT / job['functional']
        execution = read_json(functional / 'manifest.json')
        if datetime.fromisoformat(execution['started_at']) < generation_end:
            raise ValueError('Private testing began before all generation finished')
        for name, digest in execution['files'].items():
            if sha256(functional / 'sources' / name) != digest:
                raise ValueError('Functional source snapshot changed: ' + name)
        generated = agent_data('codesys', agent, relative(folder / 'inputs/datasets'))
        tested = functional_data('codesys', agent, functional)
        for output, kind, data, other in ((agent, 'agent', generated, functional),
                                          (functional, 'functional', tested, agent)):
            export(output, 'codesys', kind, data, True, other)
        if generated[0]['completed_tasks'] != 50 or tested[0]['planned_cases'] != 500:
            raise ValueError('Unexpected condition coverage')
        for row in tested[1]:
            if row['status'] != 'completed':
                unassessed.append(dict(condition=job['id'], task_id=row['task_id'], status=row['status'],
                                       evidence=row['evidence'], sha256=sha256(ROOT / row['evidence'])))
        conditions.append(dict(id=job['id'], model=job['model'], formal_specification_visible=job['formal_specification_visible'],
                               generation=generated[0], functional=tested[0], source=job['source'],
                               output=job['functional'], report_check='pass'))
        totals['initial_compilation'] += generated[0]['first_compile_passes']
        totals['final_compilation'] += generated[0]['final_compile_passes']
        for name in ('assessed_cases', 'passed_cases', 'passed_tasks'):
            totals[name] += tested[0][name]
    result = dict(status='closed_with_unassessed_cases' if unassessed else 'closed', batch_status=batch['status'],
                  totals=totals, context_audit={k:v for k,v in audit.items() if k != 'conditions'}, conditions=conditions,
                  unassessed=unassessed, functional_tests_after_all_generation=True,
                  source_files={name:sha256(ROOT / name) for name in
                                ('evaluation/closeout_compile.py', 'evaluation/closeout.py', 'evaluation/report.py')})
    save_json(folder / 'closeout.json', result, check)
    report = render(result, folder)
    if check:
        if (folder / 'report.md').read_text(encoding='utf-8') != report:
            raise ValueError('Stale batch report')
    else:
        (folder / 'report.md').write_text(report, encoding='utf-8', newline='\n')
    print(json.dumps(dict(status=result['status'], totals=totals, prompts=audit['invocations'], audit=audit['status'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    closeout((ROOT / args.batch).resolve(), args.check)
