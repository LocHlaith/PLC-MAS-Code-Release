"""Run six paired CODESYS clarification conditions, then private functional tests."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import sys

from common import AGENT, AGENT_ID, ROOT, baseline, dependency_files
from clarification import BANK
from runner import check_config, paired_source
from batch import close_stopped_run, worker_lock

MODELS = ('gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro')
read_json, write_json, sha256, now = baseline.read_json, baseline.write_json, baseline.sha256, baseline.now


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def prepare(batch_id, qualification_root, run_id='generation', platform='codesys', bridge=None, credentials_file=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*[A-Za-z0-9]', batch_id):
        raise ValueError('Use a descriptive alphanumeric batch ID')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', run_id):
        raise ValueError('Run ID must use letters, digits, underscores or hyphens')
    folder = ROOT / 'evaluation/batches' / batch_id
    if folder.exists():
        raise FileExistsError('Choose an unused batch ID')
    is_tia = platform == 'tia'
    runtime = None
    if is_tia:
        if not bridge or not credentials_file:
            raise ValueError('TIA requires a qualified bridge and private credentials')
        bridge, credentials_file = Path(bridge).resolve(), Path(credentials_file).resolve()
        if credentials_file.is_relative_to(ROOT.resolve()) or not credentials_file.is_file() or not credentials_file.stat().st_size:
            raise ValueError('Keep nonempty runtime credentials outside the repository')
        runtime = dict(bridge=str(bridge), bridge_sha256=sha256(bridge), credentials_file=str(credentials_file))
    qualifications = {}
    for name in ('compiler', 'functional', 'dialect'):
        path = ROOT / qualification_root / name / 'qualification.json'
        record = read_json(path)
        if record['status'] != 'pass':
            raise ValueError('Native qualification failed: ' + name)
        qualifications[name] = dict(path=relative(path), sha256=sha256(path))
        if is_tia and name == 'functional':
            if (record['bridge_sha256'] != runtime['bridge_sha256'] or
                    record['bridge_source_sha256'] != sha256(ROOT / 'evaluation/tia/StandardBridge.cs')):
                raise ValueError('TIA functional bridge differs from qualification')
        else:
            qualifications[name]['template_sha256'] = record['template_sha256']
    files = dependency_files(platform)
    for pattern in ('evaluation/*.py', 'evaluation/' + platform + '/*.py', 'datasets/curation/*.py'):
        files.update({relative(path): sha256(path) for path in ROOT.glob(pattern)})
    for path in (BANK, BANK.with_name('build_bank.py'), AGENT / 'start.ps1'):
        files[relative(path)] = sha256(path)
    jobs, sources = [], {}
    for policy in ('no_answer', 'answered'):
        for model in MODELS:
            config_path = (AGENT / 'tia' if is_tia else AGENT) / 'configs' / (policy.replace('_', '-') + '-' + model + '.json')
            config = read_json(config_path)
            check_config(config)
            if config['model'] != model or config['clarification_policy'] != policy:
                raise ValueError('Condition name and configuration disagree')
            if config.get('platform', 'codesys') != platform:
                raise ValueError('Configuration targets a different platform')
            template_hash = sha256(ROOT / config[platform + '_template'])
            if any(item.get('template_sha256', template_hash) != template_hash for item in qualifications.values()):
                raise ValueError('The selected template differs from a qualified template')
            source = ROOT / config['results_directory'] / ('tia-portal' if is_tia else 'codesys') / run_id
            functional = source.with_name('functional' if run_id == 'generation' else run_id + '-functional')
            if source.exists() or functional.exists():
                raise FileExistsError('Result directory exists: ' + str(source))
            tasks = [task for collection in config['collections']
                     for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')]
            ids = [task['id'] for task in tasks]
            if len(ids) != 50 or len(set(ids)) != 50:
                raise ValueError('Expected 50 distinct tasks per condition')
            job = dict(id=policy.replace('_', '-') + '-' + model, model=model, task_ids=ids,
                       planned_cases=sum(len(t['formal_specification']['test_cases']) for t in tasks),
                       clarification_policy=policy, formal_specification_visible=False,
                       config=relative(config_path), source=relative(source), functional=relative(functional),
                       run_id=run_id, planning_source=sources.get(model), stages={})
            if policy == 'no_answer':
                sources[model] = relative(source)
            else:
                other = read_json(ROOT / next(j['config'] for j in jobs if j['source'] == sources[model]))
                excluded = {'clarification_policy', 'results_directory'}
                if {k: v for k, v in config.items() if k not in excluded} != {
                        k: v for k, v in other.items() if k not in excluded}:
                    raise ValueError('Paired conditions differ beyond answer availability')
            jobs.append(job)
            names = [baseline.provider_config(config), config[platform + '_template']]
            if is_tia:
                names += [relative(p) for p in (ROOT / config['tia_template']).parent.rglob('*') if p.is_file()]
            names += ['datasets/' + collection + '/tasks.json' for collection in config['collections']]
            if config.get('authentication') != 'chatgpt':
                names.append(baseline.model_catalog(config))
            files.update({name: sha256(ROOT / name) for name in names})
    folder.mkdir(parents=True)
    snapshots = []
    for name, digest in sorted(files.items()):
        target = folder / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        if sha256(target) != digest:
            raise ValueError('Input changed during snapshot: ' + name)
        snapshots.append(dict(original=name, sha256=digest, snapshot=relative(target)))
    manifest = dict(batch_id=batch_id, agent=AGENT_ID, platform='tia-portal' if is_tia else 'codesys', status='prepared',
                    prepared_at=now(), jobs=jobs, qualifications=qualifications, files=files, snapshots=snapshots,
                    formal_specification_visible=False, test_cases_visible=False,
                    functional_contract_profile='current', generation_entrypoint=relative(AGENT / 'runner.py'),
                    authentication_policy='Reuse the existing ChatGPT account cache without logout.',
                    pairing_policy='Reuse only pre-answer planner evidence from the completed matching no-answer condition.',
                    failure_policy='Continue after a failed child; skip an answered condition whose matching planner source is incomplete.',
                    first_attempt_policy='One shared planner call, followed by attempt-00 code submission; at most two compiler repairs.')
    if is_tia:
        manifest['runtime'] = runtime
    write_json(folder / 'manifest.json', manifest)
    summarize(folder, manifest)
    return folder


def verify_inputs(manifest):
    if manifest.get('platform') == 'tia-portal' and sha256(manifest['runtime']['bridge']) != manifest['runtime']['bridge_sha256']:
        raise ValueError('Qualified TIA bridge changed')
    for name, digest in manifest['files'].items():
        if sha256(ROOT / name) != digest:
            raise ValueError('Frozen input changed: ' + name)
    for record in manifest['qualifications'].values():
        if sha256(ROOT / record['path']) != record['sha256']:
            raise ValueError('Qualification record changed')


def run_stage(folder, job, kind, arguments, timeout):
    if '/tia-portal/' in job.get('source', '') and '-S' not in arguments:
        arguments = [arguments[0], '-S', *arguments[1:]]
    logs = folder / 'logs' / job['id']
    logs.mkdir(parents=True, exist_ok=True)
    write_json(folder / 'status.json', dict(status='running', phase=kind, job=job['id'],
                                          pid=os.getpid(), updated_at=now()))
    result = dict(started_at=now(), command=[str(arg) for arg in arguments], timeout_seconds=timeout)
    try:
        process = baseline.execute(arguments, ROOT, os.environ.copy(), logs / (kind + '.stdout.log'),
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
        row = dict(id=job['id'], model=job['model'], clarification_policy=job['clarification_policy'],
                   planned_tasks=len(job['task_ids']), recorded_tasks=generated.get('completed_tasks', 0),
                   planned_cases=job['planned_cases'], assessed_cases=len(assessed),
                   passed_cases=sum(c['status'] == 'pass' for c in assessed),
                   passed_tasks=sum(bool(t['cases']) and all(c['status'] == 'pass' for c in t['cases']) for t in observed),
                   stages=job['stages'], generation=job['source'], functional=job['functional'],
                   planning_source=job['planning_source'])
        for key in ('first_compile_passes', 'final_compile_passes', 'repair_attempts', 'unsupported_platform',
                    'clarification_questions', 'clarification_answers', 'clarification_unmatched',
                    'clarification_answer_characters', 'planning_invocations', 'reused_plans', 'model_invocations'):
            row[key] = generated.get(key, 0)
        for key in ('first_compile_rate_all_tasks', 'token_usage', 'executed_token_usage'):
            row[key] = generated.get(key)
        rows.append(row)
    write_json(folder / 'summary.json', dict(agent=AGENT_ID, status=manifest['status'], conditions=rows))
    lines = ['# ' + ('TIA Portal' if manifest.get('platform') == 'tia-portal' else 'CODESYS') + ' clarification experiment', '',
             'Status: ' + manifest['status'] + '. Six conditions each contain 50 tasks and 500 private cases. '
             'Formal specifications are hidden in every condition. Each model first runs with no answers; '
             'its answered condition reuses the exact pre-answer plan and questions, then makes fresh code calls. '
             'Replies selectively disclose frozen natural-language contract clauses. '
             'Functional tests begin after all generation conditions terminate.', '',
             '| Clarification | Model | Recorded / planned tasks | Initial / final compilation | Questions / answers | Passed / assessed / planned cases |',
             '| --- | --- | ---: | ---: | ---: | ---: |']
    for row in rows:
        lines.append(f"| {row['clarification_policy']} | {row['model']} | {row['recorded_tasks']} / {row['planned_tasks']} | "
                     f"{row['first_compile_passes']} / {row['final_compile_passes']} | "
                     f"{row['clarification_questions']} / {row['clarification_answers']} | "
                     f"{row['passed_cases']} / {row['assessed_cases']} / {row['planned_cases']} |")
    lines += ['', 'Every planned task remains in the denominator, including unsupported interfaces and missing observations. '
              'One shared planner and at most three code calls are allocated to each compatible task. '
              'The executed token totals count newly invoked calls; allocated totals include reused planning. '
              'A failed condition advances the queue. An incomplete no-answer run leaves its answered partner skipped.', '',
              'The existing functional evaluator is frozen without measurement changes. Its known LP-003 scientific-notation '
              'comparison issue is documented in the '
              '[measurement notes](../../analysis/intent-design-20261107/report.md#measurement-issues).', '',
              'Frozen inputs, qualifications, pair dependencies and process outcomes are recorded in '
              '[manifest.json](manifest.json) and [summary.json](summary.json). '
              'The batch uses the existing ChatGPT account cache. Authentication material stays outside the evidence directory.', '']
    if manifest.get('platform') != 'tia-portal':
        (folder / 'report.md').write_text('\n'.join(lines), encoding='utf-8', newline='\n')


def generation_phase(folder, manifest):
    for job in manifest['jobs']:
        try:
            verify_inputs(manifest)
            config = read_json(ROOT / job['config'])
            if job['planning_source']:
                source = ROOT / job['planning_source'] / 'manifest.json'
                if not source.exists() or read_json(source)['status'] != 'completed':
                    job['stages']['generation'] = dict(status='skipped', reason='Matching no-answer run did not complete')
                    continue
                paired_source(config, Path(job['planning_source']))
            # Include the extra planner invocation in the no-answer stage budget.
            planner_budget = config['generation_timeout_seconds'] if job['clarification_policy'] == 'no_answer' else 0
            timeout = len(job['task_ids']) * (planner_budget + (config['max_repairs'] + 1) * (
                config['generation_timeout_seconds'] + config['compiler_timeout_seconds'])) + 600
            arguments = [sys.executable, '-B', str(AGENT / 'runner.py'), '--config', job['config'], '--run-id', job['run_id']]
            if job['planning_source']:
                arguments += ['--planning-source', job['planning_source']]
            stage = run_stage(folder, job, 'generation', arguments, timeout)
            job['stages']['generation'] = stage
            close_stopped_run(job, stage)
            if (ROOT / job['source'] / 'manifest.json').exists():
                job['stages']['context_audit'] = run_stage(folder, job, 'context-audit',
                    [sys.executable, '-B', str(AGENT / 'audit.py'), '--run', job['source']], 300)
        except Exception as error:
            job['stages'].setdefault('generation', dict(status='failed', error=str(error)))
            job['stages']['condition_error'] = dict(status='failed', error=str(error))
        finally:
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
                if manifest.get('platform') == 'tia-portal':
                    arguments[2] = str(ROOT / 'evaluation/tia/functional.py')
                    arguments += ['--keep-going', '--bridge', manifest['runtime']['bridge'],
                                  '--credentials-file', manifest['runtime']['credentials_file'],
                                  '--qualification', manifest['qualifications']['functional']['path']]
                job['stages']['functional'] = run_stage(folder, job, 'functional', arguments, len(job['task_ids']) * 600 + 600)
                if manifest.get('platform') == 'tia-portal' and job['stages']['functional']['status'] == 'completed':
                    observed = ROOT / job['functional'] / 'manifest.json'
                    if not observed.exists() or read_json(observed)['status'] != 'completed':
                        job['stages']['functional'] = dict(status='failed', error='Native TIA execution did not complete')
        except Exception as error:
            job['stages']['functional_error'] = dict(status='failed', error=str(error))
        write_json(folder / 'manifest.json', manifest)
        summarize(folder, manifest)


def run_batch(folder):
    folder = (ROOT / folder).resolve()
    with worker_lock(folder):
        manifest = read_json(folder / 'manifest.json')
        if manifest.get('platform') == 'tia-portal':
            raise ValueError('Run TIA batches through parallel.py with --compiler-workers 1')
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
    parser.add_argument('--batch-id', default=AGENT_ID + '-codesys-clarification')
    parser.add_argument('--qualification-root', default='evaluation/qualification/codex-st-compile-v1')
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--platform', choices=('codesys', 'tia'), default='codesys')
    parser.add_argument('--bridge', type=Path)
    parser.add_argument('--credentials-file', type=Path)
    args = parser.parse_args()
    if args.prepare:
        print(relative(prepare(args.batch_id, args.qualification_root, args.run_id, args.platform, args.bridge, args.credentials_file)))
    else:
        run_batch(args.batch)
