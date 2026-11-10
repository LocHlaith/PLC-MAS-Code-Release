"""Schedule independent CODESYS tasks while retaining the existing task procedure."""
from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager, nullcontext
import os
from pathlib import Path
import shutil
import sys
import threading
import time

from common import AGENT, AGENT_ID, ROOT, baseline as base, dependency_files, tia_backend
from clarification import BANK
import experiment
import runner


def process_alive(pid):
    if not pid:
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
            raise OSError('Cannot read worker state')
        return code.value == 259
    finally:
        kernel.CloseHandle(handle)


def collect_progress(output, tasks):
    records, pending, unfinished = {}, [], []
    for task in tasks:
        folder = output / task['id']
        if (folder / 'result.json').exists():
            record = base.read_json(folder / 'result.json')
            for name in ('task_id', 'prompt_sha256', 'evaluation_prompt_sha256'):
                if record[name] != (task['id'] if name == 'task_id' else task[name]):
                    raise ValueError('Saved task inputs differ: ' + task['id'])
            records[task['id']] = record
        elif folder.exists():
            unfinished.append(task['id'])
        else:
            pending.append(task)
    return records, pending, unfinished


@contextmanager
def runtime_services(config, compiler_slots):
    original_environment, original_compile = base.codex_environment, base.compile_solution
    prepared = original_environment(config) if config.get('authentication') == 'chatgpt' else None

    def environment(call_config, runtime=None, key=None):
        if prepared is not None and call_config.get('authentication') == 'chatgpt':
            return prepared.copy()
        return original_environment(call_config, runtime, key)

    def compile_solution(*args, **kwargs):
        with compiler_slots:
            if config.get('platform') == 'tia':
                from functional import simulator_lock
                with simulator_lock():
                    return original_compile(*args, **kwargs)
            return original_compile(*args, **kwargs)

    base.codex_environment, base.compile_solution = environment, compile_solution
    try:
        yield
    finally:
        base.codex_environment, base.compile_solution = original_environment, original_compile


def dispatch(tasks, workers, work, accept, progress, external_pid=None, external_finished=lambda: None):
    """Reserve one slot for an existing worker and drain calls after repeated errors."""
    remaining = iter(tasks)
    errors, stopped, exhausted = 0, False, False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        active = {}
        while active or external_pid or not exhausted:
            if external_pid and not process_alive(external_pid):
                external_finished()
                external_pid = None
            capacity = workers - bool(external_pid)
            while not stopped and not exhausted and len(active) < capacity:
                task = next(remaining, None)
                if task is None:
                    exhausted = True
                else:
                    active[pool.submit(work, task)] = task['id']
            progress(list(active.values()), bool(external_pid))
            if not active:
                if external_pid:
                    time.sleep(0.2)
                    continue
                break
            done, _ = wait(active, timeout=0.2, return_when=FIRST_COMPLETED)
            for future in sorted(done, key=lambda item: active[item]):
                active.pop(future)
                try:
                    record = future.result()
                except Exception:
                    # Keep the adopted task alive until it has written its result.
                    if external_pid:
                        while process_alive(external_pid):
                            time.sleep(0.2)
                        external_finished()
                        external_pid = None
                    raise
                # The existing worker can win the atomic task-directory claim.
                if record is None:
                    continue
                accept(record)
                errors = errors + 1 if record['status'] == 'infrastructure_error' else 0
                stopped = stopped or errors >= 3
    return stopped


