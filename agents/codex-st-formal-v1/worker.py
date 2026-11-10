"""Execute isolated proof construction, native checking and a separate review."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import gzip
import os
from pathlib import Path
import shutil
import sys
import threading
import uuid

from common import baseline, tool_events
from transport import TransportPending
from verification import (ROOT, SITE, blind, engine, read, write, digest, validate,
                          assess, collect_local, record_local, local_kit)

AGENT = Path(__file__).resolve().parent
NATIVE_SLOTS = threading.BoundedSemaphore(2)


def tool_paths():
    settings = read(AGENT / 'tools.json')
    for key in ('plcverif', 'java', 'nusmv'):
        settings[key] = str((ROOT / settings[key]).resolve())
    return settings


def completed_call(folder):
    if not all((folder/name).exists() for name in ('invocation.json','response.json','events.jsonl')):
        return False
    result = read(folder/'invocation.json')
    return result.get('status') == 'completed' and result.get('turn_completed') and not tool_events(folder/'events.jsonl')


def call_model(folder, workspace, config, key, runtime_root, prompt, timeout, schema):
    prompt += '\n\nOutput schema:\n' + json.dumps(schema)
    if completed_call(folder):
        if (folder/'instruction.txt').read_text(encoding='utf-8') != prompt or read(folder/'schema.json') != schema:
            raise ValueError('Saved model call inputs differ')
        return read(folder/'invocation.json')
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'instruction.txt').write_text(prompt, encoding='utf-8')
    write(folder / 'schema.json', schema)
    with baseline.runtime_directory(runtime_root) as runtime:
        env = baseline.codex_environment(config, runtime, key)
        args = [config['codex_executable'], 'exec', '--skip-git-repo-check', '--ephemeral',
                '--json', '--color', 'never', '--cd', str(workspace),
                '--sandbox', 'read-only',
                '-c', 'features.shell_tool=false', '-c', 'features.view_image=false', '-c', 'features.memories=false',
                '-c', 'features.external_agent_memory_import=false',
                '--output-last-message', str(folder / 'response.json')]
        if config.get('output_schema',True):
            args += ['--output-schema',str(folder/'schema.json')]
        args.append('-')
        result = baseline.execute(args, workspace, env, folder / 'events.jsonl',
            folder / 'stderr.log', timeout, input_text=prompt)
    for name in ('events.jsonl', 'stderr.log', 'response.json'):
        path = folder / name
        if path.exists() and key:
            path.write_text(path.read_text(encoding='utf-8', errors='replace').replace(key, '[REDACTED]'), encoding='utf-8')
    result.update(baseline.parse_events(folder / 'events.jsonl'))
    write(folder / 'invocation.json', result)
    if result['status'] != 'completed' or not result.get('turn_completed') or tool_events(folder/'events.jsonl'):
        raise ValueError('Proof model invocation failed or used forbidden tools: ' + result['status'])
    return result


def export_workspace(job, workspace):
    """Copy an explicit public allowlist, with no other task or test material."""
    handoff = validate(job)
    project = workspace / 'project'
    copied = project / 'job'
    copied.mkdir(parents=True)
    for name in [*handoff['inputs'], 'handoff.json']:
        destination = copied / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(job / name, destination)
    for name in blind.ENGINE:
        path = project / 'evaluation/formal' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / 'evaluation/formal' / name, path)
    (project / 'evaluation/__init__.py').write_text('', encoding='utf-8')
    target = project / 'agents/codex-st-formal-v1'
    target.mkdir(parents=True)
    shutil.copyfile(AGENT / 'verification.py', target / 'verification.py')
    shutil.copyfile(AGENT / 'formal_state.py', target / 'formal_state.py')
    for skill in ('plcverif-blind-verify', 'plcmodelchecker-web'):
        shutil.copytree(ROOT / '.agents/skills' / skill, project / '.agents/skills' / skill)
    task = read(job / 'task.json')
    for collection in blind.COLLECTIONS:
        folder = project / 'datasets' / collection
        folder.mkdir(parents=True)
        write(folder / 'tasks.json', [task] if collection == task['collection'] else [])
    for name in ('EXECUTION_CONTRACT.md', 'FORMAL_SPECIFICATIONS.md'):
        shutil.copyfile(job / name, project / 'datasets' / name)
    write(workspace / 'tools.json', tool_paths())
    return copied


def record_web_blocker(job):
    handoff = validate(job)
    out = job / handoff['output_directory']
    out.mkdir(parents=True, exist_ok=False)
    for source, target in (('candidate.st', 'candidate.st'), ('task.json', 'contract.json')):
        shutil.copyfile(job / source, out / target)
    (out / 'properties.txt').write_text('No properties submitted. Browser certificate validation blocked navigation.\n', encoding='utf-8')
    observation = read(AGENT / 'web-preflight.json')
    (out / 'web-evidence.txt').write_text(
        'Batch browser preflight: ' + observation['observed_at'] + '\n' + observation['reason'] +
        '\nNo candidate was submitted. The headless worker has no connected browser session.\n', encoding='utf-8')
    task = read(job / 'task.json')
    write(out / 'web-result.json', dict(site_url=SITE, recorded_at=datetime.now(timezone.utc).isoformat(),
        task_id=handoff['task_id'], specification_version=handoff['specification_version'],
        submitted=False, site_result=None, assessment='BLOCKED', checked_property_ids=[],
        missing_property_ids=[p['id'] for p in task['formal_specification']['properties']],
        method_and_bound=None, assumptions_and_adjustments=[], counterexample_confirmed=False,
        limitations=[observation['reason'], 'No browser transport is configured for the unattended CLI worker.'],
        evidence_files=['web-evidence.txt'], sha256={p.name: digest(p) for p in out.iterdir()}))


def object_schema(properties):
    return dict(type='object', properties=properties, required=list(properties), additionalProperties=False)


PROOF_SCHEMA = object_schema({**{k:dict(type='string') for k in (
    'candidate_scl','binding','proof','plan_json','harness_scl','limitation')},
    'lemmas':dict(type='array',items=object_schema(dict(name=dict(type='string'),source=dict(type='string'))))})
REVIEW_SCHEMA = object_schema(dict(complete=dict(type='boolean'),candidate_sha256=dict(type='string'),
    native_result_sha256=dict(type='string'),review=dict(type='string')))


def evidence_text(run):
    """Include complete textual reports and checker input within the review budget."""
    names = ['result.json','plan.json','proof.md','input.scl','stdout.log','stderr.log']
    paths = [run/name for name in names if (run/name).exists()]
    paths += sorted(p for p in run.rglob('*') if p.is_file() and
                    p.suffix in ('.smv','.cex','.script','.txt','.summary') and p not in paths)
    values = {p.relative_to(run).as_posix():p.read_text(encoding='utf-8',errors='replace') for p in paths}
    for pattern in ('*.verif.cfd-original.gz','*.verif.cfi-original.gz'):
        for p in run.rglob(pattern):
            values[p.relative_to(run).as_posix()] = gzip.decompress(p.read_bytes()).decode('utf-8',errors='replace')
    complete = sum(len(v) for v in values.values()) <= 350000
    if not complete:
        values = {k:v[:12000] for k,v in values.items()}
    return dict(complete=complete,files=values)


def native_command(kit, arguments, logs, name, timeout=90):
    if (logs/(name+'.json')).exists() and read(logs/(name+'.json'))['status'] == 'completed':
        return
    command = [sys.executable,'-B','-m',*arguments]
    with NATIVE_SLOTS:
        process = baseline.execute(command,kit,os.environ.copy(),logs/(name+'.stdout.log'),
                                   logs/(name+'.stderr.log'),timeout)
    write(logs/(name+'.json'),process)
    if process['status'] != 'completed':
        raise RuntimeError('Native command did not complete: '+name)


def verify_candidate(job, config, key, runtime_root):
    job = Path(job).resolve()
    validate(job)
    if (job/'local/receipt.json').exists() or (job/'local/status.json').exists():
        if not (job/'web').exists():
            record_web_blocker(job)
        return assess(job)
    logs = job / 'worker'
    logs.mkdir(exist_ok=True)
    if (logs/'workspace.json').exists():
        saved = read(logs/'workspace.json')
        workspace = Path(saved['workspace'])
        if saved['model'] != config['model']:
            raise ValueError('Saved proof worker model differs')
    else:
        workspace = runtime_root.parent / 'formal-work' / uuid.uuid4().hex
        write(logs / 'workspace.json', dict(workspace=str(workspace), model=config['model']))
    workspace.mkdir(parents=True, exist_ok=True)
    payload = {name:(job/name).read_text(encoding='utf-8') for name in
               ('candidate.st','solution.json','task.json','EXECUTION_CONTRACT.md','FORMAL_SPECIFICATIONS.md')}
    payload['proof-package.md'] = (ROOT/blind.SKILL/'references/proof-package.md').read_text(encoding='utf-8')
    payload['native-runtime.scl'] = (ROOT/'evaluation/formal/runtime.scl').read_text(encoding='utf-8')
    payload['local-skill.md'] = (ROOT/blind.SKILL/'SKILL.md').read_text(encoding='utf-8')
    feedback = None
    selected, copied, proposal = None, None, None
    last_completed = None
    try:
        for attempt in range(1,4):
            attempt_logs = logs / ('proposal-%02d' % attempt)
            prompt = (AGENT/'proof-worker.md').read_text(encoding='utf-8') + '\n\nSupplied inputs:\n' + json.dumps(payload)
            if feedback:
                prompt += '\n\nPrevious proof proposal and observed native diagnostics:\n' + json.dumps(feedback)
            if not completed_call(attempt_logs):
                call_model(attempt_logs,workspace,config,key,runtime_root,prompt,
                           config.get('formal_timeout_seconds',1200),PROOF_SCHEMA)
            proposal = read(attempt_logs/'response.json')
            if proposal['limitation'].strip() and not proposal['candidate_scl'].strip():
                record_local(job,'UNKNOWN',proposal['limitation'])
                break
            attempt_workspace = workspace / ('proposal-%02d' % attempt)
            copied = attempt_workspace/'project/job'
            if (copied/'handoff.json').exists():
                validate(copied)
                if digest(copied/'candidate.st') != digest(job/'candidate.st') or digest(copied/'task.json') != digest(job/'task.json'):
                    raise ValueError('Saved native workspace inputs differ')
            else:
                copied = export_workspace(job,attempt_workspace)
            bound, binding = attempt_workspace/'bound.scl', attempt_workspace/'binding.md'
            bound.write_text(proposal['candidate_scl'],encoding='utf-8')
            binding.write_text(proposal['binding'],encoding='utf-8')
            if (copied/'local/kit.json').exists():
                kit = Path(read(copied/'local/kit.json')['kit'])
                blind.audit(kit)
            else:
                kit = local_kit(copied,attempt_workspace/'native',bound,binding)
            proof = kit/'proof'
            proof.mkdir(exist_ok=True)
            plan = json.loads(proposal['plan_json'])
            if plan.get('kind') not in ('whole-program-invariant','source-induction','decomposed'):
                raise ValueError('Unsupported proof kind')
            write(proof/'plan.json',plan)
            (proof/'proof.md').write_text(proposal['proof'],encoding='utf-8')
            if plan['kind'] == 'decomposed':
                if not 1 <= len(proposal['lemmas']) <= 24:
                    raise ValueError('Use between one and 24 native lemmas')
                if len({lemma['name'] for lemma in proposal['lemmas']}) != len(proposal['lemmas']):
                    raise ValueError('Lemma filenames must be distinct')
                if {lemma['file'] for lemma in plan.get('lemmas',[])} != {lemma['name'] for lemma in proposal['lemmas']}:
                    raise ValueError('Proof plan and supplied lemma files differ')
                (proof/'lemmas').mkdir(exist_ok=True)
                for lemma in proposal['lemmas']:
                    if Path(lemma['name']).name != lemma['name'] or not lemma['name'].endswith('.scl'):
                        raise ValueError('Use a simple SCL lemma filename')
                    (proof/'lemmas'/lemma['name']).write_text(lemma['source'],encoding='utf-8')
            else:
                (proof/'harness.scl').write_text(proposal['harness_scl'],encoding='utf-8')
            native_command(kit,['evaluation.formal.blind','pin','--directory','.','--package','proof'],attempt_logs,'pin')
            native_command(kit,['evaluation.formal','prepare','--task',validate(job)['task_id'],'--candidate','candidate.scl',
                '--proof-package','proof','--output','runs/attempt-01'],attempt_logs,'prepare')
            native_command(kit,['evaluation.formal','run','--work','runs/attempt-01','--tools','../tools.json'],
                           attempt_logs,'native',max(180,90*len(proposal['lemmas'])+90))
            selected = kit/'runs/attempt-01'
            last_completed = (selected,copied)
            result = engine.report(selected)['results'][0]
            if result['verdict'] in ('PROVED','DISPROVED'):
                break
            feedback = dict(proposal=proposal,evidence=evidence_text(selected))
        if selected is not None and not (job/'local/status.json').exists():
            descriptor = read(copied / 'local/kit.json')
            kit = Path(descriptor['kit']).resolve()
            if not kit.is_relative_to(workspace.resolve()):
                raise ValueError('The native kit escaped its verification workspace')
            blind.audit(kit)
            if selected.exists():
                # Only the host imports results and claims independent review.
                local = job / 'local'
                local.mkdir(exist_ok=True)
                for name in ('kit.json', 'candidate.scl', 'binding.md'):
                    if (copied / 'local' / name).exists():
                        shutil.copyfile(copied / 'local' / name, local / name)
                reviewed, review = False, None
                result = engine.report(selected)
                evidence = evidence_text(selected)
                if result['results'][0]['verdict'] in ('PROVED', 'DISPROVED') and evidence['complete']:
                    review_prompt = (AGENT / 'proof-review.md').read_text(encoding='utf-8')
                    review_prompt += '\nSupplied inputs:\n' + json.dumps(dict(original=payload,proposal=proposal,evidence=evidence,
                        candidate_sha256=digest(job/'candidate.st'),native_result_sha256=digest(selected/'result.json')))
                    try:
                        if not completed_call(logs/'review'):
                            call_model(logs / 'review', workspace, config, key, runtime_root,
                                       review_prompt, config.get('review_timeout_seconds', 600), REVIEW_SCHEMA)
                        decision = read(logs / 'review/response.json')
                        review = logs / 'review/review.md'
                        review.write_text(decision['review'], encoding='utf-8')
                        reviewed = (decision.get('complete') is True and bool(decision['review'].strip())
                                    and decision.get('candidate_sha256') == digest(job / 'candidate.st')
                                    and decision.get('native_result_sha256') == digest(selected / 'result.json'))
                    except TransportPending:
                        raise
                    except (OSError,ValueError,KeyError,TypeError) as error:
                        write(logs/'review-error.json',dict(error=str(error),source_review='pending'))
                if not (selected/'evidence.zip').exists():
                    engine.pack(selected)
                if not (job/'local/receipt.json').exists():
                    collect_local(job, selected, review, reviewed)
            else:
                record_local(job, 'UNKNOWN', 'The proof worker produced a binding but no terminal native run; inspect worker evidence.')
        elif not (job/'local/status.json').exists():
            record_local(job,'UNKNOWN','No native proof attempt was completed.')
    except TransportPending:
        raise
    except Exception as error:
        reason = str(error).replace(key, '[REDACTED]') if key else str(error)
        write(logs/'worker-error.json',dict(error=reason))
        if last_completed and not (job/'local/receipt.json').exists() and not (job/'local/status.json').exists():
            # A later provider outage must not erase an executed native attempt.
            selected,copied = last_completed
            local = job/'local'
            local.mkdir(exist_ok=True)
            try:
                for name in ('kit.json','candidate.scl','binding.md'):
                    shutil.copyfile(copied/'local'/name,local/name)
                if not (selected/'evidence.zip').exists():
                    engine.pack(selected)
                collect_local(job,selected,review_complete=False)
            except (OSError,ValueError,KeyError) as collection_error:
                record_local(job,'ERROR',reason+'; native collection failed: '+str(collection_error))
        elif not (job / 'local/receipt.json').exists() and not (job / 'local/status.json').exists():
            record_local(job, 'ERROR', reason)
    finally:
        # Archive authored proof material, native evidence and frozen inputs,
        # including failed attempts. Authentication lives in a separate runtime.
        shutil.make_archive(str(logs / 'workspace-evidence'), 'zip', workspace)
        if not (job / 'web').exists():
            record_web_blocker(job)
    return assess(job)
