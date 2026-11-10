"""Complete queued generation, frozen-candidate verification and functional tests."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import json
import os
from pathlib import Path
import shutil
import sys
import time

import runner
AGENT = Path(__file__).resolve().parent
sys.path.insert(0, str(AGENT))
import experiment
from common import baseline as base, load_module
from conditions import install
from input_audit import audit
from formal_state import synchronized
from transport import services, TransportPending, clean_events, transient, load_keys, COMPILER_SLOTS
from verification import ROOT, read, write as atomic_write, assess, report

TERMINAL = {'compiled', 'failed', 'unsupported_platform', 'context_violation'}
LIMITS = {'gpt-6.1-sol': 8, 'deepseek-v4-pro': 2, 'kimi-k3.1-pro': 1}


def write(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, value)


def checked(path, parent):
    path, parent = Path(path), Path(parent).resolve()
    resolved = path.resolve()
    if resolved == parent or not resolved.is_relative_to(parent) or path.is_symlink() or path.is_junction():
        raise ValueError('Path escapes its expected parent: ' + str(path))
    return resolved


def remove(path, parent):
    target = checked(path, parent)
    if target.is_dir():
        for child in target.rglob('*'):
            checked(child, target)
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


def model_pending(folder):
    for invocation in (folder/'formal/worker').glob('*/invocation.json'):
        data = read(invocation)
        if data.get('status') != 'completed' or not data.get('turn_completed'):
            if not data.get('tool_calls'):
                return True
    for path in (folder/'formal/worker').glob('*/events.jsonl'):
        parsed = base.parse_events(path)
        if not parsed['turn_completed'] and not parsed['tool_calls']:
            return True
    return False


@synchronized
def phase(folder):
    path = folder/'result.json'
    if not path.exists():
        return 'generation'
    result = read(path)
    if result['status'] == 'infrastructure_error':
        return 'generation'
    if result['status'] not in TERMINAL:
        raise ValueError('Unknown task status: ' + result['status'])
    if result['status'] == 'compiled':
        formal = result.get('formal_verification', {})
        if formal.get('status') not in ('finished', 'error') or model_pending(folder):
            return 'formal'
    return None


@synchronized
def clear_formal(folder):
    workspace = folder/'formal/worker/workspace.json'
    if workspace.exists():
        external = Path(read(workspace)['workspace'])
        expected = (Path(os.environ['LOCALAPPDATA'])/'PLC-MAS/formal-work').resolve()
        # App-container path aliases resolve to the same actual workspace.
        if external.resolve().is_relative_to(expected):
            remove(external, expected)
    remove(folder/'formal', folder)
    path = folder/'result.json'
    if path.exists():
        result = read(path)
        result.pop('formal_verification', None)
        write(path, result)


@synchronized
def clean_task(folder):
    selected = phase(folder)
    if selected == 'generation':
        # Keep every completed planner/coder/compiler step. Only incomplete
        # transport folders are recreated when the same task resumes.
        steps = [folder/'planning', *folder.glob('attempt-*')]
        for step in steps:
            checkpoint = step/'generation.json'
            if step.exists() and (not checkpoint.exists() or read(checkpoint).get('status') == 'generation_error'):
                remove(step,folder)
        if (folder/'result.json').exists():
            record = read(folder/'result.json')
            for attempt in record.get('attempts',[]):
                compiled = attempt.get('compile',{})
                if compiled and compiled['status'] != 'infrastructure_error':
                    write(folder/('attempt-%02d'%attempt['attempt'])/'compile.json',compiled)
            remove(folder/'result.json',folder)
    return selected


def sanitize_completed(folder):
    """Keep model artifacts and verdicts; omit successful-call connection notices."""
    for path in folder.rglob('events.jsonl'):
        value = path.read_text(encoding='utf-8', errors='replace')
        cleaned = clean_events(value)
        if value != cleaned:
            path.write_text(cleaned, encoding='utf-8')
    stderr_paths = [folder/'planning/stderr.log'] + list(folder.glob('attempt-*/stderr.log'))
    stderr_paths += list(folder.glob('formal/worker/*/stderr.log'))
    for path in (p for p in stderr_paths if p.exists()):
        value = path.read_text(encoding='utf-8', errors='replace')
        cleaned = '\n'.join(line for line in value.split('\n') if not transient(line))
        if value != cleaned:
            path.write_text(cleaned, encoding='utf-8')
    def clean(value):
        if isinstance(value, dict):
            return {k: ([clean(e) for e in v if not transient(json.dumps(e))]
                        if k == 'errors' and isinstance(v, list) else clean(v)) for k,v in value.items()}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    paths = [folder/'result.json', folder/'planning/generation.json']
    paths += list(folder.glob('attempt-*/generation.json'))
    paths += list(folder.glob('formal/worker/*/invocation.json'))
    for path in paths:
        if path.exists():
            original = read(path)
            cleaned = clean(original)
            if original != cleaned:
                write(path, cleaned)


@synchronized
def records(job):
    return [read(ROOT/job['source']/task/'result.json') for task in job['task_ids']
            if (ROOT/job['source']/task/'result.json').exists()]


@synchronized
def refresh(job, status='running', active=()):
    source = ROOT/job['source']
    rows = records(job)
    write(source/'summary.json', runner.summarize(rows, len(job['task_ids'])))
    report(source)
    done = sum(phase(source/task) is None for task in job['task_ids'])
    write(source/'status.json', dict(status=status, pid=os.getpid(), updated_at=base.now(),
        completed_tasks=done, planned_tasks=len(job['task_ids']), active_tasks=list(active)))
    manifest = read(source/'manifest.json')
    manifest.update(status=status, pid=os.getpid())
    if status == 'completed':
        manifest['finished_at'] = base.now()
    write(source/'manifest.json', manifest)


def scoped_jobs(batch):
    """Select the requested tasks without changing historical job definitions."""
    policy = batch['execution_policy']
    selected = policy.get('task_ids')
    jobs = []
    for job in batch['jobs']:
        if job['model'] in policy['paused_models']:
            continue
        task_ids = [t for t in job['task_ids'] if selected is None or t in selected]
        if task_ids:
            jobs.append(dict(job, task_ids=task_ids))
    return jobs


def prepare(folder):
    batch = read(folder/'manifest.json')
    old_files = batch['files']
    files = runner.dependency_files()
    for name in old_files:
        if name not in files:
            files[name] = base.sha256(ROOT/name)
    version = base.sha256(AGENT/'recovery.py')[:16]
    current = 'inputs-'+version
    input_sets = batch.setdefault('input_sets', {'initial': dict(directory='inputs', files=old_files)})
    input_sets[version] = dict(directory=current, files=files)
    for name, digest in files.items():
        target = folder/current/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/name, target)
        if base.sha256(target) != digest:
            raise ValueError('Source changed while capturing inputs: '+name)
    batch.update(files=files, status='prepared', workers=8, compiler_workers=2, native_workers=2,
                 provider_workers=LIMITS, authentication_policy='Reuse the signed-in ChatGPT cache.',
                 failure_policy='Keep uncompleted requests in the execution queue; functional testing follows completed generation.')
    batch.setdefault('execution_policy', dict(priority_collection='course_public',
        priority_models=['gpt-6.1-sol','deepseek-v4-pro'], paused_models=['kimi-k3.1-pro']))
    for key in ('error', 'finished_at', 'pid'):
        batch.pop(key, None)
    for job in scoped_jobs(batch):
        source, functional = ROOT/job['source'], ROOT/job['functional']
        config = read(ROOT/job['config'])
        source.mkdir(parents=True, exist_ok=True)
        metadata = read(source/'manifest.json') if (source/'manifest.json').exists() else {}
        versions = metadata.setdefault('task_input_sets', {})
        for task in job['task_ids']:
            work = source/task
            selected = phase(work)
            if (work/'result.json').exists() and read(work/'result.json')['status'] in TERMINAL:
                versions.setdefault(task, dict(generation='initial', formal='initial'))
            clean_task(work)
            if (work/'result.json').exists():
                sanitize_completed(work)
                record = read(work/'result.json')
                if selected != 'formal' and record.get('formal_verification',{}).get('status') == 'finished':
                    record['formal_verification'].update(handoff=str(work/'formal/handoff.json'), assessment=assess(work/'formal'))
                    write(work/'result.json',record)
            test = functional/task/'result.json'
            if test.exists() and (selected == 'generation' or read(test)['status'] == 'infrastructure_error'):
                remove(test.parent, functional)
        metadata.update(agent=AGENT.name, config=config, files=files, input_sets=input_sets,
            task_ids=job['task_ids'], platform='codesys', workers=LIMITS[job['model']],
            compiler_workers=2, native_workers=2, formal_specification_visible=config['formal_specification_visible'],
            clarification_policy=config['clarification_policy'], test_cases_visible=False,
            formal_feedback_to_generator=False, planning_source=None)
        metadata.setdefault('started_at',base.now())
        for key in ('error','finished_at'):
            metadata.pop(key,None)
        write(source/'manifest.json', metadata)
        job['stages'].clear()
        job.update(workers=LIMITS[job['model']])
        refresh(job,'prepared')
        audit(source)
        if functional.exists():
            for name in ('summary.json','manifest.json','report.md','context-audit.json','validation.json','tasks.json'):
                remove(functional/name,functional)
            rows = [dict(task_id=p.parent.name, **{k:read(p)[k] for k in ('status','cases')})
                    for p in functional.glob('*/result.json')]
            write(functional/'summary.json',dict(tasks=rows))
    for name in ('logs','worker.stdout.log','worker.stderr.log','launch.json','status.json'):
        remove(folder/name,folder)
    write(folder/'manifest.json',batch)
    experiment.summarize(folder,batch)
    return batch


def work_task(job, task, config, profile, key, runtime):
    work = ROOT/job['source']/task['id']
    try:
        selected = clean_task(work)
        if selected == 'generation':
            record = runner.run_task(task,work,config,key,runtime,profile)
        elif selected == 'formal':
            record = runner.verify_record(task,work,config,key,runtime,read(work/'result.json'))
        else:
            return True
        if record['status'] == 'infrastructure_error':
            clean_task(work)
            return False
        return True
    except TransportPending:
        clean_task(work)
        return False
    except (OSError,ValueError,KeyError,RuntimeError):
        # A process interruption has no task verdict. Completed compiler output
        # remains the input to the next verification execution.
        clean_task(work)
        return False


def functional_job(job, task_ids=None):
    """Retain matching observed traces and execute missing private test suites."""
    evaluator = load_module('formal_functional', ROOT/'evaluation/functional.py')
    from functional_cases import cases_for
    from layout import artifact_dir
    source, output = ROOT/job['source'], ROOT/job['functional']
    task_ids = job['task_ids'] if task_ids is None else task_ids
    manifest = read(source/'manifest.json')
    output.mkdir(parents=True,exist_ok=True)
    names = ('evaluation/functional.py','evaluation/functional_cases.py',
             'datasets/curation/additional_cases.py','evaluation/codesys/execute_tests.py')
    files = {name:base.sha256(ROOT/name) for name in names}
    metadata = dict(started_at=base.now(), status='running', role='evaluation', source_run=job['source'],
        generation_manifest_sha256=base.sha256(source/'manifest.json'), generation_status=manifest['status'],
        contract_profile='current', numeric_errata=['E001','E002'], task_ids=task_ids, files=files)
    for name in files:
        target=output/'sources'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,target)
    write(output/'manifest.json',metadata)
    rows, complete = [], True
    for task_id in task_ids:
        record=read(source/task_id/'result.json')
        successful=[a for a in record['attempts'] if a.get('compile',{}).get('status')=='pass']
        solution=artifact_dir(source/task_id,successful[-1])/'solution.json' if successful else None
        result_path=output/task_id/'result.json'
        saved=read(result_path) if result_path.exists() else None
        case_ids=[t['id'] for t in record['tests']]
        keep=saved and [c['id'] for c in saved['cases']]==case_ids and (
            (solution is None and saved['status']=='no_compiled_candidate') or
            (solution is not None and saved.get('solution_sha256')==base.sha256(solution) and
             saved['status'] not in ('infrastructure_error','no_compiled_candidate')))
        if keep:
            observed=saved
        else:
            remove(output/task_id,output)
            if solution is None:
                observed=dict(status='no_compiled_candidate',cases=[dict(id=c,status='not_assessed') for c in case_ids])
                write(result_path,observed)
            else:
                cases=cases_for(task_id,read(solution),include_errata=True)
                if [c.id for c in cases]!=case_ids:
                    raise ValueError('Test case IDs differ: '+task_id)
                try:
                    with COMPILER_SLOTS:
                        observed=evaluator.execute_suite(solution,output/task_id,manifest['config'],cases,include_errata=True)
                except (OSError,ValueError,KeyError,RuntimeError):
                    observed=dict(status='infrastructure_error')
                if observed['status']=='infrastructure_error':
                    remove(output/task_id,output)
                    complete=False
                    continue
        rows.append(dict(task_id=task_id,status=observed['status'],cases=observed['cases']))
        write(output/'summary.json',dict(tasks=rows))
    metadata.update(status='completed' if complete else 'pending')
    if complete:
        metadata['finished_at']=base.now()
    write(output/'manifest.json',metadata)
    return complete


def schedule_groups(batch, tasks):
    """Finish the preferred course conditions before admitting other work."""
    policy=batch['execution_policy']
    preferred=set(policy['priority_models'])
    jobs=scoped_jobs(batch)
    course=[t for t in tasks if tasks[t]['collection']==policy['priority_collection']]
    others=[t for t in tasks if t not in course]
    groups=[]
    for ids, models in ((course,preferred),(course,None),(others,preferred),(others,None)):
        group=[dict(job=j,task_ids=[t for t in ids if t in j['task_ids']]) for j in jobs
               if (j['model'] in preferred) == (models is not None)]
        group=[item for item in group if item['task_ids']]
        if group:
            groups.append(group)
    return groups


def cohort_ready(item):
    return all(phase(ROOT/item['job']['source']/task) is None for task in item['task_ids'])


def functional_stage(item):
    complete=functional_job(item['job'],item['task_ids'])
    return complete


def run(folder):
    batch=read(folder/'manifest.json')
    if batch['status']!='prepared':
        raise ValueError('Prepare the queue before launch')
    jobs=scoped_jobs(batch)
    configs={j['id']:read(ROOT/j['config']) for j in jobs}
    profiles={name:experiment.check_config(c) for name,c in configs.items()}
    for c in configs.values():
        base.preflight(c)
    keys={name:None if c.get('authentication')=='chatgpt' else load_keys(c)[0] for name,c in configs.items()}
    tasks={t['id']:t for c in ('course_public','library_primitives','process_control')
           for t in read(ROOT/'datasets'/c/'tasks.json')}
    runtime=Path(os.environ['LOCALAPPDATA'])/'PLC-MAS/runtime'
    runtime.mkdir(parents=True,exist_ok=True)
    install()
    batch.update(status='running',pid=os.getpid(),started_at=base.now())
    write(folder/'manifest.json',batch)
    version=base.sha256(AGENT/'recovery.py')[:16]
    delayed={}
    with services(list(configs.values()),2) as gates, ThreadPoolExecutor(max_workers=8) as pool:
        for group in schedule_groups(batch,tasks):
            pending=[(item['job'],t) for item in group for t in item['task_ids']
                     if phase(ROOT/item['job']['source']/t)]
            active={}
            tests={}
            tested=set()
            test_delayed={}
            updated=0
            while pending or active or tests or len(tested)<len(group):
                counts=Counter(job['model'] for job,_ in active.values())
                # A ready condition starts its private cases immediately, even
                # while another model is still generating its course tasks.
                for item in group:
                    job=item['job']
                    if job['id'] in tested or any(j['id']==job['id'] for j in tests.values()):
                        continue
                    if cohort_ready(item) and not tests and time.monotonic()>=test_delayed.get(job['id'],0):
                        tests[pool.submit(functional_stage,item)]=job
                for job,task_id in list(pending):
                    if len(active)+len(tests)>=8:
                        break
                    token=(job['id'],task_id)
                    if counts[job['model']]>=LIMITS[job['model']] or time.monotonic()<delayed.get(token,0) or not gates[job['model']].ready():
                        continue
                    for name,expected in batch['files'].items():
                        if base.sha256(ROOT/name)!=expected:
                            raise ValueError('Frozen input changed: '+name)
                    pending.remove((job,task_id))
                    counts[job['model']]+=1
                    source=ROOT/job['source']
                    metadata=read(source/'manifest.json')
                    versions=metadata['task_input_sets'].setdefault(task_id,{})
                    if phase(source/task_id)=='generation' and not (source/task_id/'planning/generation.json').exists():
                        versions['generation']=version
                    versions['formal']=version
                    write(source/'manifest.json',metadata)
                    active[pool.submit(work_task,job,tasks[task_id],configs[job['id']],profiles[job['id']],keys[job['id']],runtime)]=(job,task_id)
                futures=set(active)|set(tests)
                done,_=wait(futures,timeout=1,return_when=FIRST_COMPLETED) if futures else (set(),set())
                for future in done:
                    if future in tests:
                        job=tests.pop(future)
                        if future.result():
                            tested.add(job['id'])
                            subset=next(item['task_ids'] for item in group if item['job']['id']==job['id'])
                            job['stages']['functional']=dict(status='completed_subset',task_ids=subset,finished_at=base.now())
                            write(folder/'manifest.json',batch)
                        else:
                            test_delayed[job['id']]=time.monotonic()+300
                    else:
                        job,task_id=active.pop(future)
                        if not future.result():
                            pending.append((job,task_id))
                            delayed[(job['id'],task_id)]=time.monotonic()+300
                        refresh(job,active=[t for j,t in active.values() if j['id']==job['id']])
                if time.monotonic()-updated>=15 or done:
                    write(folder/'status.json',dict(status='running',stage='generation_and_functional',pid=os.getpid(),updated_at=base.now(),
                        active_tasks=[dict(condition=j['id'],task=t) for j,t in active.values()],
                        functional_conditions=[j['id'] for j in tests.values()],
                        scope_task_ids=group[0]['task_ids'], queued_tasks=len(pending),provider_workers=LIMITS,
                        paused_models=batch['execution_policy']['paused_models']))
                    experiment.summarize(folder,batch)
                    updated=time.monotonic()
                if not futures:
                    time.sleep(1)
            for item in group:
                job=item['job']
                audit(ROOT/job['source'])
                if all(phase(ROOT/job['source']/t) is None for t in job['task_ids']):
                    refresh(job,'completed')
                    job['stages']['generation']=dict(status='completed',task_ids=job['task_ids'],finished_at=base.now())
                write(folder/'manifest.json',batch)
    # Combine the already observed subset traces without repeating successful
    # suites, then leave the explicitly paused model outside the active scope.
    for job in jobs:
        if not functional_job(job):
            raise RuntimeError('Functional suites remain pending')
        job['stages']['functional']=dict(status='completed',task_ids=job['task_ids'],finished_at=base.now())
    outstanding=[dict(condition=j['id'],task=t) for j in jobs for t in j['task_ids']
                 if phase(ROOT/j['source']/t)]
    batch.update(status='paused' if outstanding else 'completed',finished_at=base.now())
    write(folder/'manifest.json',batch)
    write(folder/'status.json',dict(status=batch['status'],pid=os.getpid(),updated_at=base.now(),
        paused_models=batch['execution_policy']['paused_models'],pending_tasks=len(outstanding),
        execution_scope=[dict(condition=j['id'],task_ids=j['task_ids']) for j in jobs]))
    experiment.summarize(folder,batch)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch',required=True,type=Path)
    parser.add_argument('--prepare',action='store_true')
    args=parser.parse_args()
    if args.prepare:
        prepared=prepare(args.batch.resolve())
        print(json.dumps({j['id']:Counter(phase(ROOT/j['source']/t) or 'completed' for t in j['task_ids'])
                          for j in scoped_jobs(prepared)},indent=2))
    else:
        run(args.batch.resolve())