def condition_metadata(config, config_path, tasks, authentication, planning_source):
    platform = config.get('platform', 'codesys')
    files = dependency_files(platform)
    paths = [ROOT / config_path, ROOT / base.provider_config(config), ROOT / config[platform + '_template']]
    if platform == 'tia':
        paths += [p for p in (ROOT / config['tia_template']).parent.rglob('*') if p.is_file()]
    paths += [ROOT / 'datasets' / c / 'tasks.json' for c in config['collections']]
    if config.get('authentication') != 'chatgpt':
        paths.append(ROOT / base.model_catalog(config))
    if planning_source:
        paths += [BANK, BANK.with_name('build_bank.py'), planning_source / 'manifest.json']
        paths += [p for p in planning_source.glob('*/planning/*') if p.is_file()]
    files.update({p.relative_to(ROOT).as_posix(): base.sha256(p) for p in paths})
    metadata = dict(agent=AGENT_ID, status='running', started_at=base.now(), pid=os.getpid(), config=config,
                task_ids=[t['id'] for t in tasks], files=files, platform=platform,
                authentication_method=authentication, codex_version=config['codex_version'],
                codex_source_revision=config['source_revision'], codex_sha256=base.sha256(config['codex_executable']),
                project_revision=base.command_output(['git', 'rev-parse', 'HEAD']), python_version=sys.version,
                formal_specification_visible=False, test_cases_visible=False,
                planning_source=planning_source.relative_to(ROOT).as_posix() if planning_source else None,
                clarification_policy=config['clarification_policy'], repetitions=1,
                context_policy='Public question, invocation environment, inherited dialect notes, validated pre-answer plan, selected natural-language answers if available, and same-task compiler feedback.',
                budget=dict(planner_calls=1, code_calls=3, native_compiles=3, planner_retry=0,
                            clarification_rounds=1, questions=3, answer_characters_per_question=600, functional_feedback=False))
    if platform == 'tia':
        metadata.update(tia_backend().native_identity(config))
    return metadata


def run_condition(args):
    config_path = (ROOT / args.config).resolve()
    if not config_path.is_relative_to(AGENT) or not args.run_id or any(
            c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.run_id):
        raise ValueError('Invalid configuration path or run ID')
    config = base.read_json(config_path)
    is_tia = config.get('platform') == 'tia'
    if is_tia and (args.compiler_workers != 1 or args.adopt_pid):
        raise ValueError('TIA requires one compiler slot and does not support live adoption')
    if is_tia:
        tia_backend().assert_idle(getattr(args, 'owner_batch', None))
    profile = runner.check_config(config)
    planning_source = runner.paired_source(config, args.planning_source)
    authentication = base.preflight(config)
    tasks = [t for c in config['collections'] for t in base.read_json(ROOT / 'datasets' / c / 'tasks.json')]
    if planning_source and [t['id'] for t in tasks] != base.read_json(planning_source / 'manifest.json')['task_ids']:
        raise ValueError('Paired task selection must match')
    output = ROOT / config['results_directory'] / ('tia-portal' if is_tia else 'codesys') / args.run_id
    original, external_pid = None, None
    if output.exists():
        if not args.continue_run:
            raise FileExistsError('Use --continue for an existing condition')
        original = base.read_json(output / 'manifest.json')
        if process_alive(original.get('pid')):
            if args.adopt_pid != original['pid']:
                raise RuntimeError('The previous condition worker is still active')
            external_pid = original['pid']
    else:
        output.mkdir(parents=True)
    with experiment.worker_lock(output):
        metadata = condition_metadata(config, args.config, tasks, authentication, planning_source)
        if is_tia:
            metadata.update(workers=args.workers, compiler_workers=1)
        if original:
            fields = ['config', 'task_ids', 'codex_sha256', 'codex_source_revision', 'authentication_method']
            if is_tia:
                fields += ['files', 'workers', 'compiler_workers', 'tia_bridge_sha256', 'tia_api_sha256']
            for field in fields:
                if original[field] != metadata[field]:
                    raise ValueError('Continuation changed condition: ' + field)
            for name, digest in original['files'].items():
                if base.sha256(ROOT / name) != digest:
                    raise ValueError('Frozen input changed: ' + name)
            metadata.update(started_at=original['started_at'], project_revision=original['project_revision'])
        records, pending, unfinished = collect_progress(output, tasks)
        if unfinished and not external_pid:
            raise RuntimeError('Started tasks lack terminal records: ' + ', '.join(unfinished))
        if external_pid and (len(unfinished) > 1 or args.workers < 2 or args.compiler_workers < 2):
            raise ValueError('Live handoff requires one existing task and capacity for both controllers')
        if original and original['status'] == 'completed' and not pending and not unfinished:
            return
        key = None if config.get('authentication') == 'chatgpt' else base.load_key(config)
        compiler_slots = threading.BoundedSemaphore(args.compiler_workers)
        owns_aggregate = not bool(external_pid)
        if external_pid:
            compiler_slots.acquire()
        runtime_root = Path(os.environ['LOCALAPPDATA']) / 'PLC-MAS/runtime'
        runtime_root.mkdir(parents=True, exist_ok=True)
        last_status = None

        def save(active=(), external=False):
            nonlocal last_status
            state = (tuple(sorted(active)), external, len(records))
            if state == last_status:
                return
            last_status = state
            value = dict(status='running', pid=os.getpid(), updated_at=base.now(),
                         completed_tasks=len(records), planned_tasks=len(tasks),
                         active_tasks=sorted(active + unfinished if external else active))
            base.write_json(output / 'dispatch-status.json', value)
            if owns_aggregate:
                base.write_json(output / 'status.json', value)
                base.write_json(output / 'summary.json', runner.summarize(
                    [records[t['id']] for t in tasks if t['id'] in records], len(tasks)))

        def accept(record):
            records[record['task_id']] = record
            print(record['task_id'] + ': ' + record['status'], flush=True)

        def external_finished():
            nonlocal owns_aggregate, last_status
            retained, _, _ = collect_progress(output, tasks)
            records.update(retained)
            compiler_slots.release()
            owns_aggregate, last_status = True, None
            base.write_json(output / 'manifest.json', metadata)

        def work(task):
            try:
                if is_tia:
                    for name, digest in metadata['files'].items():
                        if base.sha256(ROOT / name) != digest:
                            raise ValueError('Frozen input changed: ' + name)
                return runner.run_task(task, output / task['id'], config, key, runtime_root, profile, planning_source)
            except FileExistsError:
                if external_pid:
                    return None
                raise

        if is_tia and original:
            import shutil
            archive = output / 'operations' / ('continuation-' + str(time.time_ns()))
            archive.mkdir(parents=True)
            for name in ('manifest.json', 'status.json', 'summary.json', 'dispatch-status.json'):
                if (output / name).exists():
                    shutil.copyfile(output / name, archive / name)
            metadata['continuations'] = [*original.get('continuations', []), archive.relative_to(output).as_posix()]
        if owns_aggregate:
            base.write_json(output / 'manifest.json', metadata)
        try:
            awake = nullcontext()
            if is_tia:
                from tia.functional import keep_awake
                awake = keep_awake()
            with runtime_services(config, compiler_slots), awake:
                stopped = dispatch(pending, args.workers, work, accept, save, external_pid, external_finished)
            records, remaining, unfinished = collect_progress(output, tasks)
            if stopped or remaining or unfinished:
                raise RuntimeError('Generation stopped with uncompleted tasks')
            metadata['status'] = 'completed'
        except Exception as error:
            metadata.update(status='failed', error=str(error).replace(key, '[REDACTED]') if key else str(error))
            raise
        finally:
            # The adopted worker owns these files until its current task drains.
            if not owns_aggregate and external_pid:
                while process_alive(external_pid):
                    time.sleep(0.2)
                external_finished()
            if owns_aggregate:
                metadata['finished_at'] = base.now()
                base.write_json(output / 'manifest.json', metadata)
                base.write_json(output / 'summary.json', runner.summarize(
                    [records[t['id']] for t in tasks if t['id'] in records], len(tasks)))
                final = dict(status=metadata['status'], pid=os.getpid(), completed_tasks=len(records),
                             planned_tasks=len(tasks), active_tasks=[], updated_at=base.now(), error=metadata.get('error'))
                base.write_json(output / 'status.json', final)
                base.write_json(output / 'dispatch-status.json', final)


