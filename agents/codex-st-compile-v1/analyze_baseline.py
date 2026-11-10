"""Summarize initial baseline diagnostics without exporting candidate code."""
from collections import Counter
import json
from pathlib import Path
import sys

from context import AGENT, ROOT
sys.path.insert(0, str(ROOT / 'evaluation'))
from run import read_json, sha256


def category(task_id, attempt):
    if task_id == 'CP-018':
        return 'unsupported_variant_interface'
    if attempt['generation']['status'] == 'artifact_error':
        return 'invalid_json'
    messages = '\n'.join(m['text'] for m in attempt.get('compile', {}).get('messages', [])
                         if m['severity'] in ('Error', 'FatalError'))
    if 'DOWNTO' in messages:
        return 'descending_loop_syntax'
    if "instead of 'DIV'" in messages:
        return 'integer_division_syntax'
    if 'No CASE label found' in messages:
        return 'string_case_label'
    if "instead of 'LEN'" in messages:
        return 'shadowed_library_function'
    if any("Unexpected token '" + name + "' found" in messages for name in ('s', 'r', 'limit')):
        return 'reserved_identifier'
    if "';' expected" in messages:
        return 'missing_statement_terminator'
    return 'unclassified'


def main():
    folder = ROOT / 'evaluation/batches/codex-0.166.0-codesys-specification-visibility'
    manifest = read_json(folder / 'manifest.json')
    conditions, failures = [], []
    for job in manifest['jobs']:
        passed = 0
        for task_id in job['task_ids']:
            path = ROOT / job['source'] / task_id / 'result.json'
            record = read_json(path)
            attempt = record['attempts'][0]
            if attempt.get('compile', {}).get('status') == 'pass':
                passed += 1
                continue
            failures.append(dict(condition=job['id'], task_id=task_id, category=category(task_id, attempt),
                                 evidence=path.relative_to(ROOT).as_posix(), evidence_sha256=sha256(path)))
        conditions.append(dict(id=job['id'], first_compile_passes=passed, planned_tasks=len(job['task_ids'])))
    comparison = dict(changed_public_questions=[], changed_visible_contracts=[])
    for collection in ('course_public', 'library_primitives', 'process_control'):
        old = {t['id']: t for t in read_json(folder / 'inputs/datasets' / collection / 'tasks.json')}
        for task in read_json(ROOT / 'datasets' / collection / 'tasks.json'):
            if task['prompt'] != old[task['id']]['prompt']:
                comparison['changed_public_questions'].append(task['id'])
            fields = ('version', 'semantics', 'conventions', 'properties')
            if any(task['formal_specification'][key] != old[task['id']]['formal_specification'][key] for key in fields):
                comparison['changed_visible_contracts'].append(task['id'])
    result = dict(baseline_manifest=folder.relative_to(ROOT).as_posix() + '/manifest.json',
                  baseline_manifest_sha256=sha256(folder / 'manifest.json'), conditions=conditions,
                  categories=dict(sorted(Counter(r['category'] for r in failures).items())),
                  failures=failures, input_comparison=comparison,
                  scope='Initial active attempts only; diagnostic categories informed the context design. No candidate code is included.')
    (AGENT / 'baseline-analysis.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(result['categories'])
    print(comparison)


if __name__ == '__main__':
    main()
