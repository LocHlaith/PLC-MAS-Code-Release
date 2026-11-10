"""Replace interrupted task outputs and finish generation before private testing."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
import time

from common import AGENT, AGENT_ID, ROOT, baseline as base, load_module
import experiment
import parallel
import runner

TERMINAL = {'compiled', 'failed', 'unsupported_platform', 'context_violation'}


def checked_path(path, parent):
    parent = Path(parent).resolve()
    path = Path(path)
    resolved = path.resolve()
    if resolved == parent or not resolved.is_relative_to(parent) or path.is_symlink():
        raise ValueError('Path must stay inside its expected parent: ' + str(path))
    return resolved


def remove(path, parent):
    target = checked_path(path, parent)
    if target.is_dir():
        # Do not follow a junction or symlink nested inside a result directory.
        for child in target.rglob('*'):
            checked_path(child, target)
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


def pending(job):
    source = ROOT / job['source']
    selected = []
    for task_id in job['task_ids']:
        path = source / task_id / 'result.json'
        if not path.exists():
            selected.append(task_id)
            continue
        record = base.read_json(path)
        if record['task_id'] != task_id:
            raise ValueError('Task record identity differs: ' + task_id)
        if record['status'] == 'infrastructure_error':
            selected.append(task_id)
        elif record['status'] not in TERMINAL:
            raise ValueError('Unrecognized terminal status: ' + record['status'])
    return selected


def ready(job):
    path = ROOT / job['source'] / 'manifest.json'
    return path.exists() and base.read_json(path)['status'] == 'completed' and not pending(job)


def verify_run(job, allow_source=None):
    path = ROOT / job['source'] / 'manifest.json'
    if not path.exists():
        return
    manifest = base.read_json(path)
    if parallel.process_alive(manifest.get('pid')):
        raise RuntimeError('Generation is still active: ' + job['id'])
    if manifest['config'] != base.read_json(ROOT / job['config']) or manifest['task_ids'] != job['task_ids']:
        raise ValueError('Condition inputs differ: ' + job['id'])
    for name, expected in manifest['files'].items():
        # Paired evidence is rebound only after unchanged retained plans are checked.
        if allow_source and (ROOT / name).resolve().is_relative_to(allow_source.resolve()):
            continue
        if base.sha256(ROOT / name) != expected:
            raise ValueError('Frozen run input changed: ' + name)


def reset_aggregate(output):
    for name in ('context-audit.json', 'tasks.json', 'validation.json', 'report.md'):
        remove(output / name, output)


def prepare_job(folder, batch, job, selected):
    """Overwrite only interrupted tasks, preserving completed results byte for byte."""
    source = checked_path(ROOT / job['source'], ROOT / 'evaluation/results' / AGENT_ID)
    functional = checked_path(ROOT / job['functional'], ROOT / 'evaluation/results' / AGENT_ID)
    if selected != pending(job):
        raise ValueError('Recovery selection changed before preparation')
    pair_source = ROOT / job['planning_source'] if job['planning_source'] else None
    verify_run(job, pair_source)
    # Replacing a planner requires replacing that same task in its answered partner.
    partner = next((j for j in batch['jobs'] if j['planning_source'] == job['source']), None)
    targets = [(job, source, functional)]
    if partner:
        partner_source = checked_path(ROOT / partner['source'], ROOT / 'evaluation/results' / AGENT_ID)
        partner_functional = checked_path(ROOT / partner['functional'], ROOT / 'evaluation/results' / AGENT_ID)
        verify_run(partner, source)
        targets.append((partner, partner_source, partner_functional))
    for _, output, tests in targets:
        for task_id in selected:
            for parent in (output, tests):
                checked_path(parent / task_id, parent)
    for affected, output, tests in targets:
        for task_id in selected:
            remove(output / task_id, output)
            remove(tests / task_id, tests)
        if output.exists():
            reset_aggregate(output)
            records = [base.read_json(output / task_id / 'result.json') for task_id in affected['task_ids']
                       if (output / task_id / 'result.json').exists()]
            base.write_json(output / 'summary.json', runner.summarize(records, len(affected['task_ids'])))
            path = output / 'manifest.json'
            if path.exists():
                metadata = base.read_json(path)
                metadata.update(status='prepared')
                metadata.pop('error', None)
                metadata.pop('finished_at', None)
                base.write_json(path, metadata)
        if tests.exists():
            reset_aggregate(tests)
            rows = [dict(task_id=task_id, **{k: base.read_json(tests / task_id / 'result.json')[k]
                                           for k in ('status', 'cases')}) for task_id in affected['task_ids']
                    if (tests / task_id / 'result.json').exists()]
            base.write_json(tests / 'summary.json', dict(tasks=rows))
            path = tests / 'manifest.json'
            if path.exists():
                metadata = base.read_json(path)
                metadata.update(status='pending')
                metadata.pop('finished_at', None)
                base.write_json(path, metadata)
        affected['stages'] = {}
        remove(folder / 'logs' / affected['id'], folder)
    base.write_json(folder / 'manifest.json', batch)
    experiment.summarize(folder, batch)


def bind_pair(job):
    if not job['planning_source']:
        return
    output, source = ROOT / job['source'], ROOT / job['planning_source']
    path = output / 'manifest.json'
    if not path.exists():
        return
    manifest = base.read_json(path)
    for task_id in job['task_ids']:
        record_path = output / task_id / 'result.json'
        if not record_path.exists():
            continue
        record = base.read_json(record_path)
        planning = record.get('planning')
        if not planning:
            if record['status'] != 'unsupported_platform':
                raise ValueError('Retained paired task lacks planning: ' + task_id)
            continue
        for name, expected in planning['reused_files'].items():
            if base.sha256(source / task_id / 'planning' / name) != expected:
                raise ValueError('Retained paired planner changed: ' + task_id)
    manifest['files'] = {name: digest for name, digest in manifest['files'].items()
                         if not (ROOT / name).resolve().is_relative_to(source.resolve())}
    paths = [source / 'manifest.json'] + [p for p in source.glob('*/planning/*') if p.is_file()]
    manifest['files'].update({p.relative_to(ROOT).as_posix(): base.sha256(p) for p in paths})
    base.write_json(path, manifest)


def generation_round(folder, batch, args):
    for job in batch['jobs']:
        if ready(job):
            continue
        if job['planning_source']:
            origin = next(j for j in batch['jobs'] if j['source'] == job['planning_source'])
            if not ready(origin):
                continue
        experiment.verify_inputs(batch)
        selected = pending(job)
        if selected:
            prepare_job(folder, batch, job, selected)
        bind_pair(job)
        arguments = [sys.executable, '-B', str(AGENT / 'parallel.py'), '--config', job['config'],
                     '--run-id', job['run_id'], '--workers', str(args.workers),
                     '--compiler-workers', str(args.compiler_workers)]
        if (ROOT / job['source'] / 'manifest.json').exists():
            arguments.append('--continue')
        if job['planning_source']:
            arguments += ['--planning-source', job['planning_source']]
        config = base.read_json(ROOT / job['config'])
        timeout = len(job['task_ids']) * (4 * config['generation_timeout_seconds'] +
                                         3 * config['compiler_timeout_seconds']) + 600
        stage = experiment.run_stage(folder, job, 'generation', arguments, timeout)
        experiment.close_stopped_run(job, stage)
        job['stages']['generation'] = stage
        base.write_json(folder / 'manifest.json', batch)
        experiment.summarize(folder, batch)


def functional_job(job):
    """Keep matching completed traces and run the existing evaluator for missing ones."""
    if not ready(job):
        raise ValueError('Complete generation before functional evaluation')
    evaluator = load_module('intent_recovery_functional', ROOT / 'evaluation/functional.py')
    from functional_cases import cases_for
    from layout import artifact_dir
    source, output = ROOT / job['source'], ROOT / job['functional']
    manifest = base.read_json(source / 'manifest.json')
    output.mkdir(parents=True, exist_ok=True)
    names = ('evaluation/functional.py', 'evaluation/functional_cases.py',
             'datasets/curation/additional_cases.py', 'evaluation/codesys/execute_tests.py')
    files = {name: base.sha256(ROOT / name) for name in names}
    path = output / 'manifest.json'
    previous = base.read_json(path) if path.exists() else None
    if previous and (previous['files'] != files or previous['contract_profile'] != 'current'):
        raise ValueError('Saved functional inputs differ')
    metadata = dict(started_at=previous['started_at'] if previous else base.now(), status='running', role='evaluation',
                    source_run=job['source'], generation_manifest_sha256=base.sha256(source / 'manifest.json'),
                    generation_status='completed', contract_profile='current',
                    numeric_errata=[e for task_id, e in [('CP-008', 'E001'), ('CP-009', 'E002')] if task_id in job['task_ids']],
                    task_ids=job['task_ids'], files=files)
    for name in files:
        target = output / 'sources' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    base.write_json(path, metadata)
    rows, errors = [], False
    for task_id in job['task_ids']:
        record = base.read_json(source / task_id / 'result.json')
        successful = [a for a in record['attempts'] if a.get('compile', {}).get('status') == 'pass']
        solution = artifact_dir(source / task_id, successful[-1]) / 'solution.json' if successful else None
        result_path = output / task_id / 'result.json'
        saved = base.read_json(result_path) if result_path.exists() else None
        case_ids = [t['id'] for t in record['tests']]
        keep = saved and [c['id'] for c in saved['cases']] == case_ids and (
            (solution is None and saved['status'] == 'no_compiled_candidate') or
            (solution is not None and saved.get('solution_sha256') == base.sha256(solution) and
             saved['status'] not in ('infrastructure_error', 'no_compiled_candidate')))
        if keep:
            observed = saved
        else:
            remove(output / task_id, output)
            if solution is None:
                observed = dict(status='no_compiled_candidate', cases=[dict(id=case, status='not_assessed') for case in case_ids])
                base.write_json(result_path, observed)
            else:
                cases = cases_for(task_id, base.read_json(solution), include_errata=True)
                if [c.id for c in cases] != case_ids:
                    raise ValueError('Test case IDs differ: ' + task_id)
                try:
                    observed = evaluator.execute_suite(solution, output / task_id, manifest['config'], cases, include_errata=True)
                except Exception as error:
                    observed = dict(status='infrastructure_error', error=str(error), solution_sha256=base.sha256(solution),
                                    cases=[dict(id=case, status='not_assessed') for case in case_ids])
                    base.write_json(result_path, observed)
        rows.append(dict(task_id=task_id, status=observed['status'], cases=observed['cases']))
        errors = errors or observed['status'] == 'infrastructure_error'
        base.write_json(output / 'summary.json', dict(tasks=rows))
        print(task_id + ': ' + observed['status'], flush=True)
    metadata.update(status='failed' if errors else 'completed', finished_at=base.now())
    base.write_json(path, metadata)
    if errors:
        raise RuntimeError('Functional execution has unfinished tasks')


def all_ready(batch):
    return all(ready(job) for job in batch['jobs'])


def finish_functional(folder, batch):
    if not all_ready(batch):
        raise ValueError('All six generation conditions must be complete before testing')
    for job in batch['jobs']:
        stage = job['stages'].get('functional', {})
        path = ROOT / job['functional'] / 'manifest.json'
        if stage.get('status') == 'completed' and path.exists():
            metadata = base.read_json(path)
            if (metadata['status'] == 'completed' and metadata['generation_manifest_sha256'] ==
                    base.sha256(ROOT / job['source'] / 'manifest.json')):
                continue
        arguments = [sys.executable, '-B', str(Path(__file__).resolve()), '--functional-job', job['id'], '--batch', str(folder)]
        job['stages']['functional'] = experiment.run_stage(folder, job, 'functional', arguments, len(job['task_ids']) * 600 + 600)
        base.write_json(folder / 'manifest.json', batch)
        experiment.summarize(folder, batch)
    return all(job['stages'].get('functional', {}).get('status') == 'completed' for job in batch['jobs'])


def run(args):
    folder = checked_path(ROOT / args.batch, ROOT / 'evaluation/batches')
    with experiment.worker_lock(folder):
        batch = base.read_json(folder / 'manifest.json')
        if batch['agent'] != AGENT_ID or batch['platform'] != 'codesys':
            raise ValueError('Select a CODESYS intent batch')
        if parallel.process_alive(batch.get('pid')):
            raise RuntimeError('The previous batch is active')
        experiment.verify_inputs(batch)
        for job in batch['jobs']:
            verify_run(job)
        parallel.register_sources(folder, batch)
        start = AGENT / 'start_recovery.ps1'
        name = start.relative_to(ROOT).as_posix()
        target = folder / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(start, target)
        batch['files'][name] = base.sha256(start)
        if not any(item['original'] == name for item in batch['snapshots']):
            batch['snapshots'].append(dict(original=name, sha256=batch['files'][name], snapshot=target.relative_to(ROOT).as_posix()))
        batch.update(status='running', pid=os.getpid(), generation_entrypoint=(AGENT / 'parallel.py').relative_to(ROOT).as_posix())
        batch.pop('error', None)
        batch.pop('finished_at', None)
        # Replace stale missing-candidate placeholders for the selected tasks now.
        for job in batch['jobs']:
            selected = pending(job)
            if selected:
                prepare_job(folder, batch, job, selected)
        base.write_json(folder / 'manifest.json', batch)
        try:
            while not all_ready(batch):
                generation_round(folder, batch, args)
                if not all_ready(batch):
                    base.write_json(folder / 'status.json', dict(status='running', phase='waiting_for_generation',
                        pid=os.getpid(), updated_at=base.now()))
                    time.sleep(args.retry_delay)
            for job in batch['jobs']:
                if job['stages'].get('context_audit', {}).get('status') != 'completed':
                    job['stages']['context_audit'] = experiment.run_stage(folder, job, 'context-audit',
                        [sys.executable, '-B', str(AGENT / 'audit.py'), '--run', job['source']], 300)
            base.write_json(folder / 'manifest.json', batch)
            while not finish_functional(folder, batch):
                base.write_json(folder / 'status.json', dict(status='running', phase='waiting_for_functional',
                    pid=os.getpid(), updated_at=base.now()))
                time.sleep(args.retry_delay)
            batch['status'] = 'completed' if all(j['stages']['context_audit']['status'] == 'completed'
                                                for j in batch['jobs']) else 'completed_with_errors'
        except Exception as error:
            batch.update(status='failed', error=str(error))
            raise
        finally:
            batch['finished_at'] = base.now()
            base.write_json(folder / 'manifest.json', batch)
            experiment.summarize(folder, batch)
            base.write_json(folder / 'status.json', dict(status=batch['status'], pid=os.getpid(),
                updated_at=base.now(), error=batch.get('error')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=8, choices=range(1, 11))
    parser.add_argument('--compiler-workers', type=int, default=2, choices=range(1, 3))
    parser.add_argument('--retry-delay', type=int, default=300)
    parser.add_argument('--functional-job')
    args = parser.parse_args()
    if args.retry_delay < 60:
        parser.error('Use a retry delay of at least 60 seconds')
    if args.functional_job:
        batch = base.read_json(ROOT / args.batch / 'manifest.json')
        if not all_ready(batch):
            raise ValueError('Generation must finish before private tests')
        functional_job(next(j for j in batch['jobs'] if j['id'] == args.functional_job))
    else:
        run(args)
