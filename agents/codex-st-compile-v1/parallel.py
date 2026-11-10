"""Run up to eight independent tasks and continue an existing experiment batch.

Each task retains the existing generation, validation and compiler-repair loop.
Only this controller writes aggregate files. Native compilation has a separate
capacity limit; functional evaluation retains the host's simulator lock.
"""
from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import sys
import threading
import time

import experiment
import runner
from context import AGENT, AGENT_ID, ROOT
from runner import baseline as base


def process_alive(pid):
    if not pid:
        return False
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        if ctypes.get_last_error() == 5:
            raise PermissionError('Cannot inspect the existing worker')
        return False
    try:
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
            raise OSError('Cannot read the existing worker state')
        return code.value == 259
    finally:
        kernel.CloseHandle(handle)


def collect_progress(output, tasks):
    records, pending, unfinished = {}, [], []
    for task in tasks:
        folder = output / task['id']
        path = folder / 'result.json'
        if path.exists():
            record = base.read_json(path)
            for name in ('task_id', 'prompt_sha256', 'evaluation_prompt_sha256'):
                expected = task['id'] if name == 'task_id' else task[name]
                if record[name] != expected:
                    raise ValueError('Saved task inputs differ: ' + task['id'])
            records[task['id']] = record
        elif folder.exists() and any(folder.iterdir()):
            unfinished.append(task['id'])
        else:
            pending.append(task)
    return records, pending, unfinished


class Progress:
    def __init__(self, output, tasks, records):
        self.output, self.tasks, self.records = output, tasks, records
        self.active = {}
        self.lock = threading.Lock()

    def status(self):
        base.write_json(self.output / 'status.json', dict(
            status='running', pid=os.getpid(), updated_at=base.now(),
            completed_tasks=len(self.records), planned_tasks=len(self.tasks),
            active_tasks=[self.active[key] for key in sorted(self.active)]))

    def update(self, task_id, phase, attempt):
        with self.lock:
            self.active[task_id] = dict(task_id=task_id, phase=phase, attempt=attempt)
            self.status()

    def save(self, record=None):
        with self.lock:
            if record is not None:
                self.records[record['task_id']] = record
                self.active.pop(record['task_id'], None)
            ordered = [self.records[t['id']] for t in self.tasks if t['id'] in self.records]
            base.write_json(self.output / 'summary.json', base.summarize(ordered, len(self.tasks)))
            self.status()


@contextmanager
def account_environment(config):
    """Prepare the shared account configuration before concurrent CLI reads."""
    original = base.codex_environment
    if config.get('authentication') != 'chatgpt':
        yield
        return
    environment = original(config)

    def prepared(call_config, runtime=None, key=None):
        if call_config.get('authentication') == 'chatgpt':
            return environment.copy()
        return original(call_config, runtime, key)

    base.codex_environment = prepared
    try:
        yield
    finally:
        base.codex_environment = original


