"""Export an answer-free verification workspace and pin candidate proof inputs."""
from __future__ import annotations

import argparse
from pathlib import Path

from .__main__ import CASES, ROOT, digest, read, tasks, write

COLLECTIONS = ('course_public', 'library_primitives', 'process_control')
ENGINE = ('__init__.py', '__main__.py', 'native.py', 'decomposed.py',
          'sat_induction.py', 'runtime.scl', 'blind.py', 'tools.example.json')
SKILL = Path('.agents/skills/plcverif-blind-verify')
SKILL_FILES = ('SKILL.md', 'agents/openai.yaml', 'references/proof-package.md')
SPEC_FIELDS = ('version', 'semantics', 'conventions', 'properties', 'contract',
               'semantics_sha256')


def export(task_id, candidate, output, contract_version='current', entry_point=None):
    """Copy only public rules, supplied candidate, common engine and the skill."""
    if contract_version not in ('current', '2.0'):
        raise ValueError('Choose current or frozen 2.0 before exporting')
    output, candidate = Path(output).resolve(), Path(candidate).resolve()
    if output.is_relative_to(ROOT.resolve()):
        raise ValueError('Export outside this repository, without its Git history')
    for forbidden in (CASES, ROOT/'evaluation/results/reference'):
        if candidate.is_relative_to(forbidden.resolve()):
            raise ValueError('Supply an independent candidate, not a reference artifact')
    task = tasks(contract_version)[task_id]
    public = {key: task[key] for key in ('id', 'collection', 'prompt', 'prompt_sha256',
                                       'evaluation_prompt_sha256')}
    public['formal_specification'] = {key: task['formal_specification'][key]
                                     for key in SPEC_FIELDS}
    entry_point = entry_point or read(CASES/task_id/'case.json')['entry_point']
    raw = candidate.read_bytes()
    output.mkdir(parents=True, exist_ok=False)

    def copy(source, relative):
        target = output/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(source).read_bytes())

    (output/'candidate.scl').write_bytes(raw)
    for name in ENGINE:
        copy(Path(__file__).with_name(name), 'evaluation/formal/'+name)
    (output/'evaluation/__init__.py').write_text(
        '"""Isolated verification engine; do not import another checkout."""\n', encoding='utf-8')
    for name in SKILL_FILES:
        copy(ROOT/SKILL/name, SKILL/name)
    for name in ('EXECUTION_CONTRACT.md', 'FORMAL_SPECIFICATIONS.md'):
        copy(ROOT/'datasets'/name, 'datasets/'+name)
    for name in COLLECTIONS:
        folder = output/'datasets'/name
        folder.mkdir(parents=True)
        write(folder/'tasks.json', [public] if name == task['collection'] else [])
    case = output/'evaluation/formal/cases'/task_id
    case.mkdir(parents=True)
    write(case/'case.json', dict(task_id=task_id, entry_point=entry_point))
    write(case/'plan.json', dict(kind='unimplemented', covered_properties=[],
                                missing_obligations=['Create a candidate-specific proof package from the supplied rules.']))
    handoff = dict(format='plc-mas-blind-v1', task_id=task_id,
                   contract_version=contract_version,
                   specification_version=public['formal_specification']['version'],
                   task_file='datasets/'+task['collection']+'/tasks.json',
                   candidate='candidate.scl', entry_point=entry_point,
                   skill=(SKILL/'SKILL.md').as_posix(),
                   evaluation_prompt_sha256=task['evaluation_prompt_sha256'],
                   files={p.relative_to(output).as_posix(): digest(p)
                          for p in sorted(output.rglob('*')) if p.is_file()})
    write(output/'handoff.json', handoff)
    audit(output)
    return output


def audit(directory):
    """Check the exported immutable inputs; proof/runs may be added separately."""
    directory = Path(directory).resolve()
    handoff = read(directory/'handoff.json')
    if handoff['format'] != 'plc-mas-blind-v1':
        raise ValueError('Unsupported blind-workspace format')
    for name, expected in handoff['files'].items():
        path = (directory/name).resolve()
        if not path.is_relative_to(directory) or digest(path) != expected:
            raise ValueError('Exported input changed: '+name)
    return handoff


def pin(directory, package):
    """Pin files only; preserve the author's coverage and semantic claims."""
    directory, package = Path(directory).resolve(), Path(package).resolve()
    handoff = audit(directory)
    plan = read(package/'plan.json')
    plan.update(reviewed_source_sha256=digest(directory/handoff['candidate']),
                evaluation_prompt_sha256=handoff['evaluation_prompt_sha256'],
                proof_sha256=digest(package/'proof.md'))
    if plan['kind'] == 'decomposed':
        for lemma in plan['lemmas']:
            if Path(lemma['file']).name != lemma['file']:
                raise ValueError('Use a simple lemma filename')
            lemma['sha256'] = digest(package/'lemmas'/lemma['file'])
    else:
        plan['harness_sha256'] = digest(package/'harness.scl')
    write(package/'plan.json', plan)
    return package/'plan.json'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    exporting = commands.add_parser('export')
    exporting.add_argument('--task', required=True)
    exporting.add_argument('--candidate', type=Path, required=True)
    exporting.add_argument('--output', type=Path, required=True)
    exporting.add_argument('--contract-version', choices=('current', '2.0'), default='current')
    exporting.add_argument('--entry-point')
    checking = commands.add_parser('check')
    checking.add_argument('--directory', type=Path, default=Path.cwd())
    pinning = commands.add_parser('pin')
    pinning.add_argument('--directory', type=Path, default=Path.cwd())
    pinning.add_argument('--package', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'export':
        print(export(args.task, args.candidate, args.output, args.contract_version, args.entry_point))
    elif args.command == 'check':
        handoff = audit(args.directory)
        print(handoff['task_id'], handoff['specification_version'], 'exported inputs unchanged')
    else:
        print(pin(args.directory, args.package))


if __name__ == '__main__':
    main()
