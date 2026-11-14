"""Verify the compact package and independently reconcile its task evidence."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / (
    'Tianyu Zhang et al. PLC-MAS Agent-Guided Generation of PLC Programs, '
    'Cross-Platform Testing, and Source-Level Verification.pdf'
)


def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf8'))


def main():
    manifest = read('evaluation/package-manifest.json')
    for name, entry in manifest['files'].items():
        p = ROOT / name
        assert p.is_file(), name
        assert hashlib.sha256(p.read_bytes()).hexdigest() == entry['sha256'], name
    data = read('evaluation/analysis/data/results.json')
    index = read('evaluation/evidence/index.json')
    assert len(data['conditions']) == 40
    assert len(data['tasks']) == len(index) == 1880
    lookup = {(r['condition_id'], r['task_id']): r for r in data['tasks']}
    assert len(lookup) == 1880
    solutions = 0
    for item in index:
        row = lookup[item['condition_id'], item['task_id']]
        assert row['passed_cases'] + row['failed_cases'] + row['unassessed_cases'] == 10
        g = read(item['generation'])
        assert g['task_id'] == row['task_id'] and g['status'] == row['generation_status']
        if item.get('solution'):
            raw = (ROOT / item['solution']).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == row['candidate_sha256']
            solutions += 1
        if item.get('functional'):
            f = read(item['functional'])
            assert f['task_id'] == row['task_id']
            cases = f.get('cases', [])
            passed = sum(c['status'] == 'pass' for c in cases)
            failed = sum(c['status'] == 'fail' for c in cases)
            assert (passed, failed) == (row['passed_cases'], row['failed_cases']), item['functional']
    for c in data['conditions']:
        rows = [r for r in data['tasks'] if r['condition_id'] == c['condition_id']]
        assert len(rows) == c['planned_tasks']
        for key in ['initial_pass', 'final_pass', 'task_pass', 'passed_cases', 'failed_cases', 'unassessed_cases']:
            assert sum(r[key] for r in rows) == c[key], (c['condition_id'], key)
    print(json.dumps(dict(verified_files=len(manifest['files']), conditions=40,
                         task_records=1880, planned_cases=18800, candidates=solutions,
                         report_sha256=hashlib.sha256(REPORT.read_bytes()).hexdigest()), indent=2))


if __name__ == '__main__':
    main()
