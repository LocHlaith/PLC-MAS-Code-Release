"""Run six independent CODESYS conditions and their private functional tests."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import os
from pathlib import Path
import re
import shutil
import sys

import runner
from common import baseline as base
from clarification import BANK
from verification import ROOT, read, write, report
from worker import tool_paths
from transport import services as model_services, load_keys

AGENT = Path(__file__).resolve().parent
MODELS = ('gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro')


def check_config(config):
    if config.get('planning_source_mode') != 'fresh' or config.get('formal_execution') != 'automatic':
        raise ValueError('Select independent planning and automatic verification')
    if type(config.get('formal_specification_visible')) is not bool:
        raise ValueError('Specify formal visibility explicitly')
    expected = 'no_answer' if config['formal_specification_visible'] else 'answered'
    if config['clarification_policy'] != expected:
        raise ValueError('Hidden tasks receive bounded replies; visible tasks receive the public contract')
    return runner.intent.check_config(dict(config, formal_specification_visible=False))


def services(config, compiler_workers):
    return model_services([config], compiler_workers)


def condition(args):
    config = read(ROOT / args.config)
    profile = check_config(config)
    auth = base.preflight(config)
    tasks = [t for c in config['collections'] for t in read(ROOT / 'datasets' / c / 'tasks.json')]
    if args.tasks:
        ids = args.tasks.split(',')
        tasks = [{t['id']:t for t in tasks}[i] for i in ids]
    output = ROOT / config['results_directory'] / 'codesys' / args.run_id
    output.mkdir(parents=True, exist_ok=False)
    files = runner.dependency_files()
    for p in [ROOT / args.config, BANK, ROOT / base.provider_config(config),
              ROOT / config['codesys_template'], *[ROOT / 'datasets' / c / 'tasks.json' for c in config['collections']]]:
        files[p.relative_to(ROOT).as_posix()] = base.sha256(p)
    if config.get('authentication') != 'chatgpt':
        name=base.model_catalog(config)
        files[name]=base.sha256(ROOT/name)
    key = None if config.get('authentication') == 'chatgpt' else load_keys(config)[0]
    metadata = dict(agent=AGENT.name, status='running', pid=os.getpid(), started_at=base.now(),
        config=config, task_ids=[t['id'] for t in tasks], files=files, platform='codesys',
        authentication_method=auth, workers=args.workers, compiler_workers=args.compiler_workers, native_workers=2,
        formal_specification_visible=config['formal_specification_visible'], test_cases_visible=False,
        clarification_policy=config['clarification_policy'], planning_source=None,
        codex_version=config['codex_version'], codex_source_revision=config['source_revision'],
        codex_sha256=base.sha256(config['codex_executable']), project_revision=base.command_output(['git','rev-parse','HEAD']),
        context_policy='Fresh tool-free intent planning and coding; formal contract visible only in the visible arm and frozen-candidate verification role.',
        formal_feedback_to_generator=False)
    write(output / 'manifest.json', metadata)
    runtime = Path(os.environ['LOCALAPPDATA']) / 'PLC-MAS/runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    records, failures, stopped = [], 0, False
    remaining = iter(tasks)
    def work(task):
        return runner.run_task(task, output / task['id'], config, key, runtime, profile)
    try:
        with services(config, args.compiler_workers), ThreadPoolExecutor(max_workers=args.workers) as pool:
            active, exhausted = {}, False
            while active or not exhausted:
                while not stopped and not exhausted and len(active) < args.workers:
                    task = next(remaining, None)
                    if task is None:
                        exhausted = True
                    else:
                        for name, expected in files.items():
                            if base.sha256(ROOT / name) != expected:
                                raise ValueError('Frozen input changed: ' + name)
                        active[pool.submit(work, task)] = task
                write(output / 'status.json', dict(status='running', pid=os.getpid(), updated_at=base.now(),
                    active_tasks=[t['id'] for t in active.values()], completed_tasks=len(records), planned_tasks=len(tasks)))
                if not active:
                    break
                done, _ = wait(active, timeout=2, return_when=FIRST_COMPLETED)
                for future in done:
                    task = active.pop(future)
                    try:
                        record = future.result()
                    except Exception as error:
                        record = dict(task_id=task['id'], collection=task['collection'], difficulty=task['difficulty'],
                            prompt_sha256=task['prompt_sha256'], evaluation_prompt_sha256=task['evaluation_prompt_sha256'],
                            status='infrastructure_error', attempts=[],
                            tests=[dict(t,status='pending',evidence=None) for t in task['formal_specification']['test_cases']],
                            error=str(error).replace(key,'[REDACTED]') if key else str(error))
                        (output / task['id']).mkdir(exist_ok=True)
                        write(output / task['id'] / 'result.json', record)
                    records.append(record)
                    failures = failures + 1 if record['status'] == 'infrastructure_error' else 0
                    stopped = stopped or failures >= 3
                    write(output / 'summary.json', runner.summarize(records, len(tasks)))
                    report(output)
                    print(task['id'] + ': ' + record['status'], flush=True)
            metadata['status'] = 'completed' if len(records) == len(tasks) else 'failed'
    except Exception as error:
        metadata.update(status='failed', error=str(error).replace(key,'[REDACTED]') if key else str(error))
        raise
    finally:
        metadata['finished_at'] = base.now()
        write(output / 'manifest.json', metadata)
        write(output / 'summary.json', runner.summarize(records, len(tasks)))
        write(output / 'status.json', dict(status=metadata['status'], pid=os.getpid(), completed_tasks=len(records),
                                          planned_tasks=len(tasks), active_tasks=[], updated_at=base.now()))
        report(output)
        from input_audit import audit
        audit(output)
    return metadata['status'] == 'completed'


def prepare(batch_id, qualification):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]+', batch_id):
        raise ValueError('Use an alphanumeric batch identifier')
    evidence = read(qualification / 'qualification.json')
    if evidence['status'] != 'pass':
        raise ValueError('Native formal qualification must pass before launch')
    folder = ROOT / 'evaluation/batches' / batch_id
    folder.mkdir(parents=True, exist_ok=False)
    files = runner.dependency_files()
    jobs = []
    for arm in ('hidden-answered','visible'):
        for model in MODELS:
            config_path = AGENT / 'configs' / (arm + '-' + model + '.json')
            config = read(config_path)
            check_config(config)
            tasks = [t for c in config['collections'] for t in read(ROOT / 'datasets' / c / 'tasks.json')]
            source = ROOT / config['results_directory'] / 'codesys' / 'generation'
            if source.exists():
                raise FileExistsError(source)
            jobs.append(dict(id=arm+'-'+model, model=model, config=config_path.relative_to(ROOT).as_posix(),
                formal_specification_visible=config['formal_specification_visible'],
                clarification_policy=config['clarification_policy'], task_ids=[t['id'] for t in tasks],
                source=source.relative_to(ROOT).as_posix(), functional=source.with_name('functional').relative_to(ROOT).as_posix(),
                stages={}))
            for path in [config_path, BANK, ROOT/base.provider_config(config), ROOT/config['codesys_template'],
                         *[ROOT/'datasets'/c/'tasks.json' for c in config['collections']]]:
                files[path.relative_to(ROOT).as_posix()] = base.sha256(path)
            if config.get('authentication') != 'chatgpt':
                name=base.model_catalog(config)
                files[name]=base.sha256(ROOT/name)
    for name, digest in files.items():
        target = folder / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        if base.sha256(target) != digest:
            raise ValueError('Snapshot input changed: ' + name)
    manifest = dict(batch_id=batch_id, agent=AGENT.name, platform='codesys', status='prepared',
        prepared_at=base.now(), jobs=jobs, files=files, workers=8, compiler_workers=2, native_workers=2,
        qualification=str(qualification), qualification_sha256=base.sha256(qualification/'qualification.json'),
        test_cases_visible=False, formal_feedback_to_generator=False,
        authentication_policy='Reuse the existing ChatGPT cache without logout.',
        failure_policy='Drain active tasks after three consecutive provider errors, then advance to the next condition. Continue after failed verification and functional stages.',
        web_preflight=read(AGENT/'web-preflight.json'))
    write(folder/'manifest.json', manifest)
    summarize(folder,manifest)
    return folder


def summary_data(manifest):
    policy=manifest.get('execution_policy',{})
    selected=policy.get('task_ids')
    jobs=[dict(j,task_ids=[t for t in j['task_ids'] if selected is None or t in selected])
          for j in manifest['jobs'] if j.get('model') not in policy.get('paused_models',[])]
    jobs=[j for j in jobs if j['task_ids']]
    rows=[]
    for job in jobs:
        source=ROOT/job['source']
        generated=read(source/'summary.json') if (source/'summary.json').exists() else {}
        formal=read(source/'formal-summary.json') if (source/'formal-summary.json').exists() else {}
        course=[read(p) for p in source.glob('CP-*/result.json') if p.parent.name in job['task_ids']]
        tested=[read(p) for p in (ROOT/job['functional']).glob('CP-*/result.json') if p.parent.name in job['task_ids']]
        rows.append(dict(condition=job['id'],planned_tasks=len(job['task_ids']),
            recorded_tasks=generated.get('completed_tasks',0),compiled_tasks=generated.get('final_compile_passes',0),
            formal_outcomes=dict(Counter(r['status'] for r in formal.get('results',[])
                                        if r['task_id'] in job['task_ids'])),stages=job['stages'],
            course_public=dict(planned=20,compiled=sum(r['status']=='compiled' for r in course),
                completed=sum(r.get('formal_verification',{}).get('status') in ('finished','not_run','error') for r in course),
                functional=sum(r['status']!='infrastructure_error' for r in tested))))
    scope=[dict(condition=j['id'],task_ids=j['task_ids']) for j in jobs]
    return dict(status=manifest['status'],execution_scope=scope,conditions=rows)


def summarize(folder,manifest):
    result=summary_data(manifest)
    scope,rows=result['execution_scope'],result['conditions']
    selected=manifest.get('execution_policy',{}).get('task_ids')
    write(folder/'summary.json',result)
    lines=['# CODESYS generation and formal verification','',
        str(len(scope))+' active conditions cover '+str(sum(len(j['task_ids']) for j in scope))+
        ' task executions. Hidden specifications use one bounded clarification round; '
        'visible specifications supply the public rules without private tests. Every task receives a fresh plan. '
        'Up to eight tasks share two compiler slots; DeepSeek runs up to two tasks. '
        'Each compiled candidate receives up to three local proof '
        'proposals and a separate review of a native positive result or counterexample. Private functional '
        'testing starts as soon as each condition completes its course_public tasks. '
        'GPT and DeepSeek course_public conditions take priority; paused models remain queued.','',
        'Status: '+manifest['status']+'.',
        'Current execution scope: '+str(len(scope))+' conditions and '+str(sum(len(j['task_ids']) for j in scope))+
        ' task executions. Completion status applies to this scope. Historical job definitions and artifacts are retained.'+
        (' Selected tasks: '+', '.join(selected)+'.' if selected is not None else ''),'',
        '| Condition | Recorded / planned | Compiled | Course complete / 20 | Course tested / 20 | Formal outcomes |',
        '| --- | ---: | ---: | ---: | ---: | --- |']
    for r in rows:
        lines.append('| '+r['condition']+' | '+str(r['recorded_tasks'])+' / '+str(r['planned_tasks'])+' | '+str(r['compiled_tasks'])+' | '+str(r['course_public']['completed'])+' | '+str(r['course_public']['functional'])+' | '+json_text(r['formal_outcomes'])+' |')
    lines += ['', 'Paused models: '+', '.join(manifest.get('execution_policy',{}).get('paused_models',[]))+'.']
    lines += ['', 'Native qualification and all inputs are identified in manifest.json. '
              'Website submission is blocked by the certificate error recorded in web-preflight.json; '
              'this does not count as a verification pass. Formal claims apply only to the specified '
              'contract and reviewed execution model.','']
    (folder/'report.md').write_text('\n'.join(lines),encoding='utf-8')


def json_text(value):
    import json
    return json.dumps(value,sort_keys=True)


def run_batch(folder):
    manifest = read(folder/'manifest.json')
    if manifest['status'] != 'prepared':
        raise ValueError('Use a fresh prepared batch')
    manifest.update(status='running', pid=os.getpid(), started_at=base.now())
    write(folder/'manifest.json',manifest)
    for stage in ('generation','functional'):
        for job in manifest['jobs']:
            logs = folder/'logs'/job['id']
            logs.mkdir(parents=True,exist_ok=True)
            try:
                for name, expected in manifest['files'].items():
                    if base.sha256(ROOT/name) != expected:
                        raise ValueError('Frozen batch input changed: '+name)
                if stage == 'generation':
                    args = [sys.executable,'-B',str(AGENT/'experiment.py'),'--config',job['config'],
                            '--run-id','generation','--workers',str(job.get('workers',8)),'--compiler-workers','2']
                    timeout = 50*(4*900+3*180+1800)+600
                else:
                    if not (ROOT/job['source']/'manifest.json').exists():
                        job['stages'][stage] = dict(status='skipped',reason='No generation manifest')
                        continue
                    args = [sys.executable,'-B',str(ROOT/'evaluation/functional.py'),'--run',job['source'],
                            '--output',job['functional'],'--allow-partial','--contract-profile','current']
                    timeout = 50*600+900
                job['stages'][stage] = dict(status='running',started_at=base.now(),command=args)
                write(folder/'manifest.json',manifest)
                write(folder/'status.json',dict(status='running',stage=stage,condition=job['id'],pid=os.getpid(),updated_at=base.now()))
                outcome = base.execute(args,ROOT,os.environ.copy(),logs/(stage+'.stdout.log'),logs/(stage+'.stderr.log'),timeout)
                job['stages'][stage].update(outcome,finished_at=base.now())
            except Exception as error:
                job['stages'][stage] = dict(status='failed',error=str(error),finished_at=base.now())
            finally:
                write(folder/'manifest.json',manifest)
                summarize(folder,manifest)
    manifest.update(status='completed' if all(s['status']=='completed' for j in manifest['jobs'] for s in j['stages'].values()) else 'completed_with_errors',finished_at=base.now())
    write(folder/'manifest.json',manifest)
    summarize(folder,manifest)
    write(folder/'status.json',dict(status=manifest['status'],pid=os.getpid(),updated_at=base.now()))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    target=parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--prepare')
    target.add_argument('--batch',type=Path)
    target.add_argument('--config')
    parser.add_argument('--qualification',type=Path)
    parser.add_argument('--run-id',default='generation')
    parser.add_argument('--tasks')
    parser.add_argument('--workers',type=int,choices=range(1,9),default=8)
    parser.add_argument('--compiler-workers',type=int,choices=range(1,3),default=2)
    args=parser.parse_args()
    if args.prepare:
        print(prepare(args.prepare,args.qualification))
    elif args.batch:
        run_batch(args.batch.resolve())
    else:
        sys.exit(0 if condition(args) else 1)
