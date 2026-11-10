"""Audit and report the completed course-public CODESYS formal-agent batch."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import sys

from closeout import relative, save_json
from layout import artifact_dir
from report import functional_data, selected_candidate
from run import ROOT, read_json, sha256

AGENT = ROOT / 'agents/codex-st-formal-v1'
sys.path.insert(0, str(AGENT))
import runner
sys.path.insert(0, str(AGENT))
from experiment import summary_data
from input_audit import audit
from verification import report_data


def save_text(path, value, check):
    if check:
        if path.read_text(encoding='utf-8') != value:
            raise ValueError('Stale report: ' + relative(path))
    else:
        path.write_text(value, encoding='utf-8', newline='\n')


def scoped_jobs(batch):
    policy = batch['execution_policy']
    selected = policy['task_ids']
    return [dict(job, task_ids=[t for t in job['task_ids'] if t in selected])
            for job in batch['jobs'] if job['model'] not in policy['paused_models']]


def audit_snapshots(folder, batch):
    evidence = {}
    for entry in batch['input_sets'].values():
        for name, expected in entry['files'].items():
            path = folder / entry['directory'] / name
            if sha256(path) != expected:
                raise ValueError('Frozen source changed: ' + relative(path))
            evidence[relative(path)] = expected
    qualification = ROOT / batch['qualification'] / 'qualification.json'
    if sha256(qualification) != batch['qualification_sha256'] or read_json(qualification)['status'] != 'pass':
        raise ValueError('Native qualification differs')
    evidence[relative(qualification)] = sha256(qualification)
    return evidence


def generation_data(source, manifest, tasks):
    rows, records, evidence = [], [], {}
    for task_id in manifest['task_ids']:
        folder = source / task_id
        record, task = read_json(folder / 'result.json'), tasks[task_id]
        if record['task_id'] != task_id or any(record[k] != task[k] for k in
                ('collection', 'difficulty', 'prompt_sha256', 'evaluation_prompt_sha256')):
            raise ValueError('Task identity differs: ' + task_id)
        if [t['id'] for t in record['tests']] != [t['id'] for t in task['formal_specification']['test_cases']]:
            raise ValueError('Test inventory differs: ' + task_id)
        if record['status'] not in ('compiled', 'failed', 'unsupported_platform', 'context_violation'):
            raise ValueError('Unfinished generation: ' + task_id)
        for attempt in record['attempts']:
            if 'compile' not in attempt:
                continue
            directory = artifact_dir(folder, attempt)
            native = read_json(directory / 'codesys/result.json')
            if native != attempt['compile'] or sha256(directory / 'solution.json') != native['solution_sha256']:
                raise ValueError('Compiler candidate binding differs: ' + task_id)
            if native['status'] == 'pass' and native['error_count'] != 0:
                raise ValueError('Successful compilation contains errors: ' + task_id)
        candidate = selected_candidate(source, record)
        if (record['status'] == 'compiled') != (candidate is not None):
            raise ValueError('Candidate status differs: ' + task_id)
        attempts = record['attempts']
        rows.append(dict(task_id=task_id, status=record['status'],
            initial_compile_pass=bool(attempts and attempts[0].get('compile', {}).get('status') == 'pass'),
            repair_attempts=max(0, len(attempts) - 1),
            candidate=relative(candidate) if candidate else None,
            solution_sha256=sha256(candidate) if candidate else None,
            evidence=relative(folder / 'result.json')))
        records.append(record)
        for path in sorted(folder.rglob('*')):
            if path.is_file() and path.suffix in ('.json', '.jsonl', '.md', '.txt', '.py', '.log', '.st', '.scl', '.zip'):
                evidence[relative(path)] = sha256(path)
    summary = runner.summarize(records, len(rows))
    if summary != read_json(source / 'summary.json'):
        raise ValueError('Generation summary differs: ' + relative(source))
    return summary, rows, dict(status='pass', task_count=len(rows), evidence_hashes=evidence)


def condition_report(job, generated, functional, formal, tasks):
    rows = {r['task_id']: r for r in formal['results']}
    lines = ['# CODESYS generation and formal results', '',
        f"Model: `{job['model']}`. Public specification: "
        + ('visible.' if job['formal_specification_visible'] else 'hidden, with bounded clarification answers.'), '',
        f"Initial compilation passed for {generated['first_compile_passes']}/20 tasks; "
        f"final compilation passed for {generated['final_compile_passes']}/20. "
        f"Native simulation passed {functional['passed_cases']}/200 cases and all cases for "
        f"{functional['passed_tasks']}/20 tasks. Formal outcomes: `{json.dumps(formal['outcomes'], sort_keys=True)}`.", '',
        'Formal outcomes cover the compiled candidates in the current manifest. Historical candidates outside '
        'that task list remain archived. PROVED retains the native evidence and a model-authored source review; '
        'the prose correspondence argument is not machine-checked. Website submissions were blocked.', '',
        '| Task | Generation | Initial compilation | Repairs | Formal outcome |',
        '| --- | --- | --- | ---: | --- |']
    for task in tasks:
        lines.append(f"| [{task['task_id']}]({task['task_id']}/result.json) | {task['status']} | "
            f"{'pass' if task['initial_compile_pass'] else 'no pass'} | {task['repair_attempts']} | "
            f"{rows.get(task['task_id'], {}).get('status', 'NOT_RUN')} |")
    lines += ['', '[Input audit](context-audit.json), [formal evidence](formal-summary.json), '
              '[candidate fingerprints](tasks.json), [validation](validation.json), and '
              '[functional results](../functional/report.md).', '']
    return '\n'.join(lines)


def functional_report(summary, rows):
    lines = ['# CODESYS functional results', '',
        f"Native simulation assessed {summary['assessed_cases']}/{summary['planned_cases']} cases. "
        f"It passed {summary['passed_cases']} cases and all ten cases for {summary['passed_tasks']}/20 tasks. "
        'Rates include every planned task and case. CP-018 has no compiled candidate because the qualified '
        'template does not support its required VARIANT interface.', '',
        'Each completed suite is bound to the compiled candidate by SHA-256. These results describe finite '
        'test traces; [formal evidence](../generation/formal-summary.json) is assessed separately.', '',
        '| Task | Execution | Passed / planned cases |', '| --- | --- | ---: |']
    for row in rows:
        lines.append(f"| [{row['task_id']}]({row['task_id']}/result.json) | {row['status']} | "
                     f"{sum(c['status'] == 'pass' for c in row['cases'])} / {len(row['cases'])} |")
    lines += ['', '[Metrics](summary.json), [task observations](tasks.json), '
              '[validated fingerprints](validation.json).', '']
    return '\n'.join(lines)


def batch_report(result, folder):
    totals = result['totals']
    lines = ['# CODESYS formal-agent experiment', '',
        'Four conditions completed the 20 course_public tasks each. '
        f"Final compilation passed for {totals['final_compilation']}/80 tasks. Native simulation assessed "
        f"{totals['assessed_cases']}/800 cases, passed {totals['passed_cases']}, and passed all ten cases "
        f"for {totals['passed_tasks']}/80 tasks.", '',
        '## Conditions', '',
        '`codex-st-formal-v1` used Codex CLI 0.166.0 and CODESYS V3.5 SP22 Patch 4. GPT used max reasoning; '
        'DeepSeek used high reasoning. Hidden specifications allowed one bounded clarification round; '
        'visible specifications supplied the public rules. Planner and coder calls had no tools or private '
        'test cases. Each compiled candidate was frozen before local verification and independent functional evaluation.', '',
        'Recovery kept completed planning, coding, compilation and proof checkpoints. Eight task workers shared '
        'two compiler and two native-verifier slots. Each condition started its missing functional suites after '
        'its course tasks finished. Earlier Kimi and non-course artifacts are retained outside the reported scope.', '',
        '## Results', '',
        '| Specification | Model | Initial / final compile, of 20 | Cases passed / assessed / 200 | Tasks passing all cases / 20 |',
        '| --- | --- | ---: | ---: | ---: |']
    for row in result['conditions']:
        g, f = row['generation'], row['functional']
        lines.append(f"| {'Visible' if row['formal_specification_visible'] else 'Hidden, answered'} | {row['model']} | "
            f"{g['first_compile_passes']} / {g['final_compile_passes']} | "
            f"{f['passed_cases']} / {f['assessed_cases']} / 200 | {f['passed_tasks']} / 20 |")
    lines += ['', 'Every condition retained CP-018 as unsupported because the qualified template lacks its required '
        'VARIANT interface. Its ten cases remain unassessed. All 76 compiled candidates completed simulation; '
        'there were no functional infrastructure or test-host compilation failures.', '',
        '## Formal verification', '',
        '| Condition | PROVED | UNKNOWN | ERROR | Website blocked |', '| --- | ---: | ---: | ---: | ---: |']
    for row in result['conditions']:
        counts = row['formal']['outcomes']
        lines.append(f"| {row['id']} | {counts.get('PROVED', 0)} | {counts.get('UNKNOWN', 0)} | "
                     f"{counts.get('ERROR', 0)} | {row['formal']['web_statuses'].get('BLOCKED', 0)} |")
    lines += ['', 'PROVED was recorded for CP-003 under hidden GPT and visible DeepSeek. These outcomes combine '
        'PLCverif native evidence with model-authored reviews of source correspondence, property coverage and '
        'termination. The review arguments are not machine-checked. UNKNOWN and ERROR remain unresolved formal outcomes. '
        'The website preflight encountered a certificate error; no website verification pass is recorded.', '',
        '## Evidence', '',
        '[closeout.json](closeout.json) contains the scope, metrics, input snapshots and audit fingerprints. '
        'The closeout checks every compiled candidate, native trace, verification seal and saved generation projection. '
        'Formal totals exclude historical candidates outside the current task list. Retained token totals omit '
        'interrupted calls replaced during recovery and do not represent total account usage.', '']
    for row in result['conditions']:
        source = Path(row['source'])
        target = Path(os.path.relpath(ROOT / source / 'report.md', folder)).as_posix()
        lines.append(f"- [{row['id']}]({target})")
    lines += ['', '```powershell', 'python -B evaluation/closeout_formal.py --batch ' + relative(folder) + ' --check', '```', '']
    return '\n'.join(lines)


def closeout(folder, check=False):
    batch = read_json(folder / 'manifest.json')
    if batch['agent'] != 'codex-st-formal-v1' or batch['status'] != 'completed':
        raise ValueError('Expected a completed formal-agent batch')
    jobs = scoped_jobs(batch)
    if len(jobs) != 4 or any(len(j['task_ids']) != 20 for j in jobs):
        raise ValueError('Expected four course-public conditions')
    snapshots = audit_snapshots(folder, batch)
    tasks = {t['id']: t for t in read_json(ROOT / 'datasets/course_public/tasks.json')}
    conditions = []
    totals = dict(initial_compilation=0, final_compilation=0, assessed_cases=0, passed_cases=0, passed_tasks=0)
    for job in jobs:
        source, output = ROOT / job['source'], ROOT / job['functional']
        manifest, execution = read_json(source / 'manifest.json'), read_json(output / 'manifest.json')
        if manifest['status'] != 'completed' or manifest['task_ids'] != job['task_ids'] or set(job['task_ids']) != set(tasks):
            raise ValueError('Incomplete condition scope: ' + job['id'])
        if manifest['test_cases_visible'] or manifest['formal_feedback_to_generator']:
            raise ValueError('Unexpected generation disclosure')
        name = 'datasets/course_public/tasks.json'
        if sha256(ROOT / name) != manifest['files'][name]:
            raise ValueError('Course task definitions changed')
        for name, expected in execution['files'].items():
            if sha256(output / 'sources' / name) != expected:
                raise ValueError('Functional source changed: ' + name)
        context = audit(source, check=True)
        if context['status'] != 'pass' or context['checked_tasks'] != 20:
            raise ValueError('Generation context audit failed')
        generated, rows, validation = generation_data(source, manifest, tasks)
        tested, observations, extras = functional_data('codesys', source, output)
        tested['formal_verification'] = 'reported_separately'
        formal = report_data(source)
        if formal['jobs'] != generated['final_compile_passes'] or any(not r['execution_complete'] for r in formal['results']):
            raise ValueError('Incomplete verification attempts')
        for row in observations:
            if row['status'] == 'completed':
                native = read_json(output / row['task_id'] / 'result.json')
                original = read_json(source / row['task_id'] / 'result.json')
                if datetime.fromisoformat(native['started_at']) < datetime.fromisoformat(original['finished_at']):
                    raise ValueError('Private trace preceded its generated candidate')
        save_json(source / 'tasks.json', rows, check)
        save_json(source / 'validation.json', validation, check)
        save_json(source / 'formal-summary.json', formal, check)
        save_text(source / 'report.md', condition_report(job, generated, tested, formal, rows), check)
        for name, value in {'summary.json': tested, 'tasks.json': observations, **extras}.items():
            save_json(output / name, value, check)
        save_text(output / 'report.md', functional_report(tested, observations), check)
        formal_counts = dict(jobs=formal['jobs'], outcomes=formal['outcomes'],
            web_statuses=dict(Counter(r['web']['status'] for r in formal['results'])))
        conditions.append(dict(id=job['id'], model=job['model'], source=job['source'], functional_directory=job['functional'],
            formal_specification_visible=job['formal_specification_visible'], generation=generated, functional=tested,
            formal=formal_counts, context_audit=context,
            validation_sha256=dict(generation=sha256(source / 'validation.json'), functional=sha256(output / 'validation.json'))))
        totals['initial_compilation'] += generated['first_compile_passes']
        totals['final_compilation'] += generated['final_compile_passes']
        for key in ('assessed_cases', 'passed_cases', 'passed_tasks'):
            totals[key] += tested[key]
    result = dict(status='closed_with_unassessed_cases', batch_status=batch['status'], task_ids=batch['execution_policy']['task_ids'],
        totals=totals, conditions=conditions, input_snapshots=snapshots,
        source_files={name: sha256(ROOT / name) for name in ('evaluation/closeout_formal.py', 'evaluation/closeout.py',
            'evaluation/report.py', 'agents/codex-st-formal-v1/experiment.py',
            'agents/codex-st-formal-v1/input_audit.py', 'agents/codex-st-formal-v1/verification.py',
            'agents/codex-st-formal-v1/runner.py')})
    save_json(folder / 'summary.json', summary_data(batch), check)
    save_json(folder / 'closeout.json', result, check)
    save_text(folder / 'report.md', batch_report(result, folder), check)
    print(json.dumps(dict(status=result['status'], totals=totals, context_audits='pass')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    closeout((ROOT / args.batch).resolve(), args.check)
