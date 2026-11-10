"""Freeze and run six CODESYS conditions, followed by private functional tests."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys

from context import AGENT, AGENT_ID, ROOT
from runner import agent_files, check_config

sys.path.insert(0, str(ROOT / 'evaluation'))
from batch import close_stopped_run, worker_lock
from run import execute, model_catalog, now, provider_config, read_json, sha256, write_json

MODELS = ('gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro')


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def prepare(batch_id, qualification_root):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*[A-Za-z0-9]', batch_id):
        raise ValueError('Use a descriptive alphanumeric batch ID')
    folder = ROOT / 'evaluation/batches' / batch_id
    if folder.exists():
        raise FileExistsError('Choose an unused batch ID')
    qualifications = {}
    for name in ('compiler', 'functional', 'dialect'):
        path = ROOT / qualification_root / name / 'qualification.json'
        record = read_json(path)
        if record['status'] != 'pass':
            raise ValueError('Native qualification failed: ' + name)
        qualifications[name] = dict(path=relative(path), sha256=sha256(path),
                                    template_sha256=record['template_sha256'])
    files = agent_files()
    for pattern in ('evaluation/*.py', 'evaluation/codesys/*.py', 'datasets/curation/*.py'):
        files.update({relative(path): sha256(path) for path in ROOT.glob(pattern)})
    jobs = []
    for visible in (False, True):
        visibility = 'visible' if visible else 'hidden'
        for model in MODELS:
            original = AGENT / 'configs' / (model + '.json')
            config = read_json(original)
            config.update(formal_specification_visible=visible, agent_files=agent_files())
            config['results_directory'] = ('evaluation/results/' + AGENT_ID + '/' + model +
                                           '/reasoning-' + config['reasoning_effort'] +
                                           '/formal-specification-' + visibility)
            check_config(config)
            template_hash = sha256(ROOT / config['codesys_template'])
            if any(item['template_sha256'] != template_hash for item in qualifications.values()):
                raise ValueError('The selected template differs from a qualified template')
            source = ROOT / config['results_directory'] / 'codesys/generation'
            functional = source.with_name('functional')
            if source.exists() or functional.exists():
                raise FileExistsError('Result directory exists: ' + str(source))
            ids = [task['id'] for collection in config['collections']
                   for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')]
            if len(ids) != 50 or len(set(ids)) != 50:
                raise ValueError('Expected 50 distinct tasks per condition')
            config_path = folder / 'configs' / (visibility + '-' + model + '.json')
            job = dict(id=visibility + '-' + model, model=model, task_ids=ids,
                       formal_specification_visible=visible, config=relative(config_path),
                       source=relative(source), functional=relative(functional),
                       settings=config, stages={})
            jobs.append(job)
            names = [provider_config(config), config['platform_context'], config['codesys_template'],
                     'evaluation/solution.schema.json', 'datasets/EXECUTION_CONTRACT.md',
                     'datasets/FORMAL_SPECIFICATIONS.md']
            names += ['datasets/' + collection + '/tasks.json' for collection in config['collections']]
            if config.get('authentication') != 'chatgpt':
                names.append(model_catalog(config))
            files.update({name: sha256(ROOT / name) for name in names})
    folder.mkdir(parents=True)
    for job in jobs:
        write_json(ROOT / job['config'], job.pop('settings'))
        files[job['config']] = sha256(ROOT / job['config'])
    snapshots = []
    for name, digest in sorted(files.items()):
        target = folder / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        if sha256(target) != digest:
            raise ValueError('Input changed during snapshot: ' + name)
        snapshots.append(dict(original=name, sha256=digest, snapshot=relative(target)))
    manifest = dict(batch_id=batch_id, agent=AGENT_ID, status='prepared', prepared_at=now(),
                    jobs=jobs, qualifications=qualifications, files=files, snapshots=snapshots,
                    test_cases_visible=False, functional_contract_profile='current',
                    generation_entrypoint=relative(AGENT / 'runner.py'),
                    first_attempt_policy='One model call and the first submitted artifact; no pre-compilation repair',
                    specification_note='Current contracts include E001/E002 for CP-008 and CP-009; all 50 public questions match the baseline.')
    write_json(folder / 'manifest.json', manifest)
    summarize(folder, manifest)
    return folder


def verify_inputs(manifest):
    for name, digest in manifest['files'].items():
        if sha256(ROOT / name) != digest:
            raise ValueError('Frozen input changed: ' + name)
    for record in manifest['qualifications'].values():
        if sha256(ROOT / record['path']) != record['sha256']:
            raise ValueError('Qualification record changed')


def run_stage(folder, job, kind, arguments, timeout):
    logs = folder / 'logs' / job['id']
    logs.mkdir(parents=True, exist_ok=True)
    write_json(folder / 'status.json', dict(status='running', phase=kind, job=job['id'],
                                          pid=os.getpid(), updated_at=now()))
    result = dict(started_at=now(), command=[str(arg) for arg in arguments], timeout_seconds=timeout)
    try:
        process = execute(arguments, ROOT, os.environ.copy(), logs / (kind + '.stdout.log'),
                          logs / (kind + '.stderr.log'), timeout)
        result.update(process=process, exit_code=process['exit_code'],
                      status='completed' if process['status'] == 'completed' else 'failed')
    except Exception as error:
        result.update(status='failed', error=str(error))
    result['finished_at'] = now()
    write_json(logs / (kind + '.json'), result)
    return result


def summarize(folder, manifest):
    rows = []
    for job in manifest['jobs']:
        path = ROOT / job['source'] / 'summary.json'
        generated = read_json(path) if path.exists() else {}
        path = ROOT / job['functional'] / 'tasks.json'
        if path.exists():
            observed = read_json(path)
        else:
            path = ROOT / job['functional'] / 'summary.json'
            observed = read_json(path).get('tasks', []) if path.exists() else []
        cases = [case for task in observed for case in task['cases']]
        assessed = [case for case in cases if case['status'] in ('pass', 'fail')]
        planned = len(job['task_ids'])
        row = dict(id=job['id'], model=job['model'], specification='visible' if job['formal_specification_visible'] else 'hidden',
                   planned_tasks=planned, recorded_tasks=generated.get('completed_tasks', 0),
                   first_compile_passes=generated.get('first_compile_passes', 0),
                   final_compile_passes=generated.get('final_compile_passes', 0),
                   first_compile_rate_all_tasks=generated.get('first_compile_rate_all_tasks'),
                   repair_attempts=generated.get('repair_attempts', 0),
                   token_usage=generated.get('token_usage'),
                   planned_cases=10 * planned, assessed_cases=len(assessed),
                   passed_cases=sum(c['status'] == 'pass' for c in assessed),
                   passed_tasks=sum(bool(t['cases']) and all(c['status'] == 'pass' for c in t['cases']) for t in observed),
                   stages=job['stages'], generation=job['source'], functional=job['functional'])
        rows.append(row)
    write_json(folder / 'summary.json', dict(agent=AGENT_ID, status=manifest['status'], conditions=rows))
    lines = ['# CODESYS compiler-context experiment', '',
             'Status: ' + manifest['status'] + '. Six conditions each contain 50 tasks and 500 private cases. '
             'Each task allows one initial model call and at most two compiler-guided repairs. '
             'The first-attempt measure uses attempt 00, including artifact errors. '
             'Missing observations remain unmeasured. Functional tests begin after all six generation processes terminate.', '',
             '| Specification | Model | Recorded / planned tasks | Initial / final compilation | Repairs | Passed / assessed / planned cases | Passed / planned tasks |',
             '| --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for row in rows:
        lines.append(f"| {row['specification']} | {row['model']} | {row['recorded_tasks']} / {row['planned_tasks']} | "
                     f"{row['first_compile_passes']} / {row['final_compile_passes']} | {row['repair_attempts']} | "
                     f"{row['passed_cases']} / {row['assessed_cases']} / {row['planned_cases']} | {row['passed_tasks']} / {row['planned_tasks']} |")
    lines += ['', manifest['specification_note'], '',
              'All 50 tasks remain in the denominator, including unsupported platform interfaces. '
              'One run per condition provides a descriptive comparison. The method was developed using baseline diagnostic categories; '
              'the comparison is an in-sample optimization experiment.', '',
              'Configuration, frozen input hashes, qualification records and process outcomes are in '
              '[manifest.json](manifest.json) and [summary.json](summary.json). '
              'Per-condition context-audit.json files reconstruct all saved prompts and inspect tool events. '
              'Generation and functional reports are written after successful condition completion.', '']
    (folder / 'report.md').write_text('\n'.join(lines), encoding='utf-8')


def generation_phase(folder, manifest):
    for job in manifest['jobs']:
        try:
            verify_inputs(manifest)
            config = read_json(ROOT / job['config'])
            timeout = len(job['task_ids']) * (config['max_repairs'] + 1) * (
                config['generation_timeout_seconds'] + config['compiler_timeout_seconds']) + 600
            arguments = [sys.executable, '-B', str(AGENT / 'runner.py'), '--config', job['config'], '--run-id', 'generation']
            stage = run_stage(folder, job, 'generation', arguments, timeout)
            job['stages']['generation'] = stage
            close_stopped_run(job, stage)
            if (ROOT / job['source'] / 'manifest.json').exists():
                job['stages']['context_audit'] = run_stage(folder, job, 'context-audit',
                    [sys.executable, '-B', str(AGENT / 'audit.py'), '--run', job['source']], 300)
        except Exception as error:
            job['stages'].setdefault('generation', dict(status='failed', error=str(error)))
            job['stages']['condition_error'] = dict(status='failed', error=str(error))
        write_json(folder / 'manifest.json', manifest)
        summarize(folder, manifest)


def functional_phase(folder, manifest):
    for job in manifest['jobs']:
        try:
            verify_inputs(manifest)
            source = ROOT / job['source'] / 'manifest.json'
            if not source.exists():
                job['stages']['functional'] = dict(status='skipped', reason='No generation manifest')
            else:
                arguments = [sys.executable, '-B', str(ROOT / 'evaluation/functional.py'),
                             '--run', job['source'], '--output', job['functional'], '--allow-partial',
                             '--contract-profile', manifest['functional_contract_profile']]
                job['stages']['functional'] = run_stage(folder, job, 'functional', arguments, 50 * 600 + 600)
                if read_json(source)['status'] == 'completed' and job['stages']['functional']['status'] == 'completed':
                    arguments = [sys.executable, '-B', str(ROOT / 'evaluation/report.py'), '--platform', 'codesys',
                                 '--agent-directory', job['source'], '--functional-directory', job['functional']]
                    job['stages']['report'] = run_stage(folder, job, 'report', arguments, 300)
                    if job['stages']['report']['status'] == 'completed':
                        job['stages']['report_check'] = run_stage(folder, job, 'report-check', arguments + ['--check'], 300)
        except Exception as error:
            job['stages']['functional_error'] = dict(status='failed', error=str(error))
        write_json(folder / 'manifest.json', manifest)
        summarize(folder, manifest)


def run_batch(folder):
    folder = (ROOT / folder).resolve()
    with worker_lock(folder):
        manifest = read_json(folder / 'manifest.json')
        if manifest['status'] != 'prepared':
            raise ValueError('This batch has already started')
        verify_inputs(manifest)
        manifest.update(status='running', started_at=now(), pid=os.getpid())
        write_json(folder / 'manifest.json', manifest)
        try:
            generation_phase(folder, manifest)
            functional_phase(folder, manifest)
            failures = any(stage['status'] != 'completed' for job in manifest['jobs'] for stage in job['stages'].values())
            manifest['status'] = 'completed_with_errors' if failures else 'completed'
        except Exception as error:
            manifest.update(status='failed', error=str(error))
            raise
        finally:
            manifest['finished_at'] = now()
            write_json(folder / 'manifest.json', manifest)
            summarize(folder, manifest)
            write_json(folder / 'status.json', dict(status=manifest['status'], pid=os.getpid(),
                                                    updated_at=now(), error=manifest.get('error')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare', action='store_true')
    action.add_argument('--batch', type=Path)
    parser.add_argument('--batch-id', default=AGENT_ID + '-codesys-specification-visibility')
    parser.add_argument('--qualification-root', default='evaluation/qualification/' + AGENT_ID)
    args = parser.parse_args()
    if args.prepare:
        print(relative(prepare(args.batch_id, args.qualification_root)))
    else:
        run_batch(args.batch)
