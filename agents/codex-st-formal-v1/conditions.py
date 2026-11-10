"""Public input projections for independent hidden and visible conditions."""
from __future__ import annotations

from common import baseline, canonical, read_text, AGENT as PARENT
import context as inherited
import planning
from verification import public_contract

_formal_context = baseline.formal_context


def formal_context(task):
    text = _formal_context(task)
    spec = task['formal_specification']
    extra = {k:spec[k] for k in ('contract','semantics_sha256') if k in spec}
    return text + ('\n## Complete public contract\n\n' + canonical(extra) + '\n' if extra else '')


def project_task(task, visible):
    projected = inherited.project_task(task, False)
    if type(visible) is not bool:
        raise TypeError('Formal visibility must be Boolean')
    if visible:
        projected['formal_specification'] = public_contract(task)['formal_specification']
    return projected


def build_view(projected, visible, target='codesys'):
    view, selection = inherited.build_view(projected, False, target)
    if visible:
        view = inherited.GenerationView(view.question, view.environment, view.platform,
                                        formal_context(projected), target)
    return view, selection


def planner_prompt(view, mode):
    if view.formal is None:
        return inherited.planner_prompt(view, mode)
    instruction = read_text(PARENT / 'prompts' / (mode + '.md'))
    instruction += ('\nThe formal source is visible in this condition. Use its fixed properties '
                    'and semantics as authoritative behavioral requirements. Decisions and '
                    'scenarios may cite formal anchors. Return no clarification questions '
                    'when the supplied contract resolves the behavior. Private tests are absent.\n')
    schema = baseline.read_json(PARENT / ('intent.schema.json' if mode == 'evidence' else 'outline.schema.json'))
    return instruction + '\n\nSources:\n' + canonical(view.sources()) + '\n\nOutput schema:\n' + canonical(schema) + '\n'


def install():
    # Patching the process-local planner leaves the pinned parent files intact.
    planning.planner_prompt = planner_prompt
    baseline.formal_context = formal_context