def run_task(task, output, config, key, generate, compiler_slots, update):
    started = time.monotonic()
    folder = output / task['id']
    folder.mkdir(exist_ok=True)
    if any(folder.iterdir()):
        raise FileExistsError('Task has already started: ' + task['id'])
    record = dict(task_id=task['id'], collection=task['collection'], difficulty=task['difficulty'],
                  prompt_sha256=task['prompt_sha256'], evaluation_prompt_sha256=task['evaluation_prompt_sha256'],
                  attempts=[], status='failed',
                  tests=[dict(t, status='pending', evidence=None) for t in task['formal_specification']['test_cases']])
    runtime_root = Path(os.environ['LOCALAPPDATA']) / 'PLC-MAS/runtime'
    runtime_root.mkdir(parents=True, exist_ok=True)
    previous = None
    try:
        for attempt in range(config['max_repairs'] + 1):
            directory = folder / ('attempt-%02d' % attempt)
            directory.mkdir()
            update(task['id'], 'generation', attempt)
            with base.runtime_directory(runtime_root) as runtime:
                generation = generate(task, directory, previous, config, key, runtime)
            entry = dict(attempt=attempt, generation=generation)
            record['attempts'].append(entry)
            if generation['status'] == 'generation_error':
                record['status'] = 'infrastructure_error'
                break
            if generation['status'] == 'artifact_error':
                response = directory / 'response.json'
                previous = dict(response=response.read_text(encoding='utf-8') if response.exists() else '',
                                feedback=generation['error'])
                continue
            update(task['id'], 'waiting_for_compiler', attempt)
            with compiler_slots:
                update(task['id'], 'compilation', attempt)
                compiled = base.compile_solution(directory / 'solution.json', directory / 'codesys', config)
            entry['compile'] = compiled
            if compiled['status'] == 'pass':
                record['status'] = 'compiled'
                break
            if compiled['status'] == 'infrastructure_error':
                record['status'] = 'infrastructure_error'
                break
            previous = dict(solution=base.read_json(directory / 'solution.json'), feedback=compiled)
    except Exception as error:
        message = str(error).replace(key, '[REDACTED]') if key else str(error)
        record.update(status='infrastructure_error', error=message)
        if not record['attempts'] or record['attempts'][-1]['attempt'] != attempt:
            events = directory / 'events.jsonl'
            generation = base.parse_events(events) if events.exists() else dict(tool_calls=0, usage=None)
            generation.update(status='generation_error', error=message)
            base.write_json(directory / 'generation.json', generation)
            record['attempts'].append(dict(attempt=attempt, generation=generation))
    record.update(elapsed_seconds=round(time.monotonic() - started, 3), finished_at=base.now())
    base.write_json(folder / 'result.json', record)
    return record


def dispatch(tasks, workers, work, accept):
    """Bound submitted work and drain active tasks after repeated provider errors."""
    remaining = iter(tasks)
    consecutive_errors, stopped = 0, False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        active = {}

        def submit():
            task = next(remaining, None)
            if task is not None:
                active[pool.submit(work, task)] = task['id']

        for _ in range(workers):
            submit()
        while active:
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in sorted(done, key=lambda f: active[f]):
                active.pop(future)
                record = future.result()
                accept(record)
                consecutive_errors = consecutive_errors + 1 if record['status'] == 'infrastructure_error' else 0
                stopped = stopped or consecutive_errors >= 3
            if not stopped:
                for _ in done:
                    submit()
    return stopped


def condition_metadata(config, config_path, tasks, authentication):
    names = ['evaluation/run.py', 'evaluation/layout.py', 'evaluation/solution.schema.json',
             base.provider_config(config), 'datasets/EXECUTION_CONTRACT.md', 'datasets/FORMAL_SPECIFICATIONS.md',
             'evaluation/codesys/compile.py', config['codesys_template'], config['platform_context'], config_path]
    if config.get('authentication') != 'chatgpt':
        names.append(base.model_catalog(config))
    names += ['datasets/' + collection + '/tasks.json' for collection in config['collections']]
    files = {name: base.sha256(ROOT / name) for name in names}
    files.update(runner.agent_files())
    visible = config.get('formal_specification_visible', False)
    return dict(started_at=base.now(), pid=os.getpid(), status='running', config=config,
                task_ids=[task['id'] for task in tasks], codex_version=config['codex_version'],
                codex_sha256=base.sha256(config['codex_executable']), codex_source_revision=config['source_revision'],
                project_revision=base.command_output(['git', 'rev-parse', 'HEAD']), files=files, platform='codesys',
                authentication_method=authentication, formal_specification_visible=visible, test_cases_visible=False,
                python_version=sys.version, repetitions=1, agent=AGENT_ID,
                context_policy='Question, invocation environment, artifact schema, compiler feedback' +
                (' and formal specification' if visible else '') +
                '; shell, image and memory tools disabled; tool activity rejects the attempt; '
                'fixed dialect guidance selected using public question text only',
                first_attempt_policy='One model call before the initial native compile; '
                'no hidden candidate compilation, rewriting, review call or selection')


