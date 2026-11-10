"""Continue selected unsubmitted tasks after active conditions finish."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace

import experiment
import parallel
from context import AGENT, ROOT
from runner import baseline as base


def workspace_path(path):
    resolved = (ROOT / path).resolve()
    if not resolved.is_relative_to(ROOT.resolve()):
        raise ValueError('Path is outside the workspace: ' + str(path))
    return resolved


def validate_unsubmitted(output, task_id):
    source = workspace_path(output / task_id)
    if source.parent != output.resolve():
        raise ValueError('Task path is not a direct child of the run')
    record = base.read_json(source / 'result.json')
    if record['task_id'] != task_id or record['status'] != 'infrastructure_error' or not record['attempts']:
        raise ValueError('Task is not an interrupted invocation: ' + task_id)
    directories = []
    for entry in record['attempts']:
        directory = source / entry.get('artifact_directory', 'attempt-%02d' % entry['attempt'])
        directory = workspace_path(directory)
        if directory.parent != source:
            raise ValueError('Attempt path is outside its task')
        generation = base.read_json(directory / 'generation.json')
        if generation != entry['generation']:
            raise ValueError('Generation records differ: ' + task_id)
        if (generation['status'] != 'generation_error' or generation.get('turn_completed')
                or generation.get('usage') is not None or generation.get('tool_calls', 0)):
            raise ValueError('Task contains a measured model submission: ' + task_id)
        if (directory / 'solution.json').exists() or (directory / 'codesys').exists() or 'compile' in entry:
            raise ValueError('Task contains a candidate or compiler result: ' + task_id)
        response = directory / 'response.json'
        if response.exists() and response.read_text(encoding='utf-8').strip():
            raise ValueError('Task contains a model response: ' + task_id)
        directories.append(directory.name)
    if sorted(p.name for p in source.glob('attempt-*')) != sorted(directories):
        raise ValueError('Unrecorded attempts require inspection: ' + task_id)
    return source


def prepare_tasks(folder, manifest, job, task_ids):
    if len(task_ids) != len(set(task_ids)) or any(task not in job['task_ids'] for task in task_ids):
        raise ValueError('Select distinct tasks from the requested condition')
    if 'functional' in job['stages'] or (ROOT / job['functional']).exists():
        raise ValueError('Prepare generation before functional evaluation')
    output = workspace_path(job['source'])
    metadata = base.read_json(output / 'manifest.json')
    if metadata['status'] == 'running' and parallel.process_alive(metadata.get('pid')):
        raise RuntimeError('The selected condition is still active')
    # Validate the complete selection before moving any directory.
    sources = [validate_unsubmitted(output, task_id) for task_id in task_ids]
    retained = [task_id for task_id in job['task_ids']
                if task_id not in task_ids and (output / task_id / 'result.json').exists()]
    retained_hashes = {task_id: base.sha256(output / task_id / 'result.json') for task_id in retained}
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    archive = workspace_path(folder / 'operations' / stamp / job['id'])
    archive.mkdir(parents=True, exist_ok=False)
    for name in ('manifest.json', 'summary.json', 'status.json', 'context-audit.json'):
        if (output / name).exists():
            shutil.copyfile(output / name, archive / name)
    base.write_json(archive / 'stages.json', job['stages'])
    for source in sources:
        target = workspace_path(archive / 'tasks' / source.name)
        if not target.is_relative_to(archive) or target.exists():
            raise ValueError('Invalid archive destination')
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
    records = [base.read_json(output / task_id / 'result.json') for task_id in retained]
    base.write_json(output / 'summary.json', base.summarize(records, len(job['task_ids'])))
    for task_id, digest in retained_hashes.items():
        if base.sha256(output / task_id / 'result.json') != digest:
            raise RuntimeError('A retained task changed: ' + task_id)
    job['stages'] = {}
    pending = [task_id for task_id in job['task_ids'] if task_id not in retained]
    base.write_json(archive / 'continuation.json', dict(
        job=job['id'], prepared_at=base.now(), task_ids=pending, retained_task_ids=retained,
        retained_result_sha256=retained_hashes))
    base.write_json(folder / 'manifest.json', manifest)
    experiment.summarize(folder, manifest)
    return pending


def finish_active_conditions(folder, manifest, selected_job):
    for job in manifest['jobs']:
        if job['id'] == selected_job or 'generation' in job['stages']:
            continue
        path = workspace_path(job['source']) / 'manifest.json'
        if not path.exists():
            continue
        metadata = base.read_json(path)
        while metadata['status'] == 'running' and parallel.process_alive(metadata.get('pid')):
            base.write_json(folder / 'status.json', dict(
                status='running', phase='waiting_for_condition', job=job['id'],
                pending_job=selected_job, pid=os.getpid(), updated_at=base.now()))
            time.sleep(5)
            metadata = base.read_json(path)
        # A completed manifest can precede process exit by a short interval.
        while parallel.process_alive(metadata.get('pid')):
            time.sleep(1)
        if metadata['status'] == 'running':
            experiment.close_stopped_run(job, dict(status='failed'))
            metadata = base.read_json(path)
        stage = dict(status='completed' if metadata['status'] == 'completed' else 'failed',
                     finished_at=metadata.get('finished_at', base.now()),
                     completion_source='generation_manifest', manifest_sha256=base.sha256(path))
        job['stages']['generation'] = stage
        kind = parallel.available_log_kind(folder, job, 'context-audit')
        job['stages']['context_audit'] = experiment.run_stage(folder, job, kind,
            [sys.executable, '-B', str(AGENT / 'audit.py'), '--run', job['source']], 300)
        base.write_json(folder / 'manifest.json', manifest)
        experiment.summarize(folder, manifest)


def recover(args):
    folder = workspace_path(args.batch)
    with experiment.worker_lock(folder):
        manifest = base.read_json(folder / 'manifest.json')
        if manifest['status'] == 'running' and parallel.process_alive(manifest.get('pid')):
            raise RuntimeError('The previous queue owner is still active')
        experiment.verify_inputs(manifest)
        if any('functional' in job['stages'] for job in manifest['jobs']):
            raise ValueError('Continue generation before private testing begins')
        job = next(job for job in manifest['jobs'] if job['id'] == args.job)
        # Reject unsuitable selections immediately, before waiting for another job.
        for task_id in args.tasks.split(','):
            if task_id not in job['task_ids']:
                raise ValueError('Task is outside the selected condition')
            validate_unsubmitted(workspace_path(job['source']), task_id)
        finish_active_conditions(folder, manifest, args.job)
        experiment.verify_inputs(manifest)
        pending = prepare_tasks(folder, manifest, job, args.tasks.split(','))
        print('Queued %d tasks for %s' % (len(pending), job['id']), flush=True)
    parallel.run_batch(SimpleNamespace(batch=folder, continue_run=True,
                                      workers=args.workers, compiler_workers=args.compiler_workers))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--job', required=True)
    parser.add_argument('--tasks', required=True, help='Interrupted task IDs without model submissions')
    parser.add_argument('--workers', type=int, default=8, choices=range(1, 11))
    parser.add_argument('--compiler-workers', type=int, default=2, choices=range(1, 3))
    recover(parser.parse_args())


if __name__ == '__main__':
    main()
