"""Reuse intent-v1 generation with one local and web verification workflow."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import sys

AGENT = Path(__file__).resolve().parent
ROOT = AGENT.parents[1]
AGENT_ID = AGENT.name
PARENT = AGENT.with_name('codex-st-intent-v1')
sys.path.insert(0, str(PARENT))
spec = importlib.util.spec_from_file_location('formal_intent_runner', PARENT / 'runner.py')
intent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(intent)
from verification import blind, prepare, report, validate, same_contract, public_contract, read, digest

# Only the imported runner's namespace changes. Its planner, prompts, schemas,
# platform profiles, compiler adapters and tool restrictions remain inherited.
intent.AGENT, intent.AGENT_ID = AGENT, AGENT_ID
_task, _summary, _dependencies = intent.run_task, intent.summarize, intent.dependency_files


def run_task(task, folder, config, key, runtime_root, profile, planning_source=None):
    if config.get('planning_source_mode') == 'fresh':
        from conditions import install
        from generation import run_task as generate_task
        install()
        record = generate_task(task, folder, config, key, runtime_root, profile, planning_source)
    else:
        record = _task(task, folder, config, key, runtime_root, profile, planning_source)
    return verify_record(task, folder, config, key, runtime_root, record)


def verify_record(task, folder, config, key, runtime_root, record):
    """Complete verification without regenerating an already compiled candidate."""
    verification = dict(status='not_run', reason='No compiled candidate')
    if record['status'] == 'compiled':
        try:
            attempt = next(a for a in record['attempts'] if a.get('compile', {}).get('status') == 'pass')
            source = folder / ('attempt-%02d' % attempt['attempt']) / 'solution.json'
            work = folder / 'formal'
            if (work / 'handoff.json').exists():
                handoff = validate(work)
                if handoff['source_artifact_sha256'] != digest(source) or not same_contract(read(work/'task.json'),public_contract(task)):
                    raise ValueError('Saved verification belongs to a different candidate or contract')
            else:
                work = prepare(task, source, work, config.get('platform', 'codesys'),
                               attempt['compile']['solution_sha256'], config.get('formal_specification_visible',False))
            verification = dict(status='ready', handoff=str(work / 'handoff.json'),
                                skills=['plcverif-blind-verify', 'plcmodelchecker-web'],
                                local_verification='pending', browser_submission='pending')
            if config.get('formal_execution') == 'automatic':
                from worker import verify_candidate
                outcome = verify_candidate(work, config, key, runtime_root)
                verification.update(status='finished', assessment=outcome,
                    local_verification=outcome['local']['status'], browser_submission=outcome['web']['status'])
        except (OSError, ValueError, KeyError) as error:
            verification = dict(status='error', reason=str(error))
    record['formal_verification'] = verification
    intent.baseline.write_json(folder / 'result.json', record)
    return record


def summarize(records, planned):
    result = _summary(records, planned)
    statuses = [r.get('formal_verification', {}).get('status', 'not_run') for r in records]
    result['formal_verification'] = dict(ready=statuses.count('ready'), finished=statuses.count('finished'), errors=statuses.count('error'),
                                       not_run=statuses.count('not_run'),
                                       report='Run --formal-report to combine local PLCverif and website evidence; readiness is not a pass.')
    return result


def dependency_files(platform='codesys'):
    files = _dependencies(platform)
    paths = [p for p in AGENT.rglob('*') if p.is_file() and p.suffix in ('.py', '.json', '.md', '.yaml')]
    paths += [ROOT / '.agents/skills/plcmodelchecker-web/SKILL.md',
              ROOT / '.agents/skills/plcmodelchecker-web/agents/openai.yaml',
              ROOT / '.agents/skills/codex-st-formal-v1/SKILL.md']
    paths += [p for p in (ROOT / '.agents/skills/plcverif-blind-verify').rglob('*') if p.is_file()]
    paths += [ROOT / 'evaluation/formal' / name for name in blind.ENGINE]
    paths += [AGENT/'start.ps1',ROOT/'third_party/plcverif/installation.json']
    paths += [ROOT/'evaluation'/name for name in ('functional.py','functional_cases.py','numeric.py')
              if (ROOT/'evaluation'/name).is_file()]
    paths += [p for p in (ROOT/'evaluation/codesys').glob('*.py')]
    files.update({p.relative_to(ROOT).as_posix(): intent.baseline.sha256(p) for p in paths})
    return files


intent.run_task, intent.summarize, intent.dependency_files = run_task, summarize, dependency_files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config')
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--tasks')
    parser.add_argument('--planning-source', type=Path)
    parser.add_argument('--capability-policy', choices=('stop_known', 'observe'))
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--workers', type=int, choices=range(1,9), default=8)
    parser.add_argument('--compiler-workers', type=int, choices=range(1,3), default=2)
    parser.add_argument('--formal-report', type=Path, help='Combine audited local PLCverif and website evidence without model calls')
    parser.add_argument('--audit', type=Path, help='Apply the inherited generation audit in the new namespace')
    args = parser.parse_args()
    if args.formal_report:
        import json
        print(json.dumps(report(args.formal_report), indent=2))
    elif args.audit:
        if intent.baseline.read_json(args.audit / 'manifest.json')['config'].get('planning_source_mode') == 'fresh':
            from input_audit import audit
            import json
            result = audit(args.audit)
            print(json.dumps(result,indent=2))
            raise SystemExit(0 if result['status'] == 'pass' else 1)
        # The inherited audit imports runner; expose the adapted instance only
        # inside this process, then apply its original prompt/accounting checks.
        sys.modules['runner'] = intent
        from common import load_module
        audit = load_module('formal_intent_audit', PARENT / 'audit.py')
        audit.AGENT_ID = AGENT_ID
        result = audit.audit(args.audit)
        import json
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result['status'] == 'pass' else 1)
    else:
        if not args.config:
            parser.error('--config is required for generation or preflight')
        config = intent.baseline.read_json(ROOT / args.config)
        if config.get('planning_source_mode') == 'fresh':
            from common import load_module
            sys.modules['runner'] = sys.modules[__name__]
            experiment = load_module('formal_independent_experiment', AGENT / 'experiment.py')
            if args.preflight:
                experiment.check_config(config)
                intent.baseline.preflight(config)
                print('Independent formal condition preflight passed')
            else:
                raise SystemExit(0 if experiment.condition(args) else 1)
        else:
            intent.run(args)


if __name__ == '__main__':
    main()
