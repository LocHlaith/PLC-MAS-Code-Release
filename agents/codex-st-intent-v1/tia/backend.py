"""TIA-specific capabilities, public SCL screening and invocation provenance."""
from __future__ import annotations

import json
from pathlib import Path
import re

from common import AGENT, PARENT, ROOT, baseline, load_module

_context = load_module('intent_tia_context', PARENT / 'tia/context.py')
_transport = load_module('intent_tia_transport', PARENT / 'tia/transport.py')
select_context = _context.select_context


def instruction():
    from tia.adapter import INSTRUCTION
    return INSTRUCTION


def assert_idle(owner_batch=None):
    qualification = load_module('intent_tia_idle', PARENT / 'tia/qualify.py')
    excluded = None
    if owner_batch:
        excluded = (ROOT / owner_batch).resolve()
        manifest = baseline.read_json(excluded / 'manifest.json')
        import os
        if (manifest.get('agent') != 'codex-st-intent-v1' or manifest.get('platform') != 'tia-portal'
                or manifest.get('status') != 'running' or manifest.get('pid') != os.getppid()):
            raise ValueError('Only the active parent TIA batch may be excluded')
    lines = baseline.command_output(['git', 'worktree', 'list', '--porcelain']).splitlines()
    roots = {ROOT, *(Path(line[9:]) for line in lines if line.startswith('worktree '))}
    for root in roots:
        qualification.assert_tia_idle(root, exclude=excluded)


def load_profile(config):
    profile = baseline.read_json(AGENT / 'tia/platform-profile.json')
    for field in ('tia_cpu', 'tia_portal_build'):
        if config.get(field) != profile[field]:
            raise ValueError('TIA capability profile targets a different ' + field)
    if config.get('tia_transport', 'default') not in ('default', 'https'):
        raise ValueError('Unknown TIA transport')
    if config.get('tia_transport') == 'https' and config.get('authentication') != 'chatgpt':
        raise ValueError('HTTPS transport requires ChatGPT authentication')
    if baseline.sha256(ROOT / config['tia_template']) != profile['template_sha256']:
        raise ValueError('TIA capability profile does not match the selected template')
    for name, expected in profile['files'].items():
        if baseline.sha256(ROOT / name) != expected:
            raise ValueError('Inherited TIA capability input changed: ' + name)
    if profile['unsupported_rules']:
        raise ValueError('No pre-generation rejection rule has been qualified for TIA')
    return profile


def assess(question, profile):
    from context import interface_rows
    try:
        rows = interface_rows(question)
    except ValueError:
        rows = []
    return dict(status='no_known_conflict', required_interface=rows,
                profile_id=profile['id'], template_sha256=profile['template_sha256'],
                evidence=[], platform_evidence=None, disposition='continue', alternatives=[],
                reason='No qualified TIA rejection rule matched. Native compilation and private functional evaluation remain required.')


def normalize_type(value):
    value = re.sub(r'\s+|"', '', value).upper()
    # IEC STRING(n) and SCL STRING[n] express the same declared capacity.
    # Retain every numeric bound and the WSTRING/STRING distinction.
    return re.sub(r'\b(W?STRING)\((\d+)\)', r'\1[\2]', value)


def screen(question, solution):
    from context import interface_rows
    from interface import without_comments
    try:
        rows = interface_rows(question)
    except ValueError as error:
        return dict(status='not_screened', findings=[str(error)])
    required = {r['name'].lower(): (r['direction'], normalize_type(r['type'])) for r in rows}
    matches = [p for p in solution['pous'] if p['name'].lower() == solution['entry_point'].lower()]
    if len(matches) != 1:
        return dict(status='fail', findings=['The entry point must identify exactly one supplied POU'])
    actual = {}
    try:
        declaration = re.sub(r'\{[^{}]*\}', '', without_comments(matches[0]['declaration']))
        identifier = r'(?:"[A-Za-z_]\w*"|[A-Za-z_]\w*)'
        for direction, block in re.findall(r'\bVAR_(INPUT|OUTPUT|IN_OUT)\b(.*?)\bEND_VAR\b', declaration, re.I | re.S):
            direction = {'INPUT': 'input', 'OUTPUT': 'output', 'IN_OUT': 'input/output'}[direction.upper()]
            for statement in block.split(';'):
                if not statement.strip():
                    continue
                match = re.fullmatch(r'\s*(' + identifier + r'(?:\s*,\s*' + identifier + r')*)\s*:\s*(.+?)\s*', statement, re.S)
                if not match:
                    raise ValueError('Unsupported SCL declaration syntax')
                for name in match[1].split(','):
                    name = name.strip().strip('"').lower()
                    if name in actual:
                        return dict(status='fail', findings=['Duplicate public parameter: ' + name])
                    actual[name] = (direction, normalize_type(match[2].split(':=', 1)[0]))
    except ValueError as error:
        return dict(status='not_screened', findings=[str(error)])
    findings = [dict(parameter=n, required=required.get(n), declared=actual.get(n))
                for n in sorted(required.keys() | actual.keys()) if required.get(n) != actual.get(n)]
    return dict(status='fail' if findings else 'pass', findings=findings,
                scope='Public names, directions and SCL type spellings, including string capacities; no behavioral proof.')


def invoke(function, folder, config, *args):
    return _transport.invoke(function, baseline, folder, config, *args)


def audit_transport(folder, config):
    path = folder / 'transport.json'
    if config.get('tia_transport', 'default') != 'https':
        if path.exists():
            raise ValueError('Unexpected transport override')
        return
    record = baseline.read_json(path)
    expected = _transport.overrides()
    options = []
    for name, value in expected.items():
        options.extend(['-c', name + '=' + json.dumps(value)])
    command = record.get('command', [])
    if (record.get('transport') != 'https' or record.get('overrides') != expected
            or command[:2] != [config['codex_executable'], 'exec']
            or command[2:2 + len(options)] != options):
        raise ValueError('Invocation transport differs from its frozen configuration')


def native_identity(config):
    from tia.adapter import build_bridge
    bridge = build_bridge(config)
    api = Path(config['tia_api_directory'])
    return dict(tia_bridge_sha256=baseline.sha256(bridge),
                tia_api_sha256={name: baseline.sha256(api / name) for name in
                                ('Siemens.Engineering.Base.dll', 'Siemens.Engineering.Step7.dll')})
