"""Shared paths and pinned imports; importing this module launches no processes."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

AGENT = Path(__file__).resolve().parent
ROOT = AGENT.parents[1]
AGENT_ID = 'codex-st-intent-v1'
PARENT = ROOT / 'agents/codex-st-compile-v1'


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# The parent context module has no local imports and no launch side effects.
dialect = load_module('intent_parent_context', PARENT / 'context.py')
sys.path.insert(0, str(ROOT / 'evaluation'))
baseline = load_module('intent_baseline', ROOT / 'evaluation/run.py')


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'))


def read_text(path):
    return Path(path).read_text(encoding='utf-8')


def write_text(path, text):
    Path(path).write_text(text, encoding='utf-8', newline='\n')


def tool_events(path):
    kinds = {'command_execution', 'mcp_tool_call', 'web_search', 'file_change', 'collab_tool_call'}
    observed = []
    for line in read_text(path).split('\n'):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('type') in ('item.started', 'item.updated', 'item.completed') and event.get('item', {}).get('type') in kinds:
            observed.append(event)
    return observed


def tia_backend():
    name = 'intent_tia_backend'
    if name not in sys.modules:
        load_module(name, AGENT / 'tia/backend.py')
    return sys.modules[name]


def dependency_files(platform='codesys'):
    paths = list(AGENT.rglob('*.py')) + list(AGENT.rglob('*.md')) + list(AGENT.rglob('*.json'))
    paths += [PARENT / 'context.py', PARENT / 'knowledge/common.md', PARENT / 'knowledge/cards.json',
              ROOT / 'evaluation/run.py', ROOT / 'evaluation/layout.py', ROOT / 'evaluation/codesys/compile.py',
              ROOT / 'evaluation/codesys/platform.md', ROOT / 'evaluation/solution.schema.json',
              ROOT / 'datasets/EXECUTION_CONTRACT.md', ROOT / 'datasets/FORMAL_SPECIFICATIONS.md']
    if platform == 'tia':
        paths = [p for p in paths if p not in (
            ROOT / 'evaluation/codesys/compile.py', ROOT / 'evaluation/codesys/platform.md')]
        paths += [PARENT / 'tia/context.py', PARENT / 'tia/transport.py', PARENT / 'tia/qualify.py',
                  PARENT / 'tia/knowledge/common.md', PARENT / 'tia/knowledge/cards.json']
        paths += list((ROOT / 'evaluation/tia').glob('*.py')) + list((ROOT / 'evaluation/tia').glob('*.cs'))
    return {p.relative_to(ROOT).as_posix(): baseline.sha256(p) for p in sorted(set(paths))}
