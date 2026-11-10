"""Compile independent dialect controls on the fixed CODESYS template."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'evaluation'))
from run import compile_solution, now, read_json, sha256, write_json


def artifact(name, variables, body, inputs=''):
    return dict(entry_point=name, notes='Independent language control; no benchmark solution.', duts=[],
                pous=[dict(name=name, kind='function_block',
                           declaration='FUNCTION_BLOCK ' + name + '\n' + inputs + '\nVAR\n' + variables + '\nEND_VAR',
                           implementation=body)])


def fixtures():
    valid = artifact('FB_DialectProbe',
        "localIndex : DINT; localTotal : DINT; localText : STRING(16) := 'ac7';\n"
        'localPart : STRING(1); localByte : BYTE; localLength : INT; len : INT;\n'
        'localWord : WORD; localDword : DWORD; localNumber : UDINT; localWide : LREAL; localTime : LTIME;',
        "len := Standard.LEN(localText); localLength := Standard.LEN(localText);\n"
        "localPart := Standard.MID(localText, 1, 2); localByte := localText[0];\n"
        'localTotal := DINT#9 / DINT#2;\n'
        'FOR localIndex := 3 TO 1 BY -1 DO localTotal := localTotal + localIndex; END_FOR;\n'
        "CASE localByte OF BYTE#97: localTotal := localTotal + 1; ELSE localTotal := 0; END_CASE;\n"
        "IF localPart = 'c' THEN localTotal := localTotal + 1; ELSIF localPart = 'b' THEN localTotal := 0; END_IF;\n"
        'localWord := SHL(WORD#1, 5); localDword := SHL(DWORD#1, 31);\n'
        'localNumber := DWORD_TO_UDINT(localDword); localWide := DINT_TO_LREAL(localTotal); localTime := LTIME#500H;')
    array = artifact('FB_ArrayProbe', 'localLow, localHigh, localIndex : DINT; localTotal : LREAL;',
                     'localLow := LOWER_BOUND(Values, 1); localHigh := UPPER_BOUND(Values, 1);\n'
                     'localTotal := 0.0; FOR localIndex := localLow TO localHigh DO\n'
                     'localTotal := localTotal + Values[localIndex]; END_FOR;',
                     'VAR_IN_OUT\nValues : ARRAY[*] OF LREAL;\nEND_VAR')
    items = [('valid_dialect', valid, 'pass'), ('valid_open_array', array, 'pass')]
    invalid_bodies = {
        'invalid_inline_var': 'VAR localTemporary : INT; END_VAR localTemporary := 1;',
        'invalid_downto': 'FOR localIndex := 3 DOWNTO 1 DO localTotal := localIndex; END_FOR;',
        'invalid_infix_div': 'localTotal := 9 DIV 2;',
        'invalid_string_case': "CASE localPart OF 'a': localTotal := 1; END_CASE;",
        'invalid_shadowed_len': 'localLength := LEN(localText);',
        'invalid_missing_semicolon': 'IF TRUE THEN localTotal := 1 ELSE localTotal := 0 END_IF;',
    }
    for name, body in invalid_bodies.items():
        fixture = deepcopy(valid)
        fixture['pous'][0]['implementation'] = body
        items.append((name, fixture, 'compile_error'))
    items.append(('invalid_variant', artifact('FB_VariantProbe', 'localValue : VARIANT;', ''), 'compile_error'))
    return items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = ROOT / args.output
    output.mkdir(parents=True, exist_ok=False)
    config = read_json(ROOT / 'evaluation/config.codesys.deepseek-v4-pro.json')
    record = dict(status='running', started_at=now(), template_sha256=sha256(ROOT / config['codesys_template']),
                  fixture_source_sha256=sha256(Path(__file__)), outcomes={})
    write_json(output / 'qualification.json', record)
    for name, solution, expected in fixtures():
        path = output / name / 'solution.json'
        write_json(path, solution)
        result = compile_solution(path, path.parent / 'codesys', config)
        record['outcomes'][name] = dict(expected=expected, observed=result['status'],
                                       solution_sha256=sha256(path), result_sha256=sha256(path.parent / 'codesys/result.json'))
        write_json(output / 'qualification.json', record)
        print(name + ': ' + result['status'], flush=True)
    record.update(status='pass' if all(x['expected'] == x['observed'] for x in record['outcomes'].values()) else 'fail',
                  finished_at=now())
    write_json(output / 'qualification.json', record)
    if record['status'] != 'pass':
        raise SystemExit('Dialect qualification failed')


if __name__ == '__main__':
    main()