def register_sources(folder, manifest):
    experiment.verify_inputs(manifest)
    paths = dependency_files('tia' if manifest.get('platform') == 'tia-portal' else 'codesys')
    paths[experiment.relative(AGENT / 'start_parallel.ps1')] = base.sha256(AGENT / 'start_parallel.ps1')
    for name, digest in paths.items():
        if name in manifest['files']:
            continue
        target = folder / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        if base.sha256(target) != digest:
            raise ValueError('Source changed during snapshot: ' + name)
        manifest['files'][name] = digest
        manifest['snapshots'].append(dict(original=name, sha256=digest, snapshot=experiment.relative(target)))


def log_kind(folder, job, kind):
    logs = folder / 'logs' / job['id']
    candidate, number = kind, 1
    while any((logs / (candidate + suffix)).exists() for suffix in ('.json', '.stdout.log', '.stderr.log')):
        number += 1
        candidate = kind + '-%02d' % number
    return candidate


def generation_phase(folder, manifest, args):
    for job in manifest['jobs']:
        if 'generation' in job['stages']:
            continue
        try:
            experiment.verify_inputs(manifest)
            config = base.read_json(ROOT / job['config'])
            if job['planning_source']:
                source = ROOT / job['planning_source'] / 'manifest.json'
                if not source.exists() or base.read_json(source)['status'] != 'completed':
                    job['stages']['generation'] = dict(status='skipped', reason='Matching no-answer run did not complete')
                    continue
                runner.paired_source(config, Path(job['planning_source']))
            arguments = [sys.executable, '-B', str(Path(__file__).resolve()), '--config', job['config'],
                         '--run-id', job['run_id'], '--workers', str(args.workers),
                         '--compiler-workers', str(args.compiler_workers)]
            if manifest.get('platform') == 'tia-portal':
                arguments += ['--owner-batch', str(folder)]
            source = ROOT / job['source'] / 'manifest.json'
            if source.exists():
                arguments.append('--continue')
                previous = base.read_json(source)
                if process_alive(previous.get('pid')):
                    if previous['pid'] != args.adopt_pid:
                        raise RuntimeError('Unexpected active condition owner')
                    arguments += ['--adopt-pid', str(args.adopt_pid)]
            if job['planning_source']:
                arguments += ['--planning-source', job['planning_source']]
            timeout = len(job['task_ids']) * (config['generation_timeout_seconds'] * 4 +
                                            config['compiler_timeout_seconds'] * 3) + 600
            stage = experiment.run_stage(folder, job, log_kind(folder, job, 'generation'), arguments, timeout)
            job['stages']['generation'] = stage
            experiment.close_stopped_run(job, stage)
            if source.exists():
                job['stages']['context_audit'] = experiment.run_stage(folder, job, log_kind(folder, job, 'context-audit'),
                    [sys.executable, '-B', str(AGENT / 'audit.py'), '--run', job['source']], 300)
        except Exception as error:
            job['stages'].setdefault('generation', dict(status='failed', error=str(error)))
            job['stages']['condition_error'] = dict(status='failed', error=str(error))
        finally:
            base.write_json(folder / 'manifest.json', manifest)
            experiment.summarize(folder, manifest)


