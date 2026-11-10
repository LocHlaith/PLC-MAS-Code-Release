"""Audit TIA compiler evidence, interfaces and recorded tool events."""
from __future__ import annotations
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import ROOT, read_json, sha256, summarize, write_json


def review_interface(task, solution):
    """Reconcile explicit STRING length syntax without changing the artifact."""
    from tia.adapter import screen_interface
    raw = screen_interface(task, solution)
    if raw['status'] != 'violation':
        return {**raw, 'method': 'literal interface screen'}
    def normalize(text):
        return re.sub(r'\bSTRING\s*\(\s*(\d+)\s*\)', r'STRING[\1]', text, flags=re.I)
    normalized_task = {**task, 'interface': [
        {**parameter, 'type': normalize(parameter['type'])} for parameter in task['interface']]}
    normalized_solution = {**solution, 'pous': [
        {**pou, 'declaration': normalize(pou['declaration'])} for pou in solution['pous']]}
    reviewed = screen_interface(normalized_task, normalized_solution)
    return {**reviewed, 'raw_status': raw['status'],
            'method': 'Explicit STRING(n) and STRING[n] length syntax equivalence only',
            'syntax_equivalent': reviewed['status'] == 'pass'}


def host_path_command(command):
    """Flag explicit engineering/runtime host paths, excluding the shell launcher."""
    body = command.split('-Command', 1)[-1]
    return bool(re.search(r'(?:[A-Z]:[\\/]+Program Files(?: \(x86\))?[\\/]+Siemens|'
                          r'[A-Z]:[\\/]+Users[\\/]+[^\\/\s"]+[\\/]+AppData[\\/]+Local[\\/]+PLC-MAS)', body, re.I))


def same_json(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, float):
        return math.isclose(left, right, rel_tol=0, abs_tol=1e-9)
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same_json(left[key], right[key]) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(same_json(a, b) for a, b in zip(left, right))
    return left == right


def audit(folder):
    manifest = read_json(folder / 'manifest.json')
    if manifest['status'] == 'running':
        raise ValueError('Run has not reached a final state')
    tasks = {task['id']: task for collection in manifest['config']['collections']
             for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')}
    records, index, evidence, interface_reviews, context_events = [], [], {}, {}, []
    for name in manifest['task_ids']:
        path = folder / name / 'result.json'
        if not path.exists():
            index.append({'task_id': name, 'status': 'pending'})
            continue
        record = read_json(path)
        assert record['task_id'] == name
        assert record['evaluation_prompt_sha256'] == tasks[name]['evaluation_prompt_sha256']
        assert record['prompt_sha256'] == tasks[name]['prompt_sha256']
        assert record['difficulty'] == tasks[name]['difficulty']
        assert 1 <= len(record['attempts']) <= manifest['config']['max_repairs'] + 1
        assert [a['attempt'] for a in record['attempts']] == list(range(len(record['attempts'])))
        if record['status'] == 'compiled':
            assert any(a.get('compile', {}).get('status') == 'pass' and
                       a['generation']['status'] == 'pass' for a in record['attempts'])
        for attempt in record['attempts']:
            attempt_dir = folder / name / ('attempt-%02d' % attempt['attempt'])
            events = attempt_dir / 'events.jsonl'
            if events.exists():
                for line_number, line in enumerate(events.read_text(encoding='utf-8').split('\n'), 1):
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    item = event.get('item', {})
                    if event.get('type') == 'item.completed' and item.get('type') == 'command_execution' and host_path_command(item.get('command', '')):
                        context_events.append({'task_id': name, 'attempt': attempt['attempt'],
                            'events': events.relative_to(ROOT).as_posix(), 'line': line_number,
                            'status': item.get('status'), 'exit_code': item.get('exit_code'),
                            'output_characters': len(item.get('aggregated_output', '')),
                            'command': item.get('command')})
            generation = attempt['generation']
            if generation['status'] != 'pass':
                continue
            artifact = attempt_dir / 'solution.json'
            digest = sha256(artifact)
            assert digest == generation['solution_sha256']
            compiled = attempt.get('compile')
            if compiled is not None:
                assert digest == compiled['solution_sha256']
                if compiled['status'] == 'pass':
                    assert compiled['error_count'] == 0
                    project = attempt_dir / 'tia/project' / Path(compiled['project']).name
                    assert project.is_file()
                    assert sha256(attempt_dir / 'tia/candidate.scl') == compiled['source_sha256']
                evidence[artifact.relative_to(ROOT).as_posix()] = digest
                diagnostic = attempt_dir / 'tia/result.json'
                evidence[diagnostic.relative_to(ROOT).as_posix()] = sha256(diagnostic)
        records.append(record)
        last_artifact = folder / name / ('attempt-%02d' % record['attempts'][-1]['attempt']) / 'solution.json'
        review = review_interface(tasks[name], read_json(last_artifact)) if last_artifact.exists() else record.get('interface_screen', {'status': 'not_assessed'})
        interface_reviews[name] = review
        index.append({'task_id': name, 'collection': record['collection'], 'status': record['status'],
                      'attempts': len(record['attempts']), 'interface_screen': record.get('interface_screen'),
                      'interface_review': review,
                      'result': path.relative_to(ROOT).as_posix()})
    summary = summarize(records, len(manifest['task_ids']))
    summary['run_status'] = manifest['status']
    summary['raw_interface_violations'] = [r['task_id'] for r in records if r.get('interface_screen', {}).get('status') == 'violation']
    summary['interface_violations'] = [name for name, review in interface_reviews.items() if review['status'] == 'violation']
    summary['interface_syntax_equivalences'] = [name for name, review in interface_reviews.items() if review.get('syntax_equivalent')]
    summary['interfaces_unassessed'] = [name for name, review in interface_reviews.items() if review['status'] == 'not_assessed']
    summary['host_path_tool_tasks'] = sorted({event['task_id'] for event in context_events})
    summary['by_collection'] = {collection: summarize([r for r in records if r['collection'] == collection],
        sum(tasks[name]['collection'] == collection for name in manifest['task_ids']))
        for collection in manifest['config']['collections']
        if any(tasks[name]['collection'] == collection for name in manifest['task_ids'])}
    summary['by_difficulty'] = {level: summarize([r for r in records if r['difficulty'] == level],
        sum(tasks[name]['difficulty'] == level for name in manifest['task_ids']))
        for level in ('easy', 'medium', 'hard')
        if any(tasks[name]['difficulty'] == level for name in manifest['task_ids'])}
    context_audit = {'scope': 'Explicit host paths in completed shell events', 'events': context_events}
    return summary, index, evidence, context_audit
