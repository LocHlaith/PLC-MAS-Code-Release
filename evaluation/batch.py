"""Run six ordered platform conditions, then assess their saved candidates."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import sys

from layout import condition_dir
from run import CREATE_NO_WINDOW, ROOT, now, read_json, sha256, write_json

CONFIGS = (
    'evaluation/config.codesys.gpt-6.1-sol.json',
    'evaluation/config.codesys.deepseek-v4-pro.json',
    'evaluation/config.codesys.kimi-k3.1-pro.json',
)


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def prepare(batch_id, compiler_qualification, functional_qualification, tasks=None,
            platform='codesys', bridge=None, credentials_file=None):
    if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?', batch_id):
        raise ValueError('Use a batch ID with alphanumeric ends and letters, digits, dots, underscores or hyphens')
    controls = {}
    for name, value in [('compiler', compiler_qualification), ('functional', functional_qualification)]:
        path = ROOT / value / 'qualification.json'
        if read_json(path)['status'] != 'pass':
            raise ValueError('Native qualification failed: ' + name)
        record = read_json(path)
        controls[name] = dict(status='pass', path=str(path.resolve()), sha256=sha256(path))
        if name == 'compiler' or platform == 'codesys':
            controls[name]['template_sha256'] = record['template_sha256']
    if platform == 'tia-portal':
        if not bridge or not credentials_file:
            raise ValueError('TIA requires a qualified runtime bridge and private credentials file')
        bridge, credentials_file = Path(bridge).resolve(), Path(credentials_file).resolve()
        if not credentials_file.is_file():
            raise FileNotFoundError(credentials_file)
        native = read_json(controls['functional']['path'])
        if native['bridge_sha256'] != sha256(bridge) or native['bridge_source_sha256'] != sha256(ROOT / 'evaluation/tia/StandardBridge.cs'):
            raise ValueError('Functional qualification does not match this native bridge')
    folder = ROOT / 'evaluation/batches' / batch_id
    if folder.exists():
        raise FileExistsError('Choose an unused batch ID')
    jobs = []
    # Build and check every path before creating the batch or any result directory.
    for visible in (False, True):
        visibility = 'visible' if visible else 'hidden'
        for original in CONFIGS:
            if platform == 'tia-portal':
                original = original.replace('config.codesys.', 'config.tia-portal.')
            config = read_json(ROOT / original)
            config['formal_specification_visible'] = visible
            config['results_directory'] = ('evaluation/results/codex-0.166.0/' + config['model']
                                           + '/reasoning-' + config['reasoning_effort']
                                           + '/formal-specification-' + visibility)
            run_id = 'generation'
            source = condition_dir(platform, config.get('results_directory')) / run_id
            functional = source.with_name('functional')
            if source.exists() or functional.exists():
                raise FileExistsError('Result directory already exists: ' + str(source))
            selected = [task['id'] for collection in config['collections']
                        for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')]
            if tasks:
                requested = tasks.split(',')
                if any(task_id not in selected for task_id in requested) or len(set(requested)) != len(requested):
                    raise ValueError('Unknown or duplicate task IDs')
                selected = requested
            jobs.append(dict(id=visibility + '-' + config['model'], model=config['model'],
                             formal_specification_visible=visible, original_config=original,
                             config=relative(folder / 'configs' / (visibility + '-' + config['model'] + '.json')),
                             settings=config, run_id=run_id, source=relative(source),
                             functional=relative(functional), task_ids=selected))
    folder.mkdir(parents=True)
    for job in jobs:
        write_json(ROOT / job['config'], job.pop('settings'))
        job['config_sha256'] = sha256(ROOT / job['config'])
    names = ['evaluation/batch.py', 'evaluation/run.py', 'evaluation/functional.py',
             'evaluation/functional_cases.py', 'evaluation/report.py',
             'datasets/EXECUTION_CONTRACT.md', 'datasets/FORMAL_SPECIFICATIONS.md',
             'datasets/curation/additional_cases.py', 'datasets/curation/formal_errata.py']
    names += ['datasets/' + collection + '/tasks.json' for collection in config['collections']]
    names += (['evaluation/tia/adapter.py', 'evaluation/tia/Bridge.cs',
               'evaluation/tia/functional.py', 'evaluation/tia/StandardBridge.cs',
               'evaluation/tia/harness.py', 'evaluation/tia/snapshot.py'] if platform == 'tia-portal' else
              ['evaluation/codesys/compile.py', 'evaluation/codesys/execute_tests.py'])
    manifest = dict(batch_id=batch_id, platform=platform, prepared_at=now(), status='prepared',
                    test_cases_visible=False, task_filter=tasks, jobs=jobs, qualifications=controls,
                    files={name: sha256(ROOT / name) for name in names})
    if platform == 'tia-portal':
        manifest['runtime'] = dict(bridge=str(bridge), bridge_sha256=sha256(bridge),
                                   credentials_file=str(credentials_file))
    write_json(folder / 'manifest.json', manifest)
    return folder


def run_stage(folder, job, kind, arguments):
    """A failed child process becomes evidence and cannot stop later jobs."""
    logs = folder / 'logs' / job['id']
    logs.mkdir(parents=True, exist_ok=True)
    result = dict(started_at=now(), command=[str(arg) for arg in arguments])
    write_json(folder / 'status.json', dict(status='running', phase=kind, job=job['id'],
                                          pid=os.getpid(), updated_at=now()))
    try:
        with open(logs / (kind + '.stdout.log'), 'wb') as out, open(logs / (kind + '.stderr.log'), 'wb') as err:
            child = subprocess.run(arguments, cwd=ROOT, stdout=out, stderr=err,
                                   creationflags=CREATE_NO_WINDOW)
        result.update(exit_code=child.returncode, status='completed' if child.returncode == 0 else 'failed')
    except Exception as error:
        result.update(status='failed', error=str(error))
    result['finished_at'] = now()
    write_json(logs / (kind + '.json'), result)
    return result


def close_stopped_run(job, stage):
    path = ROOT / job['source'] / 'manifest.json'
    if path.exists():
        manifest = read_json(path)
        if manifest['status'] == 'running':
            manifest.update(status='failed', finished_at=now(),
                            error='Generation process exited without finalizing its manifest',
                            worker_exit_code=stage.get('exit_code'))
            write_json(path, manifest)
            write_json(path.parent / 'status.json', dict(status='failed', updated_at=now(),
                                                        error=manifest['error']))


def summarize_batch(folder, manifest):
    rows = []
    for job in manifest['jobs']:
        source, functional = ROOT / job['source'], ROOT / job['functional']
        generated = read_json(source / 'summary.json') if (source / 'summary.json').exists() else {}
        if (functional / 'tasks.json').exists():
            observed = read_json(functional / 'tasks.json')
        else:
            observed = read_json(functional / 'summary.json').get('tasks', []) if (functional / 'summary.json').exists() else []
        cases = [case for task in observed for case in task['cases']]
        assessed = [case for case in cases if case['status'] in ('pass', 'fail')]
        complete = [task for task in observed if task['cases'] and all(case['status'] in ('pass', 'fail') for case in task['cases'])]
        rows.append(dict(id=job['id'], model=job['model'],
                         formal_specification_visible=job['formal_specification_visible'],
                         planned_tasks=len(job['task_ids']), recorded_tasks=generated.get('completed_tasks', 0),
                         compiled_tasks=generated.get('final_compile_passes', 0),
                         assessed_tasks=len(complete), passed_tasks=sum(all(case['status'] == 'pass' for case in task['cases']) for task in complete),
                         planned_cases=10 * len(job['task_ids']), assessed_cases=len(assessed),
                         passed_cases=sum(case['status'] == 'pass' for case in assessed),
                         stages=job.get('stages', {}), generation=job['source'], functional=job['functional']))
    write_json(folder / 'summary.json', dict(status=manifest['status'], conditions=rows))
    title = 'TIA Portal' if manifest.get('platform') == 'tia-portal' else 'CODESYS'
    lines = ['# ' + title + ' experiment batch', '',
             'Each condition uses Codex CLI 0.166.0 with one initial candidate and at most two compiler-guided repairs. '
             'Hidden and visible conditions use the same questions, invocation environment and native compiler template. '
             'Visible conditions additionally receive the task contract and shared predicate semantics. '
             'Acceptance cases remain private. Functional evaluation starts after all six generation conditions terminate.', '',
             '| Specification | Model | Recorded / planned tasks | Compiled | Passed / assessed / planned cases | Passed / assessed tasks |',
             '| --- | --- | ---: | ---: | ---: | ---: |']
    for row in rows:
        visibility = 'visible' if row['formal_specification_visible'] else 'hidden'
        lines.append(f"| {visibility} | {row['model']} | {row['recorded_tasks']} / {row['planned_tasks']} | {row['compiled_tasks']} | {row['passed_cases']} / {row['assessed_cases']} / {row['planned_cases']} | {row['passed_tasks']} / {row['assessed_tasks']} |")
    lines += ['', 'Unassessed cases include missing candidates, compilation failures and execution errors. '
              'Pass rates retain every planned case in the denominator. '
              'A failed model or child process does not stop subsequent conditions. '
              'Per-condition process outcomes and log paths are recorded in [summary.json](summary.json).', '']
    (folder / 'report.md').write_text('\n'.join(lines), encoding='utf-8')


@contextmanager
def worker_lock(folder):
    import msvcrt
    with open(folder / 'worker.lock', 'a+b') as stream:
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def run_batch(folder):
    folder = (ROOT / folder).resolve()
    with worker_lock(folder):
        manifest = read_json(folder / 'manifest.json')
        if manifest['status'] != 'prepared':
            raise ValueError('This batch has already been started')
        for name, expected in manifest['files'].items():
            if sha256(ROOT / name) != expected:
                raise ValueError('Batch source changed after preparation: ' + name)
        platform = manifest.get('platform', 'codesys')
        if platform == 'tia-portal' and sha256(manifest['runtime']['bridge']) != manifest['runtime']['bridge_sha256']:
            raise ValueError('Native bridge changed after preparation')
        for control in manifest['qualifications'].values():
            if 'path' in control and sha256(control['path']) != control['sha256']:
                raise ValueError('Native qualification changed after preparation')
        for job in manifest['jobs']:
            if sha256(ROOT / job['config']) != job['config_sha256']:
                raise ValueError('Condition configuration changed')
            config = read_json(ROOT / job['config'])
            for record in manifest['qualifications'].values():
                template = config['tia_template'] if platform == 'tia-portal' else config['codesys_template']
                if 'template_sha256' in record and sha256(ROOT / template) != record['template_sha256']:
                    raise ValueError('Compiler template differs from the qualified template')
        manifest.update(status='running', started_at=now(), pid=os.getpid())
        write_json(folder / 'manifest.json', manifest)
        try:
            for job in manifest['jobs']:
                arguments = [sys.executable, '-B', str(ROOT / 'evaluation/run.py'),
                             '--config', job['config'], '--run-id', job['run_id']]
                if manifest['task_filter']:
                    arguments += ['--tasks', manifest['task_filter']]
                stage = run_stage(folder, job, 'generation', arguments)
                job['stages'] = dict(generation=stage)
                close_stopped_run(job, stage)
                write_json(folder / 'manifest.json', manifest)
                summarize_batch(folder, manifest)
            # No acceptance feedback is produced until all generation conditions finish.
            for name, expected in manifest['files'].items():
                if sha256(ROOT / name) != expected:
                    raise ValueError('Batch input changed during generation: ' + name)
            for job in manifest['jobs']:
                source = ROOT / job['source']
                generation_manifest = source / 'manifest.json'
                if not generation_manifest.exists():
                    job['stages']['functional'] = dict(status='skipped', reason='No generation manifest')
                else:
                    entry = 'evaluation/tia/functional.py' if platform == 'tia-portal' else 'evaluation/functional.py'
                    arguments = [sys.executable, '-B', str(ROOT / entry),
                                 '--run', job['source'], '--output', job['functional'], '--allow-partial']
                    if platform == 'tia-portal':
                        arguments += ['--keep-going', '--bridge', manifest['runtime']['bridge'],
                                      '--credentials-file', manifest['runtime']['credentials_file'],
                                      '--qualification', manifest['qualifications']['functional']['path']]
                    job['stages']['functional'] = run_stage(folder, job, 'functional', arguments)
                    native_manifest = ROOT / job['functional'] / 'manifest.json'
                    if job['stages']['functional']['status'] == 'completed' and native_manifest.exists():
                        if read_json(native_manifest)['status'] != 'completed':
                            job['stages']['functional'].update(status='failed', reason='Native execution did not complete')
                    if read_json(generation_manifest)['status'] == 'completed' and job['stages']['functional']['status'] == 'completed':
                        arguments = [sys.executable, '-B', str(ROOT / 'evaluation/report.py'),
                                     '--platform', platform, '--agent-directory', job['source'],
                                     '--functional-directory', job['functional']]
                        job['stages']['report'] = run_stage(folder, job, 'report', arguments)
                        if job['stages']['report']['status'] == 'completed':
                            job['stages']['report_check'] = run_stage(folder, job, 'report-check', arguments + ['--check'])
                write_json(folder / 'manifest.json', manifest)
                summarize_batch(folder, manifest)
            failed = any(stage['status'] != 'completed' for job in manifest['jobs'] for stage in job['stages'].values())
            manifest['status'] = 'completed_with_errors' if failed else 'completed'
        except Exception as error:
            manifest.update(status='failed', error=str(error))
            raise
        finally:
            manifest['finished_at'] = now()
            write_json(folder / 'manifest.json', manifest)
            summarize_batch(folder, manifest)
            write_json(folder / 'status.json', dict(status=manifest['status'], pid=os.getpid(),
                                                   updated_at=now(), error=manifest.get('error')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare', action='store_true')
    action.add_argument('--batch', type=Path)
    parser.add_argument('--batch-id')
    parser.add_argument('--compiler-qualification')
    parser.add_argument('--functional-qualification')
    parser.add_argument('--platform', choices=('codesys', 'tia-portal'), default='codesys')
    parser.add_argument('--bridge')
    parser.add_argument('--credentials-file')
    parser.add_argument('--tasks', help='Optional qualification subset; omit for all 50 tasks')
    args = parser.parse_args()
    if args.prepare:
        if not all((args.batch_id, args.compiler_qualification, args.functional_qualification)):
            parser.error('Preparation requires a batch ID and both native qualification directories')
        print(relative(prepare(args.batch_id, args.compiler_qualification, args.functional_qualification, args.tasks,
                               args.platform, args.bridge, args.credentials_file)))
    else:
        platform = read_json(ROOT / args.batch / 'manifest.json').get('platform', 'codesys')
        if platform == 'tia-portal':
            from tia.functional import keep_awake
            with keep_awake():
                run_batch(args.batch)
        else:
            run_batch(args.batch)


if __name__ == '__main__':
    main()