def run_batch(args):
    folder = (ROOT / args.batch).resolve()
    with experiment.worker_lock(folder):
        manifest = base.read_json(folder / 'manifest.json')
        if manifest.get('platform') == 'tia-portal':
            if args.compiler_workers != 1 or args.adopt_pid:
                raise ValueError('TIA requires one compiler slot without live adoption')
            tia_backend().assert_idle()
            dispatch_settings = dict(workers=args.workers, compiler_workers=1)
            if manifest['status'] != 'prepared' and manifest.get('dispatch') != dispatch_settings:
                raise ValueError('TIA continuation changed the frozen dispatch settings')
            manifest['dispatch'] = dispatch_settings
        if process_alive(manifest.get('pid')):
            raise RuntimeError('The previous batch owner is still active')
        if manifest['status'] != 'prepared' and not args.continue_run:
            raise ValueError('Use --continue for an existing batch')
        if any('functional' in job['stages'] for job in manifest['jobs']):
            raise ValueError('Continue generation before functional testing')
        register_sources(folder, manifest)
        manifest.update(status='running', pid=os.getpid(), generation_entrypoint=experiment.relative(Path(__file__).resolve()))
        manifest.setdefault('started_at', base.now())
        manifest.pop('finished_at', None)
        manifest.pop('error', None)
        base.write_json(folder / 'manifest.json', manifest)
        try:
            generation_phase(folder, manifest, args)
            experiment.functional_phase(folder, manifest)
            manifest['status'] = 'completed_with_errors' if any(
                stage['status'] != 'completed' for job in manifest['jobs'] for stage in job['stages'].values()) else 'completed'
        except Exception as error:
            manifest.update(status='failed', error=str(error))
            raise
        finally:
            manifest['finished_at'] = base.now()
            base.write_json(folder / 'manifest.json', manifest)
            experiment.summarize(folder, manifest)
            base.write_json(folder / 'status.json', dict(status=manifest['status'], pid=os.getpid(), updated_at=base.now(),
                                                       error=manifest.get('error')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--batch', type=Path)
    target.add_argument('--config')
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--planning-source', type=Path)
    parser.add_argument('--continue', dest='continue_run', action='store_true')
    parser.add_argument('--workers', type=int, choices=range(1, 11), default=8)
    parser.add_argument('--compiler-workers', type=int, choices=range(1, 3), default=2)
    parser.add_argument('--adopt-pid', type=int)
    parser.add_argument('--owner-batch', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    run_batch(args) if args.batch else run_condition(args)
