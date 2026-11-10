"""Check CODESYS compilation and real PLCverif positive/negative controls."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import runner
from common import baseline
from verification import engine, render, write, digest, ROOT
from worker import tool_paths


def qualify(output, config):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    solution = dict(entry_point='Identity', duts=[], pous=[dict(name='Identity', kind='function_block',
        declaration='FUNCTION_BLOCK Identity\nVAR_INPUT\nX : BOOL;\nEND_VAR\nVAR_OUTPUT\nY : BOOL;\nEND_VAR',
        implementation='Y := X;')])
    write(output / 'solution.json', solution)
    (output / 'candidate.st').write_text(render(solution, 'codesys'), encoding='utf-8')
    compiled = baseline.compile_solution(output / 'solution.json', output / 'codesys', config)
    settings = tool_paths()
    write(output / 'tools.json', settings)
    rows = []
    for label, expression, expected in [('positive', '#X', 'PROVED'), ('negative', 'NOT #X', 'DISPROVED')]:
        work = output / label
        work.mkdir()
        candidate = '''FUNCTION_BLOCK Identity
VAR_INPUT X : BOOL; END_VAR
VAR_OUTPUT Y : BOOL; END_VAR
BEGIN
#Y := %s;
END_FUNCTION_BLOCK
''' % expression
        harness = '''FUNCTION_BLOCK FV_Contract
VAR_INPUT X : BOOL; END_VAR
VAR_OUTPUT fv_ok : BOOL := TRUE; END_VAR
VAR uut : Identity; first : BOOL := TRUE; END_VAR
BEGIN
IF #first THEN #fv_ok := #fv_ok AND NOT #uut.Y; #first := FALSE; END_IF;
#uut(X := #X);
#fv_ok := #fv_ok AND (#uut.Y = #X);
END_FUNCTION_BLOCK
'''
        for name, value in [('candidate.scl', candidate), ('harness.scl', harness),
                            ('input.scl', candidate + harness),
                            ('proof.md', 'The positive binding inserts BEGIN and local-variable prefixes only. BOOL assignment and initialization are identical. The monitor checks initial Y=FALSE and Y=X after every call. There are no loops. The negative control deliberately negates X, giving a reachable first-call violation for either Boolean input.\n')]:
            (work / name).write_text(value, encoding='utf-8')
        plan = dict(kind='whole-program-invariant', covered_properties=['P00','P01'],
            native_semantics_complete=True, termination_argument='Straight-line assignment and a finite conditional.',
            reviewed_source_sha256=digest(work / 'candidate.scl'), evaluation_prompt_sha256='synthetic-identity-contract-v1',
            harness_sha256=digest(work / 'harness.scl'), proof_sha256=digest(work / 'proof.md'))
        write(work / 'plan.json', plan)
        write(work / 'task.json', dict(id='QUALIFY', formal_specification=dict(version='fixture-1')))
        write(work / 'manifest.json', dict(task_id='QUALIFY', candidate_sha256=digest(work / 'candidate.scl'),
            evaluation_prompt_sha256='synthetic-identity-contract-v1', specification_version='fixture-1',
            required_properties=['P00','P01'], inputs={p.name:digest(p) for p in work.iterdir()}))
        result = engine.run(work, output / 'tools.json')
        rows.append(dict(control=label, expected=expected, observed=result['verdict'], native=result.get('native_result')))
    success = compiled['status'] == 'pass' and all(r['expected'] == r['observed'] for r in rows)
    record = dict(status='pass' if success else 'fail', compiler=compiled['status'], controls=rows,
                  tools=settings, template_sha256=baseline.sha256(ROOT / config['codesys_template']))
    write(output / 'qualification.json', record)
    print(record)
    return success


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    args = parser.parse_args()
    sys.exit(0 if qualify(args.output, baseline.read_json(args.config)) else 1)
