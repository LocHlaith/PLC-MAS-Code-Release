"""Classify a known template conflict from public interface and pinned evidence."""
from __future__ import annotations

import re

from common import AGENT, ROOT, baseline, tia_backend
from context import interface_rows


def load_profile(config):
    if config.get('platform') == 'tia':
        return tia_backend().load_profile(config)
    profile = baseline.read_json(AGENT / 'platform-profile.json')
    for field in ('codesys_profile', 'codesys_executable'):
        if config[field] != profile[field]:
            raise ValueError('Capability evidence targets a different ' + field)
    # Hash the actual executable as well as the template. Path equality alone
    # cannot establish that an installation still matches a qualification.
    for path, expected in profile['files'].items():
        if baseline.sha256(ROOT / path) != expected:
            raise ValueError('Capability evidence or toolchain changed: ' + path)
    if baseline.sha256(ROOT / config['codesys_template']) != profile['template_sha256']:
        raise ValueError('Capability profile does not match the selected template')
    evidence = baseline.read_json(ROOT / profile['variant_probe'])
    if evidence.get('status') != 'compile_error' or not any(
            m.get('severity') == 'Error' and m.get('text') == "Unknown type: 'VARIANT'"
            for m in evidence.get('messages', [])):
        raise ValueError('The unavailable-type probe no longer supports the profile')
    return profile


def assess(question, profile):
    if profile.get('platform') == 'tia':
        return tia_backend().assess(question, profile)
    rows = interface_rows(question)
    required = [row for row in rows if row['type'].upper() == 'VARIANT']
    supplied_definition = re.search(r'(?im)(?:^\s*TYPE\s+VARIANT\b|^\*\*Data type\s+`?VARIANT\b)', question)
    incompatible = bool(required) and not supplied_definition
    return dict(status='unsupported_platform' if incompatible else 'no_known_conflict',
                required_interface=rows, profile_id=profile['id'], template_sha256=profile['template_sha256'],
                evidence=[dict(source='question', quote=r['quote']) for r in required] if incompatible else [],
                platform_evidence=profile['variant_probe'] if incompatible else None,
                reason=('The required VARIANT interface has no implementation in the pinned standard template; '
                        'the task supplies no definition with equivalent generic semantics.' if incompatible else
                        'No qualified incompatibility rule matched; compilation is still required.'),
                disposition=('Preserve the request and stop before generation. A vendor migration or explicit '
                             'interface revision needs a separate task and evaluation condition.' if incompatible else 'continue'),
                alternatives=(['Use a target with the required generic interface and qualify its semantics.',
                               'Revise the contract to an explicit supported typed interface and evaluate it separately.']
                              if incompatible else []))
