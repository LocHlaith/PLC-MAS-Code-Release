"""Validate and report the completed CODESYS clarification comparison."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import sys

from closeout import relative, save_json, snapshot_inputs
from report import functional_data, render as render_functional, selected_candidate
from run import ROOT, read_json, sha256

sys.path.insert(0, str(ROOT / 'agents/codex-st-intent-v1'))
from audit import audit
from runner import summarize


def save_text(path, content, check):
    if check:
        if path.read_text(encoding='utf-8') != content:
            raise ValueError('Stale report: ' + relative(path))
    else:
        path.write_text(content, encoding='utf-8', newline='\n')


def link(path, folder):
    return Path(os.path.relpath(path, folder)).as_posix()


def generation_data(folder, snapshots):
    manifest = read_json(folder / 'manifest.json')
    tasks = {t['id']: t for c in manifest['config']['collections']
             for t in read_json(snapshots[('datasets/' + c + '/tasks.json', manifest['files']['datasets/' + c + '/tasks.json'])])}
    records, rows, evidence = [], [], {}
    for task_id in manifest['task_ids']:
        path = folder / task_id / 'result.json'
        record, task = read_json(path), tasks[task_id]
        if record['task_id'] != task_id or any(record[key] != task[key] for key in
                ('collection', 'difficulty', 'prompt_sha256', 'evaluation_prompt_sha256')):
            raise ValueError('Task identity differs: ' + task_id)
        if [t['id'] for t in record['tests']] != [t['id'] for t in task['formal_specification']['test_cases']]:
            raise ValueError('Test inventory differs: ' + task_id)
        attempts = record['attempts']
        candidate = selected_candidate(folder, record)
        for attempt in attempts:
            directory = folder / task_id / ('attempt-%02d' % attempt['attempt'])
            if 'compile' in attempt:
                native, solution = directory / 'codesys/result.json', directory / 'solution.json'
                if read_json(native) != attempt['compile'] or sha256(solution) != attempt['compile']['solution_sha256']:
                    raise ValueError('Native candidate binding differs: ' + task_id)
                if attempt['compile']['status'] == 'pass' and attempt['compile']['error_count'] != 0:
                    raise ValueError('Successful compilation contains errors: ' + task_id)
        rows.append(dict(task_id=task_id, collection=record['collection'], difficulty=record['difficulty'],
                         status=record['status'], initial_compile_pass=bool(attempts and attempts[0].get('compile', {}).get('status') == 'pass'),
                         generation_attempts=len(attempts), repair_attempts=max(0, len(attempts)-1),
                         planning_status=record.get('planning', {}).get('status'),
                         questions=len(record.get('clarification', {}).get('routing', [])),
                         answers=record.get('clarification', {}).get('answered', 0),
                         candidate=relative(candidate) if candidate else None,
                         solution_sha256=sha256(candidate) if candidate else None, evidence=relative(path)))
        records.append(record)
        for file in sorted(path.parent.rglob('*')):
            if file.is_file() and file.suffix in ('.json', '.jsonl', '.md', '.txt', '.py', '.log'):
                evidence[relative(file)] = sha256(file)
    summary = summarize(records, len(manifest['task_ids']))
    if summary != read_json(folder / 'summary.json'):
        raise ValueError('Generation summary differs from task records')
    return summary, rows, dict(status='pass', task_count=len(rows), evidence_hashes=evidence)


def generation_report(job, summary, rows, folder):
    config = read_json(folder / 'manifest.json')['config']
    lines = ['# CODESYS clarification generation', '',
             f"`{job['model']}` with {config['reasoning_effort']} reasoning; clarification condition: `{job['clarification_policy']}`. "
             'Formal specifications and tests were hidden. Each compatible task used one pre-answer plan and up to three code submissions. '
             'The answered condition reused its paired plan and made fresh code calls.', '',
             '| Measure | Result |', '| --- | ---: |']
    for label, key in [('Recorded tasks', 'completed_tasks'), ('Initial compilation passes', 'first_compile_passes'),
                       ('Final compilation passes', 'final_compile_passes'), ('Repairs', 'repair_attempts'),
                       ('Unsupported tasks', 'unsupported_platform'), ('Valid plans', 'valid_plans'),
                       ('Invalid plans', 'invalid_plans'), ('Reused plans', 'reused_plans'),
                       ('Questions', 'clarification_questions'), ('Delivered answers', 'clarification_answers'),
                       ('Unmatched answers', 'clarification_unmatched'), ('Delivered answer characters', 'clarification_answer_characters'),
                       ('Retained fresh model invocations', 'model_invocations')]:
        lines.append(f"| {label} | {summary[key]} |")
    lines += ['', 'Compilation rates retain all 50 planned tasks. CP-018 stopped before generation because its required VARIANT '
              'interface is unavailable in the pinned template. An invalid plan uses the inherited compiler context. '
              'The [summary](summary.json) separates allocated and executed token usage; these totals cover retained records, '
              'including shared planning, and omit interrupted calls replaced during recovery.', '',
              '[Task records](tasks.json), [context audit](context-audit.json) and [validation hashes](validation.json) '
              'bind prompts, model output and native compiler evidence. '
              f"[Functional results]({link(ROOT / job['functional'] / 'report.md', folder)}) assess the saved candidates.", '',
              '| Task | Outcome | Initial compilation | Repairs | Questions / answers |',
              '| --- | --- | --- | ---: | ---: |']
    for row in rows:
        lines.append(f"| [{row['task_id']}]({row['task_id']}/result.json) | {row['status']} | "
                     f"{'pass' if row['initial_compile_pass'] else 'no pass'} | {row['repair_attempts']} | {row['questions']} / {row['answers']} |")
    return '\n'.join(lines) + '\n'


def functional_report(job, folder, data, batch_folder, check):
    summary, rows, extras = data
    for name, value in {'summary.json': summary, 'tasks.json': rows, **extras}.items():
        save_json(folder / name, value, check)
    config = read_json(ROOT / job['source'] / 'manifest.json')['config']
    condition = (f"`codex-st-intent-v1` with Codex CLI 0.166.0, `{job['model']}`, {config['reasoning_effort']} reasoning. "
                 f"Clarification: `{job['clarification_policy']}`; formal specifications and acceptance cases: hidden.")
    command = 'py -3 -B evaluation/closeout_intent.py --batch ' + relative(batch_folder) + ' --check'
    content = render_functional('codesys', 'functional', summary, rows,
                                link(ROOT / job['source'] / 'report.md', folder), condition, command)
    save_text(folder / 'report.md', content, check)


def render(result, folder):
    totals = result['totals']
    lines = ['# CODESYS clarification experiment', '',
             f"All six conditions completed 50 task records each. Initial compilation passed for {totals['initial_compilation']}/300 "
             f"tasks and final compilation for {totals['final_compilation']}/300. Native simulation assessed "
             f"{totals['assessed_cases']:,}/3,000 cases, with {totals['passed_cases']:,} case passes and "
             f"{totals['passed_tasks']}/300 tasks passing all ten cases.", '',
             '## Conditions', '',
             '`codex-st-intent-v1` used Codex CLI 0.166.0 and CODESYS V3.5 SP22 Patch 4 (3.5.22.40). '
             'GPT and Kimi used max reasoning; DeepSeek used high reasoning. Each compatible task received a public-question '
             'behavior plan, zero to three clarification questions and at most three code submissions with native compiler feedback. '
             'Formal specifications and acceptance cases were hidden. Answers selectively disclosed frozen natural-language contract clauses.', '',
             'Each answered condition reused the exact pre-answer planner evidence from its matching no-answer condition and made fresh coder calls. '
             'Functional evaluation used the current contract profile and a 10 ms simulation host. Recovery retained existing traces when '
             'the candidate hash matched and tested newly completed candidates. Every retained trace started after its own task finished '
             'generation; tests and generation of other tasks could overlap. The context audit checks '
             'that private tests and other candidates were absent from generation inputs.', '',
             '## Results', '',
             '| Clarification | Model | Initial / final compilation, of 50 | Repairs | Passed / assessed / planned cases | Case pass rate | Passed / planned tasks | Task pass rate |',
             '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for row in result['conditions']:
        g, f = row['generation'], row['functional']
        lines.append(f"| {row['clarification_policy']} | {row['model']} | {g['first_compile_passes']} / {g['final_compile_passes']} | "
                     f"{g['repair_attempts']} | {f['passed_cases']} / {f['assessed_cases']} / 500 | {f['case_pass_rate']:.2%} | "
                     f"{f['passed_tasks']} / 50 | {f['task_pass_rate']:.2%} |")
    lines += ['', 'Rates use all 50 planned tasks and 500 planned cases per condition. CP-018 accounts for the ten unassessed cases '
              'in each condition: the qualified platform does not implement its required VARIANT interface. '
              'All 294 compiled candidates completed native simulation without infrastructure or test-host compilation errors.', '',
              '## Clarification', '',
              '| Model | Valid / invalid plans, of 49 | Questions | Delivered / unmatched answers | Answer characters | Case-pass change | Task-pass change |',
              '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for row in result['pairs']:
        lines.append(f"| {row['model']} | {row['valid_plans']} / {row['invalid_plans']} | {row['questions']} | "
                     f"{row['answers']} / {row['unmatched']} | {row['answer_characters']} | {row['case_pass_change']:+d} / 500 | {row['task_pass_change']:+d} / 50 |")
    lines += ['', 'The answered conditions recorded 6 more case passes for GPT, 13 more for Kimi and 11 fewer for DeepSeek. '
              'The answered conditions delivered 36 clauses for 140 shared questions; unmatched questions received an unavailable notice. '
              'Invalid plans were reused with the same fallback. These are single paired runs. Fresh coder calls can change behavior even '
              'when no clause is delivered, so the aggregate differences do not isolate the effect of individual answers. '
              'Lexical routing establishes reproducibility; semantic relevance and use of each answer still require review.', '',
              '## Audit and measurement', '',
              f"All six context audits passed. They reconstructed the retained planner and coder prompts, checked answer routing and "
              f"artifact identity, and found no forbidden tool events. The retained records contain {result['context_audit']['fresh_invocations']} "
              f"fresh invocations with {result['context_audit']['unique_conversations']} distinct conversation identifiers, plus "
              f"{result['context_audit']['reused_plans']} copied plans. Native result and candidate hashes passed all six functional checks.", '',
              'Execution recovery replaced interrupted task directories in place. Token and elapsed-time totals describe the retained '
              'invocations and are not complete run costs. The paired conditions allocate the shared planner to both arms; executed usage '
              'counts only newly invoked retained calls.', '',
              'LP-003 fails T07/T08 in every condition because scientific-notation expectations select exact equality in the existing evaluator. '
              'The twelve failures remain in the reported scores; see the '
              '[measurement notes](../../analysis/intent-design-20261107/report.md#measurement-issues). '
              'Closeout did not change candidates, test inputs or scores. Formal verification was not run for these candidates.', '',
              '## Evidence', '',
              'The [closeout record](closeout.json), [context audit](context-audit.json), [input index](inputs/manifest.json) '
              'and [batch manifest](manifest.json) retain coverage and checked fingerprints. Each condition provides generation '
              'and functional reports with task-level evidence.', '']
    for row in result['conditions']:
        lines.append(f"- {row['id']}: [generation]({link(ROOT / row['source'] / 'report.md', folder)}), "
                     f"[functional]({link(ROOT / row['output'] / 'report.md', folder)})")
    lines += ['', '```powershell', 'py -3 -B evaluation/closeout_intent.py --batch ' + relative(folder) + ' --check', '```', '']
    return '\n'.join(lines)


def closeout(folder, check=False):
    batch = read_json(folder / 'manifest.json')
    if batch['agent'] != 'codex-st-intent-v1' or batch['status'] != 'completed' or len(batch['jobs']) != 6:
        raise ValueError('Expected a completed six-condition clarification batch')
    for entry in batch['snapshots']:
        if sha256(ROOT / entry['snapshot']) != entry['sha256']:
            raise ValueError('Batch snapshot changed: ' + entry['original'])
    for entry in batch['qualifications'].values():
        if sha256(ROOT / entry['path']) != entry['sha256'] or read_json(ROOT / entry['path'])['status'] != 'pass':
            raise ValueError('Native qualification changed')
    snapshots = snapshot_inputs(folder, batch['jobs'], check)
    conditions, audits, identifiers, reused, rows_by_id, unassessed = [], [], [], [], {}, []
    totals = dict(initial_compilation=0, final_compilation=0, assessed_cases=0, passed_cases=0, passed_tasks=0)
    for job in batch['jobs']:
        if any(stage['status'] != 'completed' for stage in job['stages'].values()):
            raise ValueError('Incomplete condition stage: ' + job['id'])
        output, functional = ROOT / job['source'], ROOT / job['functional']
        manifest, execution = read_json(output / 'manifest.json'), read_json(functional / 'manifest.json')
        if manifest['status'] != 'completed' or execution['status'] != 'completed':
            raise ValueError('Incomplete condition: ' + job['id'])
        if manifest['formal_specification_visible'] or manifest['test_cases_visible']:
            raise ValueError('Visibility differs from hidden conditions')
        if manifest.get('planning_source') != job['planning_source'] or manifest['task_ids'] != job['task_ids']:
            raise ValueError('Pair or task inventory differs')
        for task_id in manifest['task_ids']:
            native = read_json(functional / task_id / 'result.json')
            generated_task = read_json(output / task_id / 'result.json')
            if native['status'] == 'completed' and datetime.fromisoformat(native['started_at']) < datetime.fromisoformat(generated_task['finished_at']):
                raise ValueError('Private trace preceded its candidate task: ' + task_id)
        for name, digest in execution['files'].items():
            if sha256(functional / 'sources' / name) != digest:
                raise ValueError('Functional source snapshot changed: ' + name)
        recorded_audit = read_json(output / 'context-audit.json')
        current_audit = audit(output)
        if current_audit['status'] != 'pass' or current_audit != recorded_audit:
            raise ValueError('Context audit failed or changed: ' + job['id'])
        identifiers += current_audit['conversation_ids']
        reused += current_audit['reused_planner_conversation_ids']
        audits.append(dict(id=job['id'], **current_audit))
        generated, rows, validation = generation_data(output, snapshots)
        tested = functional_data('codesys', output, functional)
        if generated['completed_tasks'] != 50 or tested[0]['planned_cases'] != 500:
            raise ValueError('Unexpected condition coverage')
        save_json(output / 'tasks.json', rows, check)
        save_json(output / 'validation.json', validation, check)
        save_text(output / 'report.md', generation_report(job, generated, rows, output), check)
        functional_report(job, functional, tested, folder, check)
        rows_by_id[job['id']] = tested[1]
        for row in tested[1]:
            if row['status'] != 'completed':
                unassessed.append(dict(condition=job['id'], task_id=row['task_id'], status=row['status'], evidence=row['evidence']))
        conditions.append(dict(id=job['id'], model=job['model'], clarification_policy=job['clarification_policy'],
                               generation=generated, functional=tested[0], source=job['source'], output=job['functional']))
        totals['initial_compilation'] += generated['first_compile_passes']
        totals['final_compilation'] += generated['final_compile_passes']
        for key in ('assessed_cases', 'passed_cases', 'passed_tasks'):
            totals[key] += tested[0][key]
    duplicates = [key for key, count in Counter(identifiers).items() if count > 1]
    if duplicates or any(identifier not in identifiers for identifier in reused):
        raise ValueError('Fresh conversation reuse or unknown copied planner')
    pairs = []
    for no_answer in conditions[:3]:
        answered = next(row for row in conditions if row['model'] == no_answer['model'] and row['clarification_policy'] == 'answered')
        g = answered['generation']
        changes = []
        original = {r['task_id']: r for r in rows_by_id[no_answer['id']]}
        for row in rows_by_id[answered['id']]:
            before = original[row['task_id']]
            difference = sum(c['status'] == 'pass' for c in row['cases']) - sum(c['status'] == 'pass' for c in before['cases'])
            if difference:
                changes.append(dict(task_id=row['task_id'], case_pass_change=difference))
        pairs.append(dict(model=no_answer['model'], valid_plans=g['valid_plans'], invalid_plans=g['invalid_plans'],
                          questions=g['clarification_questions'], answers=g['clarification_answers'], unmatched=g['clarification_unmatched'],
                          answer_characters=g['clarification_answer_characters'],
                          case_pass_change=answered['functional']['passed_cases'] - no_answer['functional']['passed_cases'],
                          task_pass_change=answered['functional']['passed_tasks'] - no_answer['functional']['passed_tasks'],
                          changed_tasks=changes))
    context = dict(status='pass', fresh_invocations=sum(a['invocations'] for a in audits),
                   unique_conversations=len(set(identifiers)), reused_plans=len(reused), duplicate_conversations=duplicates)
    save_json(folder / 'context-audit.json', dict(**context, conditions=audits), check)
    result = dict(status='closed_with_unassessed_cases' if unassessed else 'closed', batch_status=batch['status'],
                  totals=totals, conditions=conditions, pairs=pairs, unassessed=unassessed, context_audit=context,
                  functional_traces_after_own_task_generation=True, formal_verification='not_run',
                  source_files={name: sha256(ROOT / name) for name in
                                ('evaluation/closeout_intent.py', 'evaluation/closeout.py', 'evaluation/report.py',
                                 'agents/codex-st-intent-v1/audit.py', 'agents/codex-st-intent-v1/runner.py')})
    save_json(folder / 'closeout.json', result, check)
    save_text(folder / 'report.md', render(result, folder), check)
    print(json.dumps(dict(status=result['status'], totals=totals, audit=context['status'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    closeout((ROOT / args.batch).resolve(), args.check)