def run_condition(args):
    config = base.read_json(ROOT / args.config)
    runner.check_config(config)
    authentication = base.preflight(config)
    tasks = [task for collection in config['collections']
             for task in base.read_json(ROOT / 'datasets' / collection / 'tasks.json')]
    if args.tasks:
        selected = args.tasks.split(',')
        by_id = {t['id']: t for t in tasks}
        if len(selected) != len(set(selected)):
            raise ValueError('Task IDs must be unique')
        tasks = [by_id[task_id] for task_id in selected]
    if not args.run_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.run_id):
        raise ValueError('Invalid run ID')
    output = ROOT / config['results_directory'] / 'codesys' / args.run_id
    original = None
    if output.exists():
        if not args.continue_run:
            raise FileExistsError('Use --continue for an existing result directory')
        original = base.read_json(output / 'manifest.json')
        if original['status'] == 'running' and process_alive(original.get('pid')):
            raise RuntimeError('The previous condition worker is still active')
    else:
        output.mkdir(parents=True)
    with experiment.worker_lock(output):
        metadata = condition_metadata(config, args.config, tasks, authentication)
        if original:
            for field in ('config', 'task_ids', 'codex_sha256', 'codex_source_revision', 'authentication_method'):
                if original[field] != metadata[field]:
                    raise ValueError('Continuation changed an experimental condition: ' + field)
            for name, digest in original['files'].items():
                if base.sha256(ROOT / name) != digest:
                    raise ValueError('Frozen input changed: ' + name)
            metadata.update(started_at=original['started_at'], project_revision=original['project_revision'],
                            execution_revision=metadata['project_revision'])
        records, pending, unfinished = collect_progress(output, tasks)
        if original and original['status'] == 'completed' and not pending and not unfinished:
            return
        key = None if config.get('authentication') == 'chatgpt' else base.load_key(config)
        progress = Progress(output, tasks, records)
        base.write_json(output / 'manifest.json', metadata)
        progress.save()
        compiler_slots = threading.BoundedSemaphore(args.compiler_workers)
        generate = runner.make_generator(base.generate)

        def accept(record):
            progress.save(record)
            print(record['task_id'] + ': ' + record['status'], flush=True)

        try:
            with account_environment(config):
                stopped = dispatch(pending, args.workers,
                    lambda task: run_task(task, output, config, key, generate, compiler_slots, progress.update), accept)
            if stopped:
                raise RuntimeError('Stopped scheduling after three consecutive infrastructure errors')
            if unfinished:
                raise RuntimeError('Previously started tasks lack final records: ' + ', '.join(unfinished))
            metadata['status'] = 'completed'
        except Exception as error:
            metadata.update(status='failed', error=str(error).replace(key, '[REDACTED]') if key else str(error))
            raise
        finally:
            metadata['finished_at'] = base.now()
            base.write_json(output / 'manifest.json', metadata)
            base.write_json(output / 'status.json', dict(status=metadata['status'], pid=os.getpid(),
                completed_tasks=len(records), planned_tasks=len(tasks), active_tasks=[],
                updated_at=base.now(), error=metadata.get('error')))


def register_sources(folder, manifest):
    experiment.verify_inputs(manifest)
    for name, digest in runner.agent_files().items():
        if name in manifest['files']:
            continue
        target = folder / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        if base.sha256(target) != digest:
            raise ValueError('Source changed while registering: ' + name)
        manifest['files'][name] = digest
        manifest['snapshots'].append(dict(original=name, sha256=digest, snapshot=experiment.relative(target)))


def available_log_kind(folder, job, kind):
    logs = folder / 'logs' / job['id']
    candidate, number = kind, 1
    while any((logs / (candidate + suffix)).exists() for suffix in ('.json', '.stdout.log', '.stderr.log')):
        number += 1
        candidate = kind + '-%02d' % number
    return candidate


