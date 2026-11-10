"""Build a generation view from allowlisted public fields."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re

from common import AGENT, ROOT, baseline, canonical, dialect, digest, read_text, tia_backend


@dataclass(frozen=True)
class GenerationView:
    question: str
    environment: str
    platform: str
    formal: str | None
    target: str = 'codesys'

    def sources(self):
        result = dict(question=self.question, environment=self.environment, platform=self.platform)
        if self.formal is not None:
            result['formal'] = self.formal
        return result

    def hashes(self):
        return {key: digest(value) for key, value in self.sources().items()}


def project_task(task, visible):
    if type(visible) is not bool:
        raise TypeError('Formal visibility must be a Boolean')
    if visible:
        raise ValueError('Intent clarification supports hidden formal specifications only')
    question = task['prompt']
    if not isinstance(question, str) or digest(question) != task['prompt_sha256']:
        raise ValueError('Public question hash mismatch')
    if any(marker in question for marker in ('## Formal specification', '## Manual test cases',
                                             '## Illustrative acceptance cases', '## Interpretation')):
        raise ValueError('Private evaluator material in the public field')
    # In hidden mode this function never accesses formal_specification.
    result = dict(prompt=question, prompt_sha256=task['prompt_sha256'])
    return result


def build_view(projected, visible, target='codesys'):
    if visible is not False:
        raise ValueError('Only hidden formal specifications are supported')
    selector = tia_backend().select_context if target == 'tia' else dialect.select_context
    platform, selection = selector(projected['prompt'])
    view = GenerationView(projected['prompt'], read_text(ROOT / 'datasets/EXECUTION_CONTRACT.md'),
                          platform, None, target)
    return view, selection


def interface_rows(question):
    """Read documented interface tables, not prose mentions of a type."""
    rows, active = [], False
    for line in question.splitlines():
        if not line.strip().startswith('|'):
            active = False
            continue
        cells = [c.strip().replace('`', '') for c in line.strip().strip('|').split('|')]
        if len(cells) < 3:
            continue
        if cells[0].lower() == 'direction' and cells[2].lower() in ('type', 'data type'):
            active = True
            continue
        if not active or re.fullmatch(r'[-: ]+', cells[0]):
            continue
        direction = cells[0].lower().replace(' ', '')
        if direction not in ('input', 'output', 'input/output'):
            continue
        rows.append(dict(direction=direction, name=cells[1], type=cells[2], quote=line.strip()))
    if not rows:
        raise ValueError('No supported public interface table was found')
    return rows


def planner_prompt(view, mode):
    if view.formal is not None:
        raise ValueError('Formal contract supplied to a hidden-condition planner')
    instruction = read_text(AGENT / 'prompts' / (mode + '.md'))
    schema = baseline.read_json(AGENT / ('intent.schema.json' if mode == 'evidence' else 'outline.schema.json'))
    # JSON encoding keeps the source names and boundaries unambiguous.
    return instruction + '\n\nSources:\n' + canonical(view.sources()) + '\n\nOutput schema:\n' + canonical(schema) + '\n'


def coding_context(view, plan, mode, transcript=None):
    if mode == 'off':
        return view.platform
    prompt = AGENT / ('tia/coder.md' if view.target == 'tia' else 'prompts/coder.md')
    return (view.platform + '\n' + read_text(prompt) +
            '\n<implementation-plan>\n' + json.dumps(plan, ensure_ascii=True, indent=2) +
            '\n</implementation-plan>\n<clarification-transcript>\n' +
            json.dumps(transcript or [], ensure_ascii=True, indent=2) +
            '\n</clarification-transcript>\n')
