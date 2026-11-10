"""Continue generation and evaluate each completed condition independently."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

from common import AGENT, AGENT_ID, ROOT, baseline as base, load_module
import experiment
import parallel
import recovery


def summarize(folder, batch):
    experiment.summarize(folder, batch)
    path = folder / 'report.md'
    text = path.read_text(encoding='utf-8')
    text = text.replace('Functional tests begin after all generation conditions terminate.',
                        'Each completed generation condition enters functional evaluation independently of other models.')
    text = text.replace('A failed condition advances the queue. An incomplete no-answer run leaves its answered partner skipped.',
                        'Interrupted or missing tasks are retried in place. An answered condition waits for its own completed no-answer source.')
    path.write_text(text, encoding='utf-8', newline='\n')


def functional_complete(job):
    if not recovery.ready(job):
        return False
    source, output = ROOT / job['source'], ROOT / job['functional']
    path = output / 'manifest.json'
    if not path.exists():
        return False
    manifest = base.read_json(path)
    if (manifest['status'] != 'completed' or manifest['task_ids'] != job['task_ids'] or
            manifest['generation_manifest_sha256'] != base.sha256(source / 'manifest.json')):
        return False
    from layout import artifact_dir
    for task_id in job['task_ids']:
        record = base.read_json(source / task_id / 'result.json')
        path = output / task_id / 'result.json'
        if not path.exists():
            return False
        observed = base.read_json(path)
        if [c['id'] for c in observed['cases']] != [t['id'] for t in record['tests']]:
            return False
        compiled = [a for a in record['attempts'] if a.get('compile', {}).get('status') == 'pass']
        if not compiled:
            if observed['status'] != 'no_compiled_candidate':
                return False
            continue
        solution = artifact_dir(source / task_id, compiled[-1]) / 'solution.json'
        if observed.get('solution_sha256') != base.sha256(solution):
            return False
        if observed['status'] == 'completed':
            if any(c['status'] not in ('pass', 'fail') for c in observed['cases']):
                return False
        elif observed['status'] != 'harness_compile_error':
            return False
    return True


def eligible(batch, kind, deadlines, now):
    jobs = batch['jobs']
    if kind == 'functional':
        # Complete the requested DeepSeek evaluation before other ready conditions.
        jobs = sorted(jobs, key=lambda j: j['model'] != 'deepseek-v4-pro')
    for job in jobs:
        if deadlines.get((kind, job['id']), 0) > now:
            continue
        if kind == 'functional':
            if recovery.ready(job) and not functional_complete(job):
                return job
        elif not recovery.ready(job):
            if job['planning_source']:
                origin = next(j for j in batch['jobs'] if j['source'] == job['planning_source'])
                if not recovery.ready(origin):
                    continue
            return job
    return None


def start_job(folder, batch, job, kind, args):
    experiment.verify_inputs(batch)
    if kind == 'generation':
        selected = recovery.pending(job)
        if selected:
            recovery.prepare_job(folder, batch, job, selected)
        recovery.bind_pair(job)
    config = base.read_json(ROOT / job['config'])
    timeout = (len(job['task_ids']) * (4 * config['generation_timeout_seconds'] +
               3 * config['compiler_timeout_seconds']) + 600 if kind == 'generation' else len(job['task_ids']) * 600 + 900)
    arguments = [sys.executable, '-B', str(Path(__file__).resolve()), '--batch', str(folder),
                 '--job', job['id'], '--kind', kind, '--workers', str(args.workers),
                 '--compiler-workers', str(args.compiler_workers)]
    logs = folder / 'logs' / job['id']
    logs.mkdir(parents=True, exist_ok=True)
    started = dict(status='running', started_at=base.now(), command=arguments, timeout_seconds=timeout)
    with open(logs / (kind + '.stdout.log'), 'wb') as out, open(logs / (kind + '.stderr.log'), 'wb') as err:
        child = subprocess.Popen(arguments, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                 env=os.environ.copy(), creationflags=base.CREATE_NO_WINDOW)
    started['pid'] = child.pid
    job['stages'][kind] = started
    base.write_json(folder / 'manifest.json', batch)
    return dict(job=job, kind=kind, process=child, stage=started, started=time.monotonic())


def finish_job(folder, batch, item, deadlines, retry_delay):
    child, stage, job, kind = item['process'], item['stage'], item['job'], item['kind']
    stage.update(status='completed' if child.returncode == 0 else 'failed', exit_code=child.returncode,
                 finished_at=base.now(), elapsed_seconds=round(time.monotonic() - item['started'], 3))
    if kind == 'generation':
        experiment.close_stopped_run(job, stage)
        complete = recovery.ready(job)
    else:
        complete = functional_complete(job)
        audit = ROOT / job['source'] / 'context-audit.json'
        if audit.exists():
            record = base.read_json(audit)
            job['stages']['context_audit'] = dict(status='completed' if record['status'] == 'pass' else 'failed',
                finished_at=base.now(), evidence=audit.relative_to(ROOT).as_posix())
    if not complete:
        stage['status'] = 'failed'
        deadlines[(kind, job['id'])] = time.monotonic() + retry_delay
    base.write_json(folder / 'logs' / job['id'] / (kind + '.json'), stage)
    base.write_json(folder / 'manifest.json', batch)
    summarize(folder, batch)


def child_job(args):
    batch = base.read_json(ROOT / args.batch / 'manifest.json')
    job = next(j for j in batch['jobs'] if j['id'] == args.job)
    if args.kind == 'functional':
        if not recovery.ready(job):
            raise ValueError('Finish this condition before its functional evaluation')
        from audit import audit
        audit(ROOT / job['source'])
        # A partially observed trace is eligible for another execution.
        output = ROOT / job['functional']
        for task_id in job['task_ids']:
            path = output / task_id / 'result.json'
            if path.exists():
                saved = base.read_json(path)
                if saved['status'] == 'completed' and any(c['status'] not in ('pass', 'fail') for c in saved['cases']):
                    recovery.remove(path.parent, output)
        recovery.functional_job(job)
        return
    # Model work can overlap simulation. Every native operation takes the same
    # host lock, so compilation cannot collide with another condition's test.
    evaluator = load_module('intent_independent_functional', ROOT / 'evaluation/functional.py')
    original_compile = base.compile_solution

    def compile_solution(*values, **options):
        with evaluator.simulator_lock():
            return original_compile(*values, **options)

    base.compile_solution = compile_solution
    config_args = argparse.Namespace(config=job['config'], run_id=job['run_id'],
        planning_source=Path(job['planning_source']) if job['planning_source'] else None,
        continue_run=(ROOT / job['source'] / 'manifest.json').exists(), adopt_pid=None,
        workers=args.workers, compiler_workers=args.compiler_workers)
    try:
        parallel.run_condition(config_args)
    finally:
        base.compile_solution = original_compile


def run(args):
    folder = recovery.checked_path(ROOT / args.batch, ROOT / 'evaluation/batches')
    with experiment.worker_lock(folder):
        batch = base.read_json(folder / 'manifest.json')
        if batch['agent'] != AGENT_ID or batch['platform'] != 'codesys':
            raise ValueError('Select a CODESYS intent batch')
        if parallel.process_alive(batch.get('pid')):
            raise RuntimeError('The previous queue owner is still active')
        experiment.verify_inputs(batch)
        for job in batch['jobs']:
            recovery.verify_run(job)
        parallel.register_sources(folder, batch)
        batch.update(status='running', pid=os.getpid(),
            functional_schedule='Evaluate each completed generation condition without waiting for other models.',
            failure_policy='Retry interrupted or missing work in place; each answered condition waits for its own no-answer source.')
        batch.pop('finished_at', None)
        batch.pop('error', None)
        base.write_json(folder / 'manifest.json', batch)
        active, deadlines = {}, {}
        last_status = None
        try:
            while True:
                for kind, item in list(active.items()):
                    child = item['process']
                    if child.poll() is None and time.monotonic() - item['started'] > item['stage']['timeout_seconds']:
                        subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], capture_output=True,
                                       creationflags=base.CREATE_NO_WINDOW)
                        child.wait()
                    if child.poll() is not None:
                        finish_job(folder, batch, item, deadlines, args.retry_delay)
                        active.pop(kind)
                # Functional work has its own slot, including while generation
                # is running, waiting for quota, or retrying another provider.
                for kind in ('functional', 'generation'):
                    if kind not in active:
                        job = eligible(batch, kind, deadlines, time.monotonic())
                        if job:
                            active[kind] = start_job(folder, batch, job, kind, args)
                if not active and recovery.all_ready(batch) and all(functional_complete(j) for j in batch['jobs']):
                    break
                state = tuple((kind, item['job']['id'], item['process'].pid) for kind, item in sorted(active.items()))
                if state != last_status:
                    last_status = state
                    base.write_json(folder / 'status.json', dict(status='running', pid=os.getpid(),
                        phase='generation_and_functional' if len(active) == 2 else next(iter(active), 'waiting_to_retry'),
                        active_jobs=[dict(phase=kind, job=job, pid=pid) for kind, job, pid in state], updated_at=base.now()))
                    summarize(folder, batch)
                time.sleep(1)
            batch['status'] = 'completed' if all(j['stages'].get('context_audit', {}).get('status') == 'completed'
                                               for j in batch['jobs']) else 'completed_with_errors'
        except Exception as error:
            # Let already-started children finish before releasing batch ownership.
            for item in active.values():
                item['process'].wait()
                finish_job(folder, batch, item, deadlines, args.retry_delay)
            batch.update(status='failed', error=str(error))
            raise
        finally:
            batch['finished_at'] = base.now()
            base.write_json(folder / 'manifest.json', batch)
            summarize(folder, batch)
            base.write_json(folder / 'status.json', dict(status=batch['status'], pid=os.getpid(), updated_at=base.now(),
                error=batch.get('error')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--job')
    parser.add_argument('--kind', choices=('generation', 'functional'))
    parser.add_argument('--workers', type=int, choices=range(1, 11), default=8)
    parser.add_argument('--compiler-workers', type=int, choices=range(1, 3), default=2)
    parser.add_argument('--retry-delay', type=int, default=300)
    args = parser.parse_args()
    if bool(args.job) != bool(args.kind) or args.retry_delay < 60:
        parser.error('Use --job with --kind, and a retry delay of at least 60 seconds')
    child_job(args) if args.job else run(args)
