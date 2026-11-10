"""Bound concurrent TIA model calls while serializing native compiler access.

Use only for a newly frozen condition. Existing serial conditions keep their
original entry point and resume protocol. Functional evaluation remains serial.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path
import sys
import threading
import shutil
from types import FunctionType, SimpleNamespace

_spec = importlib.util.spec_from_file_location('_compile_v1_tia_runner', Path(__file__).with_name('runner.py'))
runner = sys.modules.get(_spec.name)
if runner is None:
    runner = importlib.util.module_from_spec(_spec)
    sys.modules[_spec.name] = runner
    _spec.loader.exec_module(runner)
base, ROOT = runner.baseline, runner.ROOT
engine = runner.load_parent('parallel')


def assert_idle():
    qualification = runner.load_module('_compile_v1_tia_qualification', runner.TIA / 'qualify.py')
    # A development worktree must also respect batches in the primary checkout.
    lines = base.command_output(['git', 'worktree', 'list', '--porcelain']).splitlines()
    roots = {ROOT, *(Path(line[9:]) for line in lines if line.startswith('worktree '))}
    for root in roots:
        qualification.assert_tia_idle(root)


def run_task(task, output, config, key, generate, slots, update):
    from functional import simulator_lock

    def compile_tia(solution, native_output, settings):
        # The shared task loop names its native directory codesys. Translate
        # only that boundary, leaving candidates and compiler feedback intact.
        with simulator_lock():
            return base.compile_solution(solution, native_output.with_name('tia'), settings)

    facade = SimpleNamespace(**dict(vars(base), compile_solution=compile_tia))
    function = engine.run_task
    bound = FunctionType(function.__code__, dict(function.__globals__, base=facade),
                         function.__name__, function.__defaults__, function.__closure__)
    return bound(task, output, config, key, generate, slots, update)


def condition_metadata(config, path, tasks, authentication, workers):
    names = ['evaluation/run.py', 'evaluation/layout.py', 'evaluation/solution.schema.json',
             'evaluation/tia/adapter.py', 'evaluation/tia/Bridge.cs',
             base.provider_config(config), 'datasets/EXECUTION_CONTRACT.md',
             'datasets/FORMAL_SPECIFICATIONS.md', config['platform_context'], str(path)]
    names += ['datasets/' + c + '/tasks.json' for c in config['collections']]
    names += [p.relative_to(ROOT).as_posix() for p in (ROOT / config['tia_template']).parent.rglob('*') if p.is_file()]
    if config.get('authentication') != 'chatgpt':
        names.append(base.model_catalog(config))
    files = {n: base.sha256(ROOT / n) for n in names}
    files.update(runner.agent_files())
    from tia.adapter import build_bridge
    api = Path(config['tia_api_directory'])
    return dict(agent=runner.AGENT_ID, platform='tia', status='running', pid=os.getpid(),
                started_at=base.now(), config=config, task_ids=[t['id'] for t in tasks], files=files,
                codex_version=config['codex_version'], codex_sha256=base.sha256(config['codex_executable']),
                codex_source_revision=config['source_revision'], authentication_method=authentication,
                project_revision=base.command_output(['git', 'rev-parse', 'HEAD']), python_version=sys.version,
                tia_bridge_sha256=base.sha256(build_bridge(config)),
                tia_api_sha256={n: base.sha256(api / n) for n in ('Siemens.Engineering.Base.dll', 'Siemens.Engineering.Step7.dll')},
                workers=workers, compiler_workers=1, repetitions=1,
                formal_specification_visible=config.get('formal_specification_visible', False), test_cases_visible=False,
                context_policy='Public TIA dialect context and same-task compiler feedback; independent ephemeral calls.',
                first_attempt_policy='One model call before the initial native compile; no hidden candidate compilation.')


def archive_continuation(output, original, metadata, records):
    """Preserve prior controller evidence before rewriting aggregate status."""
    operations = output / 'operations'
    index = 1
    while (operations / ('continuation-%02d' % index)).exists():
        index += 1
    archive = operations / ('continuation-%02d' % index)
    archive.mkdir(parents=True, exist_ok=False)
    for name in ('manifest.json', 'status.json', 'summary.json', 'context-audit.json'):
        if (output / name).exists():
            shutil.copyfile(output / name, archive / name)
    event = dict(archive=archive.relative_to(output).as_posix(), resumed_at=base.now(),
                 previous_manifest_sha256=base.sha256(archive / 'manifest.json'),
                 retained_result_sha256={task_id: base.sha256(output / task_id / 'result.json') for task_id in records},
                 policy='Retain terminal tasks and block unfinished invocations; schedule only unstarted tasks.')
    metadata['continuations'] = [*original.get('continuations', []), event]
    base.write_json(archive / 'continuation.json', event)


def run(args):
    config = base.read_json(ROOT / args.config)
    runner.check_config(config)
    if not 1 <= args.workers <= 10:
        raise ValueError('Use between one and ten model workers')
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.run_id):
        raise ValueError('Invalid run ID')
    output = ROOT / config['results_directory'] / 'tia-portal' / args.run_id
    original = base.read_json(output / 'manifest.json') if output.exists() else None
    if original:
        if not args.continue_run:
            raise FileExistsError('Use --continue for a stopped parallel condition')
        if engine.process_alive(original.get('pid')):
            raise RuntimeError('The previous condition worker is still alive')
        if 'workers' not in original:
            raise ValueError('Resume serial runs with their original serial entry point')
    assert_idle()
    authentication = base.preflight(config)
    tasks = [t for c in config['collections'] for t in base.read_json(ROOT / 'datasets' / c / 'tasks.json')]
    if args.tasks:
        selected, by_id = args.tasks.split(','), {t['id']: t for t in tasks}
        if len(selected) != len(set(selected)):
            raise ValueError('Task IDs must be unique')
        tasks = [by_id[i] for i in selected]
    if not tasks:
        raise ValueError('No tasks selected')
    output.mkdir(parents=True, exist_ok=True)
    with engine.experiment.worker_lock(output):
        metadata = condition_metadata(config, args.config, tasks, authentication, args.workers)
        if original:
            for field in ('config', 'task_ids', 'files', 'workers', 'compiler_workers', 'codex_sha256',
                          'tia_bridge_sha256', 'tia_api_sha256', 'authentication_method'):
                if original[field] != metadata[field]:
                    raise ValueError('Continuation changed a frozen condition: ' + field)
            metadata.update(started_at=original['started_at'], project_revision=original['project_revision'])
        records, pending, unfinished = engine.collect_progress(output, tasks)
        if unfinished:
            raise RuntimeError('Inspect unfinished tasks before resuming; retained without reissue: ' + ', '.join(unfinished))
        if original and original['status'] == 'completed' and not pending:
            return
        key = None if config.get('authentication') == 'chatgpt' else base.load_key(config)
        if original:
            archive_continuation(output, original, metadata, records)
        progress = engine.Progress(output, tasks, records)
        slots = threading.BoundedSemaphore(1)
        generate = runner.make_generator(base.generate)
        base.write_json(output / 'manifest.json', metadata)
        progress.save()

        def work(task):
            for name, digest in metadata['files'].items():
                if base.sha256(ROOT / name) != digest:
                    raise ValueError('Frozen input changed: ' + name)
            return run_task(task, output, config, key, generate, slots, progress.update)

        try:
            from tia.functional import keep_awake
            with engine.account_environment(config), keep_awake():
                stopped = engine.dispatch(pending, args.workers, work, progress.save)
            if stopped:
                raise RuntimeError('Stopped after three consecutive infrastructure errors')
            metadata['status'] = 'completed'
        except Exception as error:
            metadata.update(status='failed', error=str(error).replace(key, '[REDACTED]') if key else str(error))
            raise
        finally:
            metadata['finished_at'] = base.now()
            base.write_json(output / 'manifest.json', metadata)
            base.write_json(output / 'status.json', dict(status=metadata['status'], pid=os.getpid(),
                completed_tasks=len(records), planned_tasks=len(tasks), active_tasks=[], updated_at=base.now(), error=metadata.get('error')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--tasks')
    parser.add_argument('--workers', type=int, default=4, choices=range(1, 11))
    parser.add_argument('--continue', dest='continue_run', action='store_true')
    run(parser.parse_args())
