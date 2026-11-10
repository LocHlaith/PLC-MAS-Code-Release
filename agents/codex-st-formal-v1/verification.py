"""Bind local PLCverif and browser checks to one candidate and fixed contract."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import uuid

from formal_state import synchronized

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / '.agents/skills/plcmodelchecker-web'
SITE = 'https://verify.agents4ics.com/'
sys.path.insert(0, str(ROOT))
from evaluation.formal import blind
from evaluation.formal import __main__ as engine


def read(path):
    for attempt in range(8):
        try:
            return json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(min(0.05 * (2 ** attempt), 1))


def write(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')
    try:
        for attempt in range(8):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(min(0.05 * (2 ** attempt), 1))
    finally:
        temporary.unlink(missing_ok=True)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def render(solution, platform):
    if platform == 'tia':
        sys.path.insert(0, str(ROOT / 'evaluation'))
        from tia.adapter import render_solution
        return render_solution(solution)
    if platform != 'codesys':
        raise ValueError('Select codesys or tia')
    endings = dict(function_block='END_FUNCTION_BLOCK', function='END_FUNCTION', program='END_PROGRAM')
    parts = [d['declaration'].strip() for d in solution['duts']]
    for pou in solution['pous']:
        parts.append(pou['declaration'].strip() + '\n' + pou['implementation'].strip() + '\n' + endings[pou['kind']])
    return '\n\n'.join(parts) + '\n'


def public_contract(task):
    keys = ('id', 'collection', 'prompt', 'prompt_sha256', 'entry_point', 'interface', 'evaluation_prompt_sha256')
    result = {k: task[k] for k in keys if k in task}
    # Explicit selection prevents test cases, expected outputs and reference
    # solutions from entering the verifier's work item.
    result['formal_specification'] = {k: task['formal_specification'][k]
                                     for k in blind.SPEC_FIELDS if k in task['formal_specification']}
    return result


def prepare(task, solution_path, output, platform, compiled_sha256, generation_visible=False):
    solution_path, output = Path(solution_path), Path(output).resolve()
    original = solution_path.read_bytes()
    if hashlib.sha256(original).hexdigest() != compiled_sha256:
        raise ValueError('Candidate differs from the artifact accepted by the compiler')
    solution = json.loads(original.decode('utf-8-sig'))
    source = render(solution, platform)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'solution.json').write_bytes(original)
    (output / 'candidate.st').write_text(source, encoding='utf-8', newline='\n')
    write(output / 'task.json', public_contract(task))
    for name in ('EXECUTION_CONTRACT.md', 'FORMAL_SPECIFICATIONS.md'):
        shutil.copyfile(ROOT / 'datasets' / name, output / name)
    shutil.copytree(SKILL, output / '.agents/skills/plcmodelchecker-web')
    shutil.copytree(ROOT / blind.SKILL, output / blind.SKILL)
    files = {p.relative_to(output).as_posix(): digest(p) for p in output.rglob('*') if p.is_file()}
    write(output / 'handoff.json', dict(format='plc-mas-integrated-verification-v1',
          task_id=task['id'], platform=platform, entry_point=solution['entry_point'],
          site_url=SITE, specification_version=task['formal_specification']['version'],
          candidate_file='candidate.st', task_file='task.json',
          source_artifact_sha256=compiled_sha256, inputs=files,
          skills=dict(local=(blind.SKILL / 'SKILL.md').as_posix(),
                      web='.agents/skills/plcmodelchecker-web/SKILL.md'),
          backends=dict(local=dict(status='PENDING', dialect='Siemens SCL', binding_required=platform == 'codesys'),
                        web=dict(status='PENDING', site_url=SITE)),
          output_directory='web/attempt-01',
          status='ready', submitted=False,
          formal_specification_disclosed_to='generation_and_verification' if generation_visible else 'verification_only',
          instruction='Execute both bundled skills against these same frozen inputs. Prepare a local blind kit with verification.py local-kit, then collect its packed evidence. Submit the original source through the web skill. No reference answers or private tests are needed.'))
    return output


def validate(work):
    work = Path(work)
    handoff = read(work / 'handoff.json')
    for name, expected in handoff['inputs'].items():
        if digest(work / name) != expected:
            raise ValueError('Verification input changed: ' + name)
    return handoff


def same_contract(left, right):
    keys = ('id', 'prompt', 'prompt_sha256', 'evaluation_prompt_sha256', 'formal_specification')
    return all(left.get(k) == right.get(k) for k in keys)


def local_kit(work, kit, candidate=None, binding=None):
    """Reuse the existing answer-free exporter, never a solved case package."""
    work, kit = Path(work).resolve(), Path(kit).resolve()
    handoff = validate(work)
    if (work / 'local').exists():
        raise FileExistsError('Use a fresh verification job for a different local binding')
    task = read(work / 'task.json')
    current = public_contract(engine.tasks()[handoff['task_id']])
    if not same_contract(task, current):
        raise ValueError('The current dataset differs from the frozen contract; do not change this job')
    candidate = Path(candidate).resolve() if candidate else work / 'candidate.st'
    selected_sha256 = digest(candidate)
    adapted = selected_sha256 != handoff['inputs']['candidate.st']
    if (adapted or handoff['platform'] == 'codesys') and not binding:
        raise ValueError('Provide the SCL binding and a correspondence argument for the original source')
    argument = Path(binding).read_bytes() if binding else None
    if argument is not None and not argument.strip():
        raise ValueError('The binding argument is empty')
    # The existing exporter requires an external kit and an explicit entry
    # name, so no reference source, case proof or test answer is consulted.
    blind.export(handoff['task_id'], candidate, kit, entry_point=handoff['entry_point'])
    if digest(kit / 'candidate.scl') != selected_sha256:
        raise ValueError('The selected native candidate changed during export')
    native_task = read(kit / blind.audit(kit)['task_file'])[0]
    if not same_contract(task, native_task):
        raise ValueError('The local export does not match the shared frozen contract')
    if adapted or handoff['platform'] == 'codesys':
        # Make the concrete source available to the local proof role, rather
        # than asking it to certify a mapping it cannot inspect. Extend the
        # trusted export before handing it to that role, sealing all additions.
        folder = kit / 'binding'
        folder.mkdir()
        (folder / 'original.st').write_bytes((work / 'candidate.st').read_bytes())
        (folder / 'original.solution.json').write_bytes((work / 'solution.json').read_bytes())
        (folder / 'argument.md').write_bytes(argument)
        exported = blind.audit(kit)
        exported['source_binding'] = dict(original_source='binding/original.st',
            original_artifact='binding/original.solution.json', argument='binding/argument.md',
            original_sha256=handoff['inputs']['candidate.st'], native_sha256=digest(kit / 'candidate.scl'))
        exported['files'].update({p.relative_to(kit).as_posix(): digest(p) for p in folder.iterdir()})
        write(kit / 'handoff.json', exported)
        blind.audit(kit)
    local = work / 'local'
    local.mkdir()
    (local / 'candidate.scl').write_bytes((kit / 'candidate.scl').read_bytes())
    if argument is not None:
        (local / 'binding.md').write_bytes(argument)
    write(local / 'kit.json', dict(kit=str(kit), candidate_sha256=digest(local / 'candidate.scl'),
          original_candidate_sha256=handoff['inputs']['candidate.st'],
          contract_sha256=handoff['inputs']['task.json'],
          binding_sha256=digest(local / 'binding.md') if argument is not None else None,
          binding_required=adapted or handoff['platform'] == 'codesys'))
    return kit


def collect_local(work, run, review=None, review_complete=False):
    """Import packed results only after the existing engine audits its seals."""
    work, run = Path(work).resolve(), Path(run).resolve()
    handoff = validate(work)
    local = work / 'local'
    descriptor = read(local / 'kit.json')
    kit = Path(descriptor['kit'])
    blind.audit(kit)
    if not run.is_relative_to(kit.resolve()):
        raise ValueError('Collect a run from the exported blind kit')
    rows = engine.report(run)['results']
    if len(rows) != 1 or rows[0]['task_id'] != handoff['task_id']:
        raise ValueError('The native run is missing or belongs to another task')
    if engine.read(run / 'manifest.json')['candidate_sha256'] != descriptor['candidate_sha256']:
        raise ValueError('The native run checked a different candidate')
    if not same_contract(read(work / 'task.json'), engine.read(run / 'task.json')):
        raise ValueError('The native run checked a different contract')
    if not (run / 'evidence.zip').exists():
        raise ValueError('Pack the run with the existing formal engine before collecting')
    argument = Path(review).read_bytes() if review else None
    if review_complete and (argument is None or not argument.strip()):
        raise ValueError('A completed source/binding review needs its written argument')
    target = local / 'attempt-01'
    if (local/'receipt.json').exists():
        raise FileExistsError('Retain the collected native outcome')
    target.mkdir(exist_ok=True)
    for name in ('manifest.json', 'result.json', 'evidence.zip'):
        shutil.copyfile(run / name, target / name)
    if argument is not None:
        (target / 'review.md').write_bytes(argument)
    files = [local / 'candidate.scl', local / 'kit.json'] + list(target.iterdir())
    if (local / 'binding.md').exists():
        files.append(local / 'binding.md')
    write(local / 'receipt.json', dict(original_candidate_sha256=handoff['inputs']['candidate.st'],
          contract_sha256=handoff['inputs']['task.json'], review_complete=review_complete,
          inputs={p.relative_to(local).as_posix(): digest(p) for p in files}))
    return assess_local(work)


def record_local(work, status, reason):
    if status not in ('BLOCKED', 'ERROR', 'UNKNOWN') or not reason.strip():
        raise ValueError('Record a concrete local limitation, not a proof verdict')
    work = Path(work)
    handoff = validate(work)
    local = work / 'local'
    local.mkdir(exist_ok=True)
    path = local / 'status.json'
    if path.exists() or (local / 'receipt.json').exists():
        raise FileExistsError('Retain the existing local outcome; use a fresh attempt for a retry')
    write(path, dict(status=status, reason=reason,
                    original_candidate_sha256=handoff['inputs']['candidate.st'],
                    contract_sha256=handoff['inputs']['task.json']))
    return assess_local(work)


def assess_local(work):
    work = Path(work)
    row = dict(status='PENDING', verdict=None, original_program_proved=False)
    try:
        handoff = validate(work)
        local = work / 'local'
        if not (local / 'receipt.json').exists():
            if (local / 'status.json').exists():
                outcome = read(local / 'status.json')
                if outcome['original_candidate_sha256'] != handoff['inputs']['candidate.st'] or outcome['contract_sha256'] != handoff['inputs']['task.json']:
                    raise ValueError('Local limitation belongs to a different candidate or contract')
                if outcome['status'] not in ('BLOCKED', 'ERROR', 'UNKNOWN'):
                    raise ValueError('A local status record cannot certify a proof')
                row.update(status=outcome['status'], reason=outcome['reason'])
            return row
        receipt = read(local / 'receipt.json')
        for name, expected in receipt['inputs'].items():
            if digest(local / name) != expected:
                raise ValueError('Local proof evidence changed: ' + name)
        if receipt['original_candidate_sha256'] != handoff['inputs']['candidate.st'] or receipt['contract_sha256'] != handoff['inputs']['task.json']:
            raise ValueError('Local evidence belongs to a different source or contract')
        rows = engine.report(local / 'attempt-01')['results']
        if len(rows) != 1 or rows[0]['task_id'] != handoff['task_id']:
            raise ValueError('Local evidence does not contain this task')
        verdict = rows[0]['verdict']
        reviewed = receipt['review_complete']
        status = 'UNKNOWN' if verdict in ('PROVED', 'DISPROVED') and not reviewed else verdict
        row.update(status=status, verdict=verdict, source_review='complete' if reviewed else 'pending',
                   original_program_proved=status == 'PROVED',
                   evidence=str((local / 'attempt-01/result.json').resolve()),
                   proof_basis='PLCverif evidence plus reviewed source/model, binding and mathematical arguments; prose is not machine-checked.')
    except (OSError, ValueError, KeyError, TypeError) as error:
        row.update(status='ERROR', reason=str(error))
    return row


def assess_web(work):
    work = Path(work)
    handoff = read(work / 'handoff.json')
    row = dict(task_id=handoff['task_id'], status='PENDING', evidence=None,
               original_program_proved=False)
    try:
        validate(work)
        result_path = work / handoff['output_directory'] / 'web-result.json'
        if not result_path.exists():
            return row
        result = read(result_path)
        if result['site_url'] != SITE or result['task_id'] != handoff['task_id']:
            raise ValueError('Web result belongs to a different site or task')
        if result['specification_version'] != handoff['specification_version']:
            raise ValueError('Web result uses a different contract version')
        if result['sha256'].get('candidate.st') != handoff['inputs']['candidate.st']:
            raise ValueError('Web result belongs to a different candidate')
        if result['sha256'].get('contract.json') != handoff['inputs']['task.json']:
            raise ValueError('Web result belongs to a different fixed contract')
        assessment = result['assessment']
        if assessment not in ('WEB_PASS', 'WEB_FAIL', 'UNKNOWN', 'ERROR', 'BLOCKED'):
            raise ValueError('Unknown website assessment')
        if assessment in ('WEB_PASS', 'WEB_FAIL') and (result.get('submitted') is not True or not result.get('site_result')):
            raise ValueError('A website outcome requires an observed submission and terminal result')
        if assessment in ('WEB_PASS', 'WEB_FAIL'):
            files = result.get('evidence_files', [])
            if not files or not any(Path(name).name == 'web-evidence.txt' for name in files):
                raise ValueError('Website output evidence is missing')
            for name in files + ['candidate.st', 'contract.json', 'properties.txt']:
                path = (result_path.parent / name).resolve()
                if not path.is_relative_to(result_path.parent.resolve()) or not path.is_file():
                    raise ValueError('Evidence must be a file inside this web attempt: ' + name)
                if digest(path) != result['sha256'].get(name):
                    raise ValueError('Website evidence changed or lacks a fingerprint: ' + name)
        required = {p['id'] for p in read(work / 'task.json')['formal_specification']['properties']}
        covered = set(result.get('checked_property_ids', []))
        if not covered.issubset(required):
            raise ValueError('Web result lists unknown task properties')
        row.update(status=assessment, evidence=str(result_path.resolve()),
                   checked_property_ids=sorted(covered), missing_property_ids=sorted(required - covered),
                   method_and_bound=result.get('method_and_bound'),
                   counterexample_confirmed=result.get('counterexample_confirmed', False))
    except (OSError, ValueError, KeyError, TypeError) as error:
        row.update(status='ERROR', reason=str(error))
    return row


def combine(local, web):
    disproved = local['status'] == 'DISPROVED' or (web['status'] == 'WEB_FAIL' and web.get('counterexample_confirmed'))
    if local['status'] == 'PROVED' and disproved:
        verdict = 'CONFLICT'
    elif disproved:
        verdict = 'DISPROVED'
    elif local['status'] == 'PROVED' and web['status'] == 'WEB_FAIL':
        verdict = 'REVIEW_REQUIRED'
    elif local['status'] == 'PROVED':
        verdict = 'PROVED'
    elif 'ERROR' in (local['status'], web['status']):
        verdict = 'ERROR'
    elif 'PENDING' in (local['status'], web['status']):
        verdict = 'PENDING'
    else:
        verdict = 'UNKNOWN'
    return dict(status=verdict, original_program_proved=verdict == 'PROVED',
                execution_complete='PENDING' not in (local['status'], web['status']), local=local, web=web)


def assess(work):
    return dict(task_id=read(Path(work) / 'handoff.json')['task_id'],
                **combine(assess_local(work), assess_web(work)))


def report_data(directory):
    directory = Path(directory)
    manifest = directory / 'manifest.json'
    task_ids = read(manifest).get('task_ids') if manifest.exists() else None
    paths = (sorted(directory.rglob('handoff.json')) if task_ids is None else
             [directory / task / 'formal/handoff.json' for task in task_ids
              if (directory / task / 'formal/handoff.json').exists()])
    rows = [assess(p.parent) for p in paths
            if read(p).get('format') == 'plc-mas-integrated-verification-v1']
    return dict(jobs=len(rows),
                  outcomes=dict(Counter(r['status'] for r in rows)), results=rows,
                  scope='One frozen candidate/contract, local PLCverif evidence and separate website checks. Generation/compilation scores remain separate.')


@synchronized
def report(directory):
    result = dict(recorded_at=datetime.now(timezone.utc).isoformat(), **report_data(directory))
    write(Path(directory) / 'formal-summary.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--task', required=True)
    prep.add_argument('--solution', required=True, type=Path)
    prep.add_argument('--compile-result', required=True, type=Path)
    prep.add_argument('--platform', choices=('codesys', 'tia'), default='codesys')
    prep.add_argument('--output', required=True, type=Path)
    native = commands.add_parser('local-kit')
    native.add_argument('--job', required=True, type=Path)
    native.add_argument('--kit', required=True, type=Path)
    native.add_argument('--candidate', type=Path)
    native.add_argument('--binding', type=Path)
    collect = commands.add_parser('collect-local')
    collect.add_argument('--job', required=True, type=Path)
    collect.add_argument('--run', required=True, type=Path)
    collect.add_argument('--review', type=Path)
    collect.add_argument('--review-complete', action='store_true')
    limitation = commands.add_parser('local-status')
    limitation.add_argument('--job', required=True, type=Path)
    limitation.add_argument('--status', required=True, choices=('BLOCKED', 'ERROR', 'UNKNOWN'))
    limitation.add_argument('--reason', required=True)
    args = parser.parse_args()
    if args.command == 'local-kit':
        print(local_kit(args.job, args.kit, args.candidate, args.binding))
    elif args.command == 'collect-local':
        print(json.dumps(collect_local(args.job, args.run, args.review, args.review_complete), indent=2))
    elif args.command == 'local-status':
        print(json.dumps(record_local(args.job, args.status, args.reason), indent=2))
    else:
        compiled = read(args.compile_result)
        if compiled['status'] != 'pass':
            parser.error('Supply a successful native compilation result')
        task = next(t for c in ('course_public', 'library_primitives', 'process_control')
                    for t in read(ROOT / 'datasets' / c / 'tasks.json') if t['id'] == args.task)
        print(prepare(task, args.solution, args.output, args.platform, compiled['solution_sha256']))
