"""Qualify independent SCL guidance controls without overlapping a TIA batch."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'evaluation'))
from run import compile_solution, now, read_json, sha256, write_json


def assert_tia_idle(root=None, exclude=None):
    """Treat active or unreadable batch records conservatively; change no processes."""
    root = Path(root) if root is not None else ROOT
    excluded = Path(exclude).resolve() if exclude is not None else None
    batches = root / 'evaluation/batches'
    if not batches.exists():
        return
    for folder in sorted(batches.iterdir()):
        if not folder.is_dir() or folder.resolve() == excluded:
            continue
        records = []
        for name in ('manifest.json', 'status.json'):
            path = folder / name
            if not path.exists():
                continue
            try:
                record = read_json(path)
                if not isinstance(record, dict):
                    raise ValueError('Expected a batch object')
                records.append(record)
            except (OSError, ValueError) as error:
                raise RuntimeError('Cannot establish idle TIA state from ' + str(path)) from error
        tia = bool(re.search(r'(?:^|[-_.])tia(?:[-_.]|$)', folder.name.lower())) or any(
            row.get('platform') in ('tia', 'tia-portal') or any(
                '/tia-portal/' in str(job.get('source', '')).replace('\\', '/')
                for job in row.get('jobs', [])
            ) for row in records
        )
        if not tia:
            continue
        if not records or any(row.get('status') in ('running', 'starting') for row in records):
            raise RuntimeError('TIA batch state is active or uncertain: ' + str(folder)
                               + '. Run native qualification or the next TIA experiment after it finishes.')


def artifact(name, variables, body, inputs='', outputs=''):
    declaration = ('FUNCTION_BLOCK "' + name + '"\n'
                   "{ S7_Optimized_Access := 'TRUE' }\nVERSION : 0.1\n")
    declaration += inputs
    declaration += outputs
    declaration += 'VAR\n' + variables + '\nEND_VAR'
    return dict(entry_point=name, notes='Independent SCL language control; no benchmark solution.',
                duts=[], pous=[dict(name=name, kind='function_block',
                                   declaration=declaration, implementation=body)])


def fixtures():
    strings = artifact('FB_StringProbe',
        "localText : String[16] := 'ac7';\nlocalPart : String[1];\n"
        'localCharacter : Char;\nlocalLength : Int;',
        '#localLength := LEN(#localText);\n'
        '#localPart := MID(IN := #localText, L := 1, P := 2);\n'
        '#localCharacter := #localText[1];')
    arrays = artifact('FB_ArrayProbe',
        'localLow : DInt;\nlocalHigh : DInt;\nlocalIndex : DInt;\nlocalTotal : LReal;',
        '#localLow := LOWER_BOUND(ARR := #Values, DIM := 1);\n'
        '#localHigh := UPPER_BOUND(ARR := #Values, DIM := 1);\n'
        '#localTotal := 0.0;\n'
        'FOR #localIndex := #localLow TO #localHigh DO\n'
        '    #localTotal := #localTotal + #Values[#localIndex];\nEND_FOR;',
        inputs='VAR_IN_OUT\nValues : Array[*] of LReal;\nEND_VAR\n')
    numeric = artifact('FB_NumericProbe',
        'localIndex : DInt;\nlocalQuotient : DInt;\nlocalWide : LReal;\nlocalBits : DWord;',
        '#localQuotient := DINT#9 / DINT#2;\n'
        '#localWide := DINT_TO_LREAL(#localQuotient);\n'
        '#localBits := SHL(IN := DWORD#1, N := 5);\n'
        'FOR #localIndex := 3 TO 1 BY -1 DO\n'
        '    #localQuotient := #localQuotient + #localIndex;\nEND_FOR;')
    variant = artifact('FB_VariantProbe', '', '#Ready := TRUE;',
        inputs='VAR_IN_OUT\nItem : Variant;\nBuffer : Variant;\nEND_VAR\n',
        outputs='VAR_OUTPUT\nReady : Bool;\nEND_VAR\n')
    items = [('valid_strings', strings, 'pass'), ('valid_open_array', arrays, 'pass'),
             ('valid_numeric', numeric, 'pass'), ('valid_variant_interface', variant, 'pass')]
    for name, body in [
        ('invalid_undeclared_symbol', '#localQuotient := #UNDECLARED_LANGUAGE_PROBE;'),
        ('invalid_missing_semicolon', '#localQuotient := 1\n#localWide := 2.0;'),
        ('invalid_inline_var', 'VAR\nlocalTemporary : Int;\nEND_VAR\n#localTemporary := 1;'),
    ]:
        invalid = deepcopy(numeric)
        invalid['pous'][0]['implementation'] = body
        items.append((name, invalid, 'compile_error'))
    return items


def qualify(config_path, output):
    assert_tia_idle()
    config = read_json(ROOT / config_path)
    if config.get('platform') != 'tia':
        raise ValueError('Select a TIA configuration for SCL qualification')
    output = (ROOT / output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    record = dict(status='running', platform='tia-portal', started_at=now(),
                  config=str(config_path), config_sha256=sha256(ROOT / config_path),
                  template_sha256=sha256(ROOT / config['tia_template']),
                  fixture_source_sha256=sha256(Path(__file__)), outcomes={})
    write_json(output / 'qualification.json', record)
    controls = fixtures()
    try:
        for name, solution, expected in controls:
            # A newly started batch must not overlap later controls either.
            assert_tia_idle()
            path = output / name / 'solution.json'
            write_json(path, solution)
            result = compile_solution(path, path.parent / 'tia', config)
            record['outcomes'][name] = dict(expected=expected, observed=result['status'],
                                           solution_sha256=sha256(path),
                                           result_sha256=sha256(path.parent / 'tia/result.json'))
            write_json(output / 'qualification.json', record)
            print(name + ': ' + result['status'], flush=True)
            if result['status'] == 'infrastructure_error':
                break
    except Exception as error:
        record.update(status='fail', finished_at=now(), error=str(error))
        write_json(output / 'qualification.json', record)
        raise
    passed = len(record['outcomes']) == len(controls) and all(
        row['expected'] == row['observed'] for row in record['outcomes'].values())
    record.update(status='pass' if passed else 'fail', finished_at=now())
    write_json(output / 'qualification.json', record)
    if not passed:
        raise RuntimeError('SCL qualification failed; retain the native diagnostics')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='evaluation/config.tia-portal.deepseek-v4-pro.json')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    qualify(args.config, args.output)


if __name__ == '__main__':
    main()
