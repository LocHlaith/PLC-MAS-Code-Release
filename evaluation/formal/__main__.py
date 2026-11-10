"""Prepare fixed-contract proof work items and execute installed PLCverif."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(__file__).with_name('cases')
HISTORY = ROOT/'evaluation/results/reference/formal/reference-v21'
CONTRACT_VERSIONS = ('current', '2.0', '2.1')


def digest(path):
    return hashlib.sha256(artifact_bytes(Path(path))).hexdigest()


def artifact_bytes(path):
    if path.is_file():
        return path.read_bytes()
    for folder in path.parents:
        archive = folder/'evidence.zip'
        if archive.is_file():
            with zipfile.ZipFile(archive) as bundle:
                try:
                    return bundle.read(path.relative_to(folder).as_posix())
                except KeyError as error:
                    raise FileNotFoundError(str(path)) from error
    raise FileNotFoundError(str(path))


def artifact_exists(path):
    try:
        artifact_bytes(path)
        return True
    except FileNotFoundError:
        return False


def read(path):
    return json.loads(artifact_bytes(Path(path)).decode('utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')


def tasks(contract_version='current'):
    if contract_version == '2.0':
        from datasets.tools.dataset import expected_records
        return {task['id']: task for task in expected_records(include_errata=False)}
    if contract_version == '2.1':
        return {folder.name: read(folder/'task.json') for folder in sorted(HISTORY.iterdir())
                if folder.is_dir() and (folder/'manifest.json').exists()}
    if contract_version != 'current':
        raise ValueError('Select current, frozen 2.0, or recorded 2.1 contracts')
    return {t['id']: t for name in ('course_public', 'library_primitives', 'process_control')
            for t in read(ROOT/'datasets'/name/'tasks.json')}


def bind_fifo(source, element_type):
    """Specialize only the two approved payload declarations; retain the body."""
    scalar = r'(?:BOOL|BYTE|WORD|DWORD|LWORD|SINT|USINT|INT|UINT|DINT|UDINT|LINT|ULINT|REAL|LREAL|TIME|LTIME|DATE|TOD|LTOD|DT|LDT|CHAR|WCHAR)'
    if not re.fullmatch(scalar, element_type, re.I):
        raise ValueError('Select an IEC scalar element type supported by the target')
    source, n = re.subn(r'(?im)^(\s*item\s*:\s*)BOOL(;)', rf'\g<1>{element_type}\2', source)
    source, m = re.subn(r'(?im)^(\s*buffer\s*:\s*ARRAY\[\*\]\s+OF\s+)BOOL(;)', rf'\g<1>{element_type}\2', source)
    if (n, m) != (1, 1):
        raise ValueError('The typed FIFO template declarations changed')
    return source


def prepare(task_id, candidate, output, harness=None, element_type=None, proof_package=None,
            contract_version='current'):
    task = tasks(contract_version)[task_id]
    case_dir = CASES/task_id
    default_package = HISTORY/task_id if contract_version == '2.1' else case_dir
    case = read(case_dir/'case.json')
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    original = Path(candidate).resolve() if candidate else default_package/('candidate.scl' if contract_version == '2.1' else 'reference.scl')
    (output/'candidate.scl').write_bytes(artifact_bytes(original))
    bindings = {}
    if element_type:
        if candidate or task_id != 'CP-018':
            raise ValueError('--element-type specializes the CP-018 reference template only')
        shutil.copyfile(output/'candidate.scl', output/'template.scl')
        source = bind_fifo((output/'candidate.scl').read_text(encoding='utf-8-sig'), element_type)
        (output/'candidate.scl').write_text(source, encoding='utf-8', newline='\n')
        bindings = dict(kind='typed-fifo', element_type=element_type.upper(), template_sha256=digest(original))
    write(output/'task.json', task)
    package = Path(proof_package).resolve() if proof_package else default_package
    plan = read(package/'plan.json') if artifact_exists(package/'plan.json') else dict(
        kind='unimplemented', covered_properties=[],
        missing_obligations=['Implement and review this case-specific proof against the selected contract.'])
    selected_harness = Path(harness).resolve() if harness else package/'harness.scl'
    if artifact_exists(selected_harness):
        (output/'harness.scl').write_bytes(artifact_bytes(selected_harness))
        source = (output/'candidate.scl').read_text(encoding='utf-8-sig')
        runtime = Path(__file__).with_name('runtime.scl').read_text(encoding='utf-8')
        (output/'runtime.scl').write_text(runtime, encoding='utf-8', newline='\n')
        native = '//#COMPATIBLITY_LEVEL Tia1500\n' + runtime + '\n' + source + '\n' + (output/'harness.scl').read_text(encoding='utf-8-sig')
        (output/'input.scl').write_text(native, encoding='utf-8', newline='\n')
    write(output/'plan.json', plan)
    if artifact_exists(package/'proof.md'):
        (output/'proof.md').write_bytes(artifact_bytes(package/'proof.md'))
    if plan.get('lemmas'):
        (output/'lemmas').mkdir()
        for lemma in plan['lemmas']:
            name = lemma['file']
            if Path(name).name != name:
                raise ValueError('Lemma files must be simple names within the proof package')
            (output/'lemmas'/name).write_bytes(artifact_bytes(package/'lemmas'/name))
    manifest = dict(task_id=task_id, original_candidate=str(original),
                    candidate_sha256=digest(output/'candidate.scl'),
                    question_sha256=task['prompt_sha256'],
                    evaluation_prompt_sha256=task['evaluation_prompt_sha256'],
                    specification_version=task['formal_specification']['version'],
                    contract_set=contract_version,
                    required_properties=[p['id'] for p in task['formal_specification']['properties']],
                    entry_point=case['entry_point'], bindings=bindings,
                    inputs={p.relative_to(output).as_posix(): digest(p) for p in output.rglob('*') if p.is_file()})
    write(output/'manifest.json', manifest)
    return output


def validate_work(work):
    work = Path(work)
    manifest = read(work/'manifest.json')
    for name, expected in manifest['inputs'].items():
        if digest(work/name) != expected:
            raise ValueError('Prepared input changed: ' + name)
    return manifest


def run(work, tools):
    from .native import execute
    work = Path(work).resolve()
    manifest = validate_work(work)
    if (work/'result.json').exists():
        raise ValueError('Use a fresh work directory for each execution')
    plan = read(work/'plan.json')
    if plan.get('kind') == 'decomposed':
        from .decomposed import execute
        result = execute(work, read(tools), manifest, plan)
    elif not (work/'input.scl').exists():
        result = dict(task_id=manifest['task_id'], verdict='UNKNOWN', native_result=None,
                      reason='No reviewed native proof package for this case',
                      missing_obligations=plan['missing_obligations'])
    else:
        try:
            result = execute(work, read(tools), manifest, plan)
        except (OSError, ValueError, KeyError) as error:
            result = dict(task_id=manifest['task_id'], verdict='ERROR', native_result=None, reason=str(error))
    result.update(candidate_sha256=manifest['candidate_sha256'],
                  task_sha256=digest(work/'task.json'), plan_sha256=digest(work/'plan.json'))
    write(work/'result.json', result)
    return result


def report(directory):
    rows = []
    for path in sorted(Path(directory).rglob('result.json')):
        if not (path.parent/'manifest.json').exists():
            continue
        row = read(path)
        if row.get('scope') == 'lemma':
            continue
        manifest = {}
        try:
            manifest = validate_work(path.parent)
            if row['candidate_sha256'] != manifest['candidate_sha256']:
                raise ValueError('Result source does not match prepared source')
            if row['task_sha256'] != digest(path.parent/'task.json') or row['plan_sha256'] != digest(path.parent/'plan.json'):
                raise ValueError('Result contract or proof plan changed')
            from .native import audit_execution
            if artifact_exists(path.parent/'execution.json'):
                audit_execution(path.parent)
                if row.get('execution_sha256') != digest(path.parent/'execution.json'):
                    raise ValueError('Execution receipt changed')
            for lemma in row.get('lemmas', []):
                child = path.parent/'native'/lemma['name']
                if digest(child/'result.json') != lemma['result_sha256']:
                    raise ValueError('Lemma result changed: '+lemma['name'])
                if read(child/'result.json').get('execution_sha256') != digest(child/'execution.json'):
                    raise ValueError('Lemma execution receipt changed: '+lemma['name'])
                audit_execution(child)
        except (ValueError, KeyError, OSError) as error:
            row = dict(row, verdict='ERROR', reason=str(error))
        rows.append(dict(task_id=row['task_id'], verdict=row['verdict'], native_result=row.get('native_result'),
                         specification_version=manifest.get('specification_version'),
                         contract_set=manifest.get('contract_set', 'recorded'),
                         evaluation_prompt_sha256=manifest.get('evaluation_prompt_sha256'),
                         checker_result=row.get('checker_result'), proof_method=row.get('proof_method'),
                         reason=row.get('reason'), evidence=str(path.resolve())))
    counts = dict(Counter(row['verdict'] for row in rows))
    return dict(runs=len(rows), distinct_tasks=len({r['task_id'] for r in rows}), outcomes=counts,
                contract_versions=dict(Counter(r['specification_version'] for r in rows)), results=rows)


def pack(work):
    """Keep the readable verdict/manifest and one exact native evidence bundle."""
    work = Path(work).resolve()
    if (work/'evidence.zip').exists():
        raise ValueError('Work item is already packed')
    before = report(work)
    archive = work/'evidence.zip'
    files = [p for p in work.rglob('*') if p.is_file() and p not in (work/'result.json', work/'manifest.json')]
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in files:
            bundle.write(path, path.relative_to(work).as_posix())
    with zipfile.ZipFile(archive) as bundle:
        for path in files:
            if bundle.read(path.relative_to(work).as_posix()) != path.read_bytes():
                raise ValueError('Evidence bundle did not preserve '+str(path))
    for path in files:
        assert path.resolve().is_relative_to(work)
        path.unlink()
    for path in sorted((p for p in work.rglob('*') if p.is_dir()), key=lambda p:len(p.parts), reverse=True):
        path.rmdir()
    if report(work) != before:
        raise ValueError('Packed evidence changed its assessed outcome')
    return dict(work=str(work), archive_sha256=digest(archive), files=len(files))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    listing = commands.add_parser('list')
    prep = commands.add_parser('prepare')
    prep.add_argument('--task', required=True, choices=sorted(tasks()))
    prep.add_argument('--candidate', type=Path)
    prep.add_argument('--harness', type=Path)
    prep.add_argument('--proof-package', type=Path, help='Reviewed plan.json, proof.md and harness.scl or lemmas; contract still comes from the task dataset')
    prep.add_argument('--element-type')
    prep.add_argument('--output', required=True, type=Path)
    native = commands.add_parser('run')
    native.add_argument('--work', required=True, type=Path)
    native.add_argument('--tools', required=True, type=Path)
    summary = commands.add_parser('report')
    summary.add_argument('--directory', required=True, type=Path)
    packing = commands.add_parser('pack')
    packing.add_argument('--work', required=True, type=Path)
    batch = commands.add_parser('batch')
    batch.add_argument('--tasks', help='Comma-separated task IDs; default all fifty')
    batch.add_argument('--candidate-directory', type=Path, help='Files named TASK-ID.scl; omit for references')
    batch.add_argument('--output', required=True, type=Path)
    batch.add_argument('--tools', required=True, type=Path)
    for command in (listing, prep, batch):
        command.add_argument('--contract-version', choices=CONTRACT_VERSIONS, default='current',
                             help='Current dataset, original 2.0, or immutable recorded 2.1 proof packages')
    args = parser.parse_args()
    if args.command == 'list':
        selected_tasks = tasks(args.contract_version)
        data = []
        for key, task in sorted(selected_tasks.items()):
            package = HISTORY/key if args.contract_version == '2.1' else CASES/key
            plan = read(package/'plan.json')
            data.append(dict(task_id=key, reference=str((package/('candidate.scl' if args.contract_version == '2.1' else 'reference.scl')).resolve()),
                             specification_version=task['formal_specification']['version'],
                             native_package=plan['kind'] != 'unimplemented', proof_method=plan['kind'],
                             proof_contract_matches=plan.get('evaluation_prompt_sha256') == task['evaluation_prompt_sha256']))
    elif args.command == 'prepare':
        data = dict(work=str(prepare(args.task, args.candidate, args.output, args.harness, args.element_type,
                                    args.proof_package, args.contract_version)))
    elif args.command == 'run':
        data = run(args.work, args.tools)
    elif args.command == 'batch':
        selected = args.tasks.split(',') if args.tasks else sorted(tasks(args.contract_version))
        args.output.mkdir(parents=True, exist_ok=False)
        for key in selected:
            candidate = args.candidate_directory/(key+'.scl') if args.candidate_directory else None
            work = prepare(key, candidate, args.output/key, contract_version=args.contract_version)
            row = run(work, args.tools)
            print(key, row['verdict'], row.get('reason', ''), flush=True)
        data = report(args.output)
        write(args.output/'summary.json', data)
    elif args.command == 'pack':
        data = pack(args.work)
    else:
        data = report(args.directory)
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
