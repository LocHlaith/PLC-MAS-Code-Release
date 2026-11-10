"""Reconstruct planner and coder inputs and bind evidence to submitted artifacts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from capability import assess, load_profile
from common import AGENT_ID, ROOT, baseline, canonical, digest, read_text, tool_events, tia_backend
from clarification import respond
from context import build_view, coding_context, planner_prompt, project_task
from interface import screen
from planning import validate_plan
from runner import paired_source, summarize


def audit(source):
    source = (ROOT / source).resolve()
    if not source.is_relative_to((ROOT / 'evaluation/results' / AGENT_ID).resolve()):
        raise ValueError('Audit only runs belonging to the new agent')
    manifest = baseline.read_json(source / 'manifest.json')
    config = manifest['config']
    platform = config.get('platform', 'codesys')
    if config.get('formal_specification_visible') is not False:
        raise ValueError('Clarification runs must hide the formal specification')
    if manifest['agent'] != AGENT_ID or manifest['status'] not in ('completed', 'failed'):
        raise ValueError('Audit a terminated run of this agent')
    findings, threads, copied_threads, records, invocations = [], [], [], [], 0
    for name, expected in manifest['files'].items():
        if baseline.sha256(ROOT / name) != expected:
            raise ValueError('Recorded input changed; audit its original checkout: ' + name)
    profile = load_profile(config)
    paired = paired_source(config, manifest.get('planning_source'))
    if paired is not None and manifest['task_ids'] != baseline.read_json(paired / 'manifest.json')['task_ids']:
        raise ValueError('Paired task selection or order differs')
    tasks = {t['id']: t for c in config['collections'] for t in baseline.read_json(ROOT / 'datasets' / c / 'tasks.json')}

    def check(condition, task_id, message):
        if not condition:
            findings.append(dict(task_id=task_id, message=message))

    def events(folder, task_id, reused=False):
        nonlocal invocations
        path = folder / 'events.jsonl'
        if not path.exists():
            check(False, task_id, 'Invocation telemetry is missing: ' + folder.name)
            return
        invocations += 0 if reused else 1
        check(not tool_events(path), task_id, 'Forbidden tool event')
        local_threads = []
        for line in read_text(path).split('\n'):
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get('type') == 'thread.started':
                local_threads.append(event['thread_id'])
        check(len(local_threads) == 1, task_id, 'Expected one fresh conversation per invocation')
        if not reused:
            threads.extend(local_threads)
        else:
            copied_threads.extend(local_threads)

    for task_id in manifest['task_ids']:
        folder = source / task_id
        if not (folder / 'result.json').exists():
            check(False, task_id, 'Planned task has no terminal record')
            continue
        record = baseline.read_json(folder / 'result.json')
        records.append(record)
        try:
            visible = config['formal_specification_visible']
            projected = project_task(tasks[task_id], visible)
            view, selection = build_view(projected, visible, platform)
            check(baseline.read_json(folder / 'generation-input.json') == projected, task_id, 'Generation view differs from allowed fields')
            check(baseline.read_json(folder / 'source-hashes.json') == view.hashes(), task_id, 'Source hashes differ')
            compatibility = assess(view.question, profile)
            check(baseline.read_json(folder / 'platform-compatibility.json') == compatibility, task_id, 'Platform classification differs')
            should_stop = compatibility['status'] == 'unsupported_platform' and config['capability_policy'] == 'stop_known'
            if should_stop:
                check(record['status'] == 'unsupported_platform' and not record['attempts'] and 'planning' not in record,
                      task_id, 'Unsupported task entered generation or gained compilation credit')
                check(not list(folder.glob('attempt-*')) and not (folder / 'planning').exists(),
                      task_id, 'Unsupported task contains unexpected generation files')
                continue
            plan, mode = None, config['planning_mode']
            if mode != 'off':
                planning = folder / 'planning'
                check(read_text(planning / 'instruction.txt') == planner_prompt(view, mode), task_id, 'Planner prompt differs')
                check(baseline.read_json(planning / 'sources.json') == view.sources(), task_id, 'Planner source text differs')
                check(baseline.read_json(planning / 'source-hashes.json') == view.hashes(), task_id, 'Planner source hashes differ')
                reused = bool(record['planning'].get('reused_from'))
                check(reused == (paired is not None), task_id, 'Planner reuse differs from condition')
                if reused:
                    origin = paired / task_id / 'planning'
                    check(record['planning']['reused_from'] == origin.as_posix(), task_id, 'Wrong paired planner source')
                    original = baseline.read_json(origin / 'generation.json')
                    local = {k: v for k, v in record['planning'].items() if k not in ('reused_from', 'reused_files')}
                    check(local == original, task_id, 'Reused planner accounting differs')
                    expected_names = {p.name for p in origin.iterdir() if p.is_file()}
                    check(set(record['planning']['reused_files']) == expected_names, task_id, 'Reused file inventory differs')
                    for name, expected in record['planning']['reused_files'].items():
                        check(baseline.sha256(origin / name) == expected, task_id, 'Paired planner evidence changed')
                        if name != 'generation.json':
                            check(baseline.sha256(planning / name) == expected, task_id, 'Copied planner evidence changed')
                events(planning, task_id, reused)
                if platform == 'tia':
                    tia_backend().audit_transport(planning, config)
                check(baseline.read_json(planning / 'generation.json') == record['planning'], task_id, 'Planning accounting differs')
                if record['planning']['status'] == 'pass':
                    plan = baseline.read_json(planning / 'plan.json')
                    validate_plan(plan, view, mode)
                    check(plan == baseline.read_json(planning / 'response.json'), task_id, 'Validated plan differs from model output')
                    check(baseline.sha256(planning / 'plan.json') == record['planning']['plan_sha256'], task_id, 'Plan hash differs')
                elif record['planning']['status'] in ('context_violation', 'generation_error'):
                    check(not record['attempts'], task_id, 'Rejected planner was followed by coding')
                    continue
                else:
                    check(record['planning']['status'] == 'invalid_plan', task_id, 'Unknown planner disposition')
            dialog = respond(tasks[task_id], plan.get('questions', []) if plan else [], config['clarification_policy'])
            check(baseline.read_json(folder / 'clarification.json') == dialog, task_id, 'Clarification routing or disclosure differs')
            check(record['clarification'] == dialog, task_id, 'Clarification accounting differs')
            content = coding_context(view, plan, mode if plan is not None else 'off', dialog['transcript'])
            previous = None
            check(len(record['attempts']) <= 3, task_id, 'Compiler repair budget exceeded')
            check(len(list(folder.glob('attempt-*'))) == len(record['attempts']), task_id, 'Attempt directories differ from recorded budget')
            native_pass = any(a.get('compile', {}).get('status') == 'pass' for a in record['attempts'])
            check((record['status'] == 'compiled') == native_pass, task_id, 'Task compilation status differs from native evidence')
            for index, attempt in enumerate(record['attempts']):
                directory = folder / ('attempt-%02d' % index)
                check(attempt['attempt'] == index, task_id, 'Attempt numbering changed')
                check(read_text(directory / 'context.md') == content, task_id, 'Coder context differs')
                expected_record = dict(agent=AGENT_ID, mode=mode if plan is not None else 'off', source_hashes=view.hashes(), dialect=selection,
                                       context_sha256=digest(content), plan_sha256=record.get('planning', {}).get('plan_sha256'),
                                       transcript_sha256=digest(canonical(dialog['transcript'])))
                check(baseline.read_json(directory / 'context.json') == expected_record, task_id, 'Coder context record differs')
                instruction = tia_backend().instruction() if platform == 'tia' else baseline.INSTRUCTION
                prompt = instruction + '\n' + content + '\n\n<task>\n' + view.question + '\n</task>\n\n<invocation-environment>\n' + view.environment + '\n</invocation-environment>\n'
                if visible:
                    prompt += '\n<formal-specification>\n' + view.formal + '</formal-specification>\n'
                if not config.get('output_schema', True):
                    prompt += '\n<artifact-schema>\n' + read_text(ROOT / 'evaluation/solution.schema.json') + '\n</artifact-schema>\n'
                if previous:
                    prompt += '\nRepair the previous artifact using the following compiler feedback. Return the entire corrected artifact.\n' + json.dumps(previous)
                check(read_text(directory / 'instruction.txt') == prompt, task_id, 'Coder prompt differs from permitted inputs')
                check(baseline.read_json(directory / 'previous.json') == previous, task_id, 'Repair payload contains different history')
                specification = directory / 'specification.md'
                check((specification.exists() and read_text(specification) == view.formal) if visible else not specification.exists(),
                      task_id, 'Formal visibility mismatch')
                events(directory, task_id)
                if platform == 'tia':
                    tia_backend().audit_transport(directory, config)
                generation = attempt['generation']
                check(baseline.read_json(directory / 'generation.json') == generation, task_id, 'Generation accounting differs')
                solution = directory / 'solution.json'
                if solution.exists():
                    value = baseline.read_json(solution)
                    check(value == baseline.read_json(directory / 'response.json'), task_id, 'Candidate differs from model output')
                    check(baseline.sha256(solution) == generation.get('solution_sha256'), task_id, 'Candidate hash differs')
                    if (directory / 'interface-screen.json').exists():
                        check(baseline.read_json(directory / 'interface-screen.json') == screen(view.question, value, platform), task_id, 'Interface screen differs')
                if 'compile' in attempt:
                    check(baseline.read_json(directory / platform / 'result.json') == attempt['compile'], task_id, 'Native evidence differs')
                    check(attempt['compile']['solution_sha256'] == baseline.sha256(solution), task_id, 'Compiler checked a different artifact')
                    previous = dict(solution=baseline.read_json(solution), feedback=attempt['compile'])
                elif generation['status'] == 'artifact_error':
                    response = directory / 'response.json'
                    previous = dict(response=read_text(response) if response.exists() else '', feedback=generation['error'])
        except (OSError, ValueError, KeyError, TypeError) as error:
            check(False, task_id, str(error))
    check(len(threads) == len(set(threads)), '*', 'Conversation identifiers were reused')
    check(not set(threads).intersection(copied_threads), '*', 'Coder resumed a copied planner conversation')
    expected_summary = summarize(records, len(manifest['task_ids']))
    check(baseline.read_json(source / 'summary.json') == expected_summary, '*', 'Aggregate accounting differs from task records')
    check(invocations == expected_summary['model_invocations'], '*', 'Invocation count differs from recorded telemetry')
    result = dict(status='pass' if not findings else 'fail', invocations=invocations, conversation_ids=threads,
                  reused_planner_conversation_ids=copied_threads, findings=findings,
                  scope='Source boundaries, prompt reconstruction, accounting and artifact identity; semantic entailment is not established.')
    baseline.write_json(source / 'context-audit.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    result = audit(parser.parse_args().run)
    print(json.dumps({k: result[k] for k in ('status', 'invocations', 'findings')}, indent=2))
    raise SystemExit(0 if result['status'] == 'pass' else 1)
