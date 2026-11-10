"""Run the TIA compiler fixtures through the shared runner backend."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import ROOT, compile_solution, read_json, sha256, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='evaluation/config.tia-portal.deepseek-v4-pro.json')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    config = read_json(ROOT / args.config)
    root = ROOT / args.output
    root.mkdir(parents=True, exist_ok=False)
    declaration = ('FUNCTION_BLOCK "FB_Probe"\nVERSION : 0.1\nVAR_INPUT\n'
                   'InputValue : Bool;\nEND_VAR\nVAR_OUTPUT\nOutputValue : Bool;\nEND_VAR')
    valid = {'entry_point': 'FB_Probe', 'notes': 'Qualification fixture, not a benchmark task.',
             'duts': [], 'pous': [{'name': 'FB_Probe', 'kind': 'function_block',
                                  'declaration': declaration, 'implementation': '#OutputValue := #InputValue;'}]}
    import copy
    invalid = copy.deepcopy(valid)
    uncalled = copy.deepcopy(valid['pous'][0])
    uncalled.update(name='FB_Uncalled', declaration=declaration.replace('FB_Probe', 'FB_Uncalled'),
                    implementation='#OutputValue := #UNDECLARED_QUALIFICATION_SYMBOL;')
    invalid['pous'].append(uncalled)
    mixed = {'entry_point': 'FB_Mixed', 'notes': 'UDT and FC/FB qualification.',
             'duts': [{'name': 'ST_Probe', 'declaration': 'TYPE "ST_Probe"\nVERSION : 0.1\nSTRUCT\nValue : Int;\nEND_STRUCT;\nEND_TYPE'}],
             'pous': [{'name': 'F_Probe', 'kind': 'function',
                       'declaration': 'FUNCTION "F_Probe" : Int\nVERSION : 0.1\nVAR_INPUT\nValue : Int;\nEND_VAR',
                       'implementation': '#F_Probe := #Value + 1;'},
                      {'name': 'FB_Mixed', 'kind': 'function_block',
                       'declaration': 'FUNCTION_BLOCK "FB_Mixed"\nVERSION : 0.1\nVAR_OUTPUT\nItem : "ST_Probe";\nEND_VAR',
                       'implementation': '#Item.Value := "F_Probe"(Value := 1);'}]}
    outcomes = {}
    for name, solution in [('valid', valid), ('invalid_uncalled', invalid), ('mixed_objects', mixed)]:
        folder = root / name
        write_json(folder / 'solution.json', solution)
        result = compile_solution(folder / 'solution.json', folder / 'tia', config)
        outcomes[name] = result['status']
        print(name + ': ' + result['status'], flush=True)
        if result['status'] == 'infrastructure_error':
            break
    expected = {'valid': 'pass', 'invalid_uncalled': 'compile_error', 'mixed_objects': 'pass'}
    write_json(root / 'qualification.json', {'status': 'pass' if outcomes == expected else 'fail',
               'outcomes': outcomes, 'config': args.config,
               'template_sha256': sha256(ROOT / config['tia_template'])})
    if outcomes != expected:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