def generation_phase(folder, manifest, workers, compiler_workers):
    for job in manifest['jobs']:
        if 'generation' in job['stages']:
            continue
        try:
            experiment.verify_inputs(manifest)
            config = base.read_json(ROOT / job['config'])
            timeout = len(job['task_ids']) * (config['max_repairs'] + 1) * (
                config['generation_timeout_seconds'] + config['compiler_timeout_seconds']) + 600
            arguments = [sys.executable, '-B', str(Path(__file__).resolve()), '--config', job['config'],
                         '--run-id', 'generation', '--workers', str(workers), '--compiler-workers', str(compiler_workers)]
            if (ROOT / job['source']).exists():
                arguments.append('--continue')
            kind = available_log_kind(folder, job, 'generation')
            stage = experiment.run_stage(folder, job, kind, arguments, timeout)
            job['stages']['generation'] = stage
            experiment.close_stopped_run(job, stage)
            if (ROOT / job['source'] / 'manifest.json').exists():
                kind = available_log_kind(folder, job, 'context-audit')
                job['stages']['context_audit'] = experiment.run_stage(folder, job, kind,
                    [sys.executable, '-B', str(AGENT / 'audit.py'), '--run', job['source']], 300)
        except Exception as error:
            job['stages'].setdefault('generation', dict(status='failed', error=str(error)))
            job['stages']['condition_error'] = dict(status='failed', error=str(error))
        base.write_json(folder / 'manifest.json', manifest)
        experiment.summarize(folder, manifest)


def run_batch(args):
    folder = (ROOT / args.batch).resolve()
    with experiment.worker_lock(folder):
        manifest = base.read_json(folder / 'manifest.json')
        if manifest['status'] != 'prepared' and not args.continue_run:
            raise ValueError('Use --continue for a batch that has already started')
        if manifest['status'] == 'running' and process_alive(manifest.get('pid')):
            raise RuntimeError('The previous batch worker is still active')
        if any('functional' in job['stages'] for job in manifest['jobs']):
            raise ValueError('This entry point continues generation before functional evaluation')
        # A condition may still be finishing after its parent has exited.
        for job in manifest['jobs']:
            path = ROOT / job['source'] / 'manifest.json'
            if path.exists():
                previous = base.read_json(path)
                if previous['status'] == 'running' and process_alive(previous.get('pid')):
                    raise RuntimeError('A condition worker is still active: ' + job['id'])
        register_sources(folder, manifest)
        manifest.update(status='running', pid=os.getpid(), workers=args.workers,
                        compiler_workers=args.compiler_workers, generation_entrypoint=experiment.relative(Path(__file__).resolve()))
        manifest.setdefault('started_at', base.now())
        manifest.pop('finished_at', None)
        manifest.pop('error', None)
        base.write_json(folder / 'manifest.json', manifest)
        try:
            generation_phase(folder, manifest, args.workers, args.compiler_workers)
            experiment.functional_phase(folder, manifest)
            failures = any(stage['status'] != 'completed' for job in manifest['jobs'] for stage in job['stages'].values())
            manifest['status'] = 'completed_with_errors' if failures else 'completed'
        except Exception as error:
            manifest.update(status='failed', error=str(error))
            raise
        finally:
            manifest['finished_at'] = base.now()
            base.write_json(folder / 'manifest.json', manifest)
            experiment.summarize(folder, manifest)
            base.write_json(folder / 'status.json', dict(status=manifest['status'], pid=os.getpid(),
                updated_at=base.now(), error=manifest.get('error')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--batch', type=Path)
    selection.add_argument('--config')
    parser.add_argument('--continue', dest='continue_run', action='store_true', help='Keep saved attempts and schedule unstarted tasks')
    parser.add_argument('--workers', type=int, default=8, choices=range(1, 11))
    parser.add_argument('--compiler-workers', type=int, default=2, choices=range(1, 3))
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--tasks')
    args = parser.parse_args()
    if args.batch:
        run_batch(args)
    else:
        run_condition(args)


if __name__ == '__main__':
    main()
