"""Screen simple public declarations without pretending to parse all ST."""
from __future__ import annotations

import re

from context import interface_rows


def without_comments(text):
    # ST permits nested block comments. Strings are left intact; an initializer
    # with an embedded semicolon is conservatively outside this screen's scope.
    output, depth, index, quote = [], 0, 0, None
    while index < len(text):
        pair = text[index:index + 2]
        char = text[index]
        if depth:
            if pair == '(*':
                depth += 1
                index += 2
            elif pair == '*)':
                depth -= 1
                index += 2
            else:
                index += 1
        elif quote:
            output.append(char)
            index += 1
            if char == '$' and index < len(text):
                output.append(text[index])
                index += 1
            elif char == quote:
                quote = None
        elif pair == '(*':
            depth = 1
            output.append(' ')
            index += 2
        elif pair == '//':
            end = text.find('\n', index)
            index = len(text) if end < 0 else end
        else:
            if char in "'\"":
                quote = char
            output.append(char)
            index += 1
    if depth or quote:
        raise ValueError('Unterminated comment or string')
    return ''.join(output)


def normalize_type(value):
    return re.sub(r'\s+', '', value).upper()


def screen(question, solution, platform='codesys'):
    if platform == 'tia':
        from common import tia_backend
        return tia_backend().screen(question, solution)
    required = {row['name'].lower(): (row['direction'], normalize_type(row['type'])) for row in interface_rows(question)}
    matches = [p for p in solution['pous'] if p['name'].lower() == solution['entry_point'].lower()]
    if len(matches) != 1:
        return dict(status='fail', findings=['The entry point must identify exactly one supplied POU'])
    actual = {}
    try:
        declaration = without_comments(matches[0]['declaration'])
        declaration = re.sub(r'\{[^{}]*\}', '', declaration)
        for direction, block in re.findall(r'\bVAR_(INPUT|OUTPUT|IN_OUT)\b(.*?)\bEND_VAR\b', declaration, re.I | re.S):
            direction = {'INPUT': 'input', 'OUTPUT': 'output', 'IN_OUT': 'input/output'}[direction.upper()]
            for statement in block.split(';'):
                if not statement.strip():
                    continue
                match = re.fullmatch(r'\s*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*:\s*(.+?)\s*', statement, re.S)
                if not match:
                    raise ValueError('Unsupported declaration syntax')
                declared_type = match[2].split(':=', 1)[0].strip()
                for name in match[1].split(','):
                    name = name.strip().lower()
                    if name in actual:
                        return dict(status='fail', findings=['Duplicate public parameter: ' + name])
                    actual[name] = (direction, normalize_type(declared_type))
    except ValueError as error:
        return dict(status='not_screened', findings=[str(error)])
    findings = []
    for name in sorted(required.keys() | actual.keys()):
        if actual.get(name) != required.get(name):
            findings.append(dict(parameter=name, required=required.get(name), declared=actual.get(name)))
    return dict(status='fail' if findings else 'pass', findings=findings,
                scope='Names, directions and normalized type spellings in the entry POU; no DUT layout or behavioral proof.')
