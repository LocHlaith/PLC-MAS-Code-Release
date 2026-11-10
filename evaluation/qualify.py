"""Check compiler integration against known valid and invalid ST artifacts."""
import argparse
import copy
from pathlib import Path
from run import ROOT, compile_solution, read_json, sha256, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    config = read_json(ROOT / 'evaluation/config.codesys.deepseek-v4-pro.json')
    root = ROOT / args.output
    root.mkdir(parents=True, exist_ok=False)
    write_json(root / 'qualification.json', {'status': 'running'})
    valid = {'entry_point': 'FB_Probe', 'notes': 'Compiler qualification fixture; not a benchmark candidate.',
             'duts': [], 'pous': [{'name': 'FB_Probe', 'kind': 'function_block',
             'declaration': 'FUNCTION_BLOCK FB_Probe\nVAR_INPUT\nInputValue : BOOL;\nEND_VAR\nVAR_OUTPUT\nOutputValue : BOOL;\nEND_VAR',
             'implementation': 'OutputValue := InputValue;'}]}
    invalid = copy.deepcopy(valid)
    invalid['pous'][0]['implementation'] = 'OutputValue := UNDECLARED_QUALIFICATION_SYMBOL;'
    mixed = {'entry_point': 'ProbeProgram', 'notes': 'POU and DUT import qualification.',
             'duts': [{'name': 'ST_Probe', 'declaration': 'TYPE ST_Probe :\nSTRUCT\nValue : INT;\nEND_STRUCT\nEND_TYPE'}],
             'pous': [
                 {'name': 'F_Probe', 'kind': 'function', 'declaration': 'FUNCTION F_Probe : INT\nVAR_INPUT\nValue : INT;\nEND_VAR', 'implementation': 'F_Probe := Value + 1;'},
                 {'name': 'ProbeProgram', 'kind': 'program', 'declaration': 'PROGRAM ProbeProgram\nVAR\nItem : ST_Probe;\nEND_VAR', 'implementation': 'Item.Value := F_Probe(1);'}]}
    outcomes = {}
    for name, solution in [('valid', valid), ('invalid', invalid), ('mixed_objects', mixed)]:
        folder = root / name
        write_json(folder / 'solution.json', solution)
        result = compile_solution(folder / 'solution.json', folder / 'codesys', config)
        outcomes[name] = result['status']
    passed = outcomes == {'valid': 'pass', 'invalid': 'compile_error', 'mixed_objects': 'pass'}
    write_json(root / 'qualification.json', {'status': 'pass' if passed else 'fail', 'outcomes': outcomes,
               'config': config, 'template_sha256': sha256(ROOT / config['codesys_template']),
               'checks': ['Accept valid ST', 'Reject an undeclared symbol in a forced-linked POU',
                          'Import and link FUNCTION, PROGRAM and DUT objects']})
    assert passed, outcomes
    print(outcomes)


if __name__ == '__main__':
    main()
