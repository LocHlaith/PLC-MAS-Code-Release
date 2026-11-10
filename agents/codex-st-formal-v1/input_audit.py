"""Audit actual generation inputs and model tool restrictions after a condition."""
from __future__ import annotations

from common import tool_events, baseline
from conditions import project_task, build_view, planner_prompt, formal_context
from verification import ROOT, read, write, validate


def audit(directory, check=False):
    manifest=read(directory/'manifest.json')
    config=manifest['config']
    tasks={t['id']:t for c in config['collections'] for t in read(ROOT/'datasets'/c/'tasks.json')}
    findings=[]
    checked=0
    for task_id in manifest['task_ids']:
        folder=directory/task_id
        if not (folder/'generation-input.json').exists():
            continue
        try:
            projected=project_task(tasks[task_id],config['formal_specification_visible'])
            if read(folder/'generation-input.json') != projected:
                raise ValueError('Generation projection differs')
            view,_=build_view(projected,config['formal_specification_visible'])
            planning=folder/'planning'
            if (planning/'instruction.txt').exists():
                if (planning/'instruction.txt').read_text(encoding='utf-8') != planner_prompt(view,config['planning_mode']):
                    raise ValueError('Planner prompt differs from its public sources')
                if read(planning/'sources.json') != view.sources():
                    raise ValueError('Planner sources differ')
                if tool_events(planning/'events.jsonl'):
                    raise ValueError('Planner used a forbidden tool')
            for attempt in folder.glob('attempt-*'):
                if (attempt/'events.jsonl').exists() and tool_events(attempt/'events.jsonl'):
                    raise ValueError('Coder used a forbidden tool')
                if (attempt/'task.md').exists() and (attempt/'task.md').read_text(encoding='utf-8') != projected['prompt']:
                    raise ValueError('Coder question differs')
                specification=attempt/'specification.md'
                if config['formal_specification_visible'] and (attempt/'instruction.txt').exists():
                    if specification.read_text(encoding='utf-8') != formal_context(projected):
                        raise ValueError('Visible coder contract differs')
                elif specification.exists():
                    raise ValueError('Formal contract disclosed to a hidden coder')
            if (folder/'formal/handoff.json').exists():
                validate(folder/'formal')
            checked+=1
        except (OSError,ValueError,KeyError) as error:
            findings.append(dict(task_id=task_id,reason=str(error)))
    result=dict(status='pass' if not findings else 'fail',checked_tasks=checked,findings=findings,
        scope='Public projections, planner sources, coder question/specification and forbidden tool events; verification input seals.')
    if check:
        if read(directory/'context-audit.json') != result:
            raise ValueError('Context audit differs from saved evidence')
    else:
        write(directory/'context-audit.json',result)
    return result
