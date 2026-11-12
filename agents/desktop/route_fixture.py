"""Offline test fixture: real agent routing with simulated external operations."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

import catalog
import jobs
import worker


def exercise(agent, model, platform):
    original_load = worker.load
    def load(name, path):
        module = original_load(name, path)
        if hasattr(module, 'baseline'):
            base = module.baseline
            def generate(task, folder, previous, config, key, runtime):
                import hashlib
                declaration = 'FUNCTION_BLOCK FB_Fixture\n'
                interface = []
                for line in task['prompt'].splitlines():
                    cells = [c.strip().replace('`', '') for c in line.strip().strip('|').split('|')]
                    if len(cells) >= 3 and cells[0].lower() in ('input', 'output', 'input/output'):
                        interface.append(dict(direction=cells[0].lower(), name=cells[1], type=cells[2]))
                for direction, keyword in [('input', 'VAR_INPUT'), ('output', 'VAR_OUTPUT'), ('input/output', 'VAR_IN_OUT')]:
                    rows = [r for r in interface if r['direction'] == direction]
                    if rows:
                        declaration += keyword + '\n' + ''.join(r['name'] + ' : ' + r['type'] + ';\n' for r in rows) + 'END_VAR\n'
                solution = dict(entry_point='FB_Fixture', duts=[], pous=[dict(name='FB_Fixture',
                    kind='function_block', declaration=declaration, implementation='')])
                jobs.write(folder / 'solution.json', solution)
                (folder / 'events.jsonl').write_text('', encoding='utf-8')
                return dict(status='pass', solution_sha256=hashlib.sha256((folder / 'solution.json').read_bytes()).hexdigest())
            def compile_solution(path, output, config):
                return dict(status='pass', solution_sha256=base.sha256(path))
            base.generate, base.compile_solution, base.preflight = generate, compile_solution, lambda config: None
        if hasattr(module, 'generate_plan'):
            module.generate_plan = lambda *args, **kwargs: (None, dict(status='invalid_plan'))
        if name == 'desktop_proof_worker':
            def verify(job, *args):
                from verification import validate
                validate(job)
                # No proof is fabricated: this fixture stops at the handoff.
                return dict(status='PENDING', original_program_proved=False)
            module.verify_candidate = verify
        return module
    worker.load = load
    worker.model_key = lambda *args: None
    worker.desktop_auth = lambda *args: []
    with tempfile.TemporaryDirectory(prefix='plc-route-fixture-') as temporary:
        work = Path(temporary) / ('b' * 32)
        work.mkdir()
        payload = catalog.request(dict(agent=agent, model=model, platform=platform, task_id='CP-003', clarification='no_answer'))
        jobs.write(work / 'request.json', payload)
        worker.main(work)
        state = catalog.read(work / 'status.json')
        expected = 'awaiting_web' if agent == 'formal' else 'completed'
        assert state['phase'] == expected, state
        outcome = catalog.read(work / 'outcome.json')
        assert outcome['status'] == 'compiled' and Path(outcome['source']).is_file()
        assert not outcome.get('formal', {}).get('original_program_proved')
        if agent == 'formal':
            job = work / 'candidate/formal'
            public = catalog.read(job / 'task.json')
            assert 'test_cases' not in public['formal_specification']
            from verification import record_local, validate, SITE
            record_local(job, 'UNKNOWN', 'Offline fixture: no native checker invocation.')
            handoff = validate(job)
            result = dict(site_url=SITE, task_id=payload['task']['id'],
                specification_version=handoff['specification_version'], submitted=False,
                assessment='BLOCKED', checked_property_ids=[],
                limitations=['Offline fixture: no browser invocation.'],
                sha256={'candidate.st': handoff['inputs']['candidate.st'], 'contract.json': handoff['inputs']['task.json']})
            target = job / handoff['output_directory'] / 'web-result.json'
            jobs.write(target, result)
            jobs.RUNS = work.parent
            final = jobs.finalize(work.name)
            assessment = final['outcome']['formal']['results'][0]
            assert final['phase'] == 'completed' and assessment['status'] == 'UNKNOWN'
            assert not assessment['original_program_proved']
            result['sha256']['candidate.st'] = '0' * 64
            jobs.write(target, result)
            try:
                jobs.finalize(work.name)
                raise AssertionError('Changed website candidate was accepted')
            except ValueError:
                pass
        return dict(agent=agent, model=model, platform=platform, phase=state['phase'])


if __name__ == '__main__':
    print(json.dumps(exercise(*sys.argv[1:])))
