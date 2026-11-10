"""Fresh intent planning with explicit formal visibility; adapted from the pinned parent.

The task procedure retains interface checks, bounded clarification, model isolation
and two compiler repairs. Independent conditions do not reuse another run.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import sys
import time

from capability import assess, load_profile
from common import AGENT, AGENT_ID, ROOT, baseline, canonical, dependency_files, digest, tool_events, write_text, tia_backend
from clarification import BANK, load_bank, respond
from conditions import build_view, project_task
from context import coding_context
from interface import screen
from planning import generate_plan, validate_plan


AGENT_ID = "codex-st-formal-v1"

def run_task(task, folder, config, key, runtime_root, profile, planning_source=None):
    started = time.monotonic()
    folder.mkdir(exist_ok=True)
    record = dict(task_id=task['id'], collection=task['collection'], difficulty=task['difficulty'],
                  prompt_sha256=task['prompt_sha256'], evaluation_prompt_sha256=task['evaluation_prompt_sha256'],
                  attempts=[], status='failed',
                  tests=[dict(t, status='pending', evidence=None) for t in task['formal_specification']['test_cases']])
    try:
        visible = config['formal_specification_visible']
        projected = project_task(task, visible)
        platform = config.get('platform', 'codesys')
        view, dialect_record = build_view(projected, visible, platform)
        if (folder/'generation-input.json').exists() and baseline.read_json(folder/'generation-input.json') != projected:
            raise ValueError('Saved generation inputs differ')
        baseline.write_json(folder / 'generation-input.json', projected)
        baseline.write_json(folder / 'source-hashes.json', view.hashes())
        compatibility = assess(view.question, profile)
        baseline.write_json(folder / 'platform-compatibility.json', compatibility)
        record['platform_compatibility'] = compatibility['status']
        if compatibility['status'] == 'unsupported_platform' and config['capability_policy'] == 'stop_known':
            record.update(status='unsupported_platform', disposition=compatibility['disposition'])
            return record

        plan = None
        mode = config['planning_mode']
        if planning_source is not None:
            raise ValueError('Independent conditions generate a fresh plan for every task')
        if mode != 'off':
            saved_planning = folder/'planning/generation.json'
            if saved_planning.exists():
                planning = baseline.read_json(saved_planning)
                if planning['source_hashes'] != view.hashes() or baseline.read_json(folder/'planning/sources.json') != view.sources():
                    raise ValueError('Saved planner inputs differ')
                if planning['status'] == 'pass':
                    plan = baseline.read_json(folder/'planning/plan.json')
                    validate_plan(plan, view, mode)
                    if baseline.sha256(folder/'planning/plan.json') != planning['plan_sha256']:
                        raise ValueError('Saved plan changed')
            else:
                with baseline.runtime_directory(runtime_root) as runtime:
                    if platform == 'tia':
                        plan, planning = tia_backend().invoke(generate_plan, folder / 'planning', config,
                                                            view, folder / 'planning', config, key, runtime)
                    else:
                        plan, planning = generate_plan(view, folder / 'planning', config, key, runtime)
            record['planning'] = planning
            if planning['status'] in ('generation_error', 'context_violation'):
                record['status'] = 'context_violation' if planning['status'] == 'context_violation' else 'infrastructure_error'
                return record
        effective_mode = mode if plan is not None else 'off'
        dialog = respond(task, plan.get('questions', []) if plan else [], config['clarification_policy'])
        baseline.write_json(folder / 'clarification.json', dialog)
        record['clarification'] = dialog
        content = coding_context(view, plan, effective_mode, dialog['transcript'])
        previous = None
        for attempt in range(config['max_repairs'] + 1):
            attempt_dir = folder / ('attempt-%02d' % attempt)
            attempt_dir.mkdir(exist_ok=True)
            context_path = attempt_dir / 'context.md'
            if (attempt_dir/'generation.json').exists():
                if context_path.read_text(encoding='utf-8') != content or baseline.read_json(attempt_dir/'previous.json') != previous:
                    raise ValueError('Saved coder inputs differ')
            write_text(context_path, content)
            baseline.write_json(attempt_dir / 'context.json', dict(agent=AGENT_ID, mode=effective_mode,
                                source_hashes=view.hashes(), dialect=dialect_record,
                                context_sha256=digest(content), plan_sha256=record.get('planning', {}).get('plan_sha256'),
                                transcript_sha256=digest(canonical(dialog['transcript']))))
            baseline.write_json(attempt_dir / 'previous.json', previous)
            call_config = dict(config, platform_context=context_path.resolve().as_posix())
            # Only the projected fields reach the inherited model-call function.
            if (attempt_dir/'generation.json').exists():
                generation = baseline.read_json(attempt_dir/'generation.json')
                if generation['status'] == 'pass' and generation['solution_sha256'] != baseline.sha256(attempt_dir/'solution.json'):
                    raise ValueError('Saved coder artifact changed')
            else:
                with baseline.runtime_directory(runtime_root) as runtime:
                    if platform == 'tia':
                        generation = tia_backend().invoke(baseline.generate, attempt_dir, call_config,
                                                           projected, attempt_dir, previous, call_config, key, runtime)
                    else:
                        generation = baseline.generate(projected, attempt_dir, previous, call_config, key, runtime)
            observed = tool_events(attempt_dir / 'events.jsonl')
            if observed:
                generation.update(status='context_violation', error='Coder used a forbidden tool')
            generation.update(agent=AGENT_ID, tool_event_count=len(observed), context_sha256=digest(content))
            if generation['status'] == 'pass':
                interface = screen(view.question, baseline.read_json(attempt_dir / 'solution.json'), platform)
                baseline.write_json(attempt_dir / 'interface-screen.json', interface)
                generation['interface_screen'] = interface['status']
                if interface['status'] == 'fail':
                    generation.update(status='artifact_error', error='Public interface mismatch: ' + str(interface['findings']))
            baseline.write_json(attempt_dir / 'generation.json', generation)
            entry = dict(attempt=attempt, generation=generation)
            record['attempts'].append(entry)
            if generation['status'] in ('generation_error', 'context_violation'):
                record['status'] = 'context_violation' if generation['status'] == 'context_violation' else 'infrastructure_error'
                break
            if generation['status'] == 'artifact_error':
                previous = dict(response=(attempt_dir / 'response.json').read_text(encoding='utf-8') if (attempt_dir / 'response.json').exists() else '',
                                feedback=generation['error'])
                continue
            compile_checkpoint = attempt_dir/'compile.json'
            if compile_checkpoint.exists():
                compiled = baseline.read_json(compile_checkpoint)
            else:
                compiled = baseline.compile_solution(attempt_dir / 'solution.json', attempt_dir / platform, config)
                if compiled['status'] != 'infrastructure_error':
                    baseline.write_json(compile_checkpoint,compiled)
            entry['compile'] = compiled
            if compiled['status'] == 'pass':
                record['status'] = 'compiled'
                break
            if compiled['status'] == 'infrastructure_error':
                record['status'] = 'infrastructure_error'
                break
            previous = dict(solution=baseline.read_json(attempt_dir / 'solution.json'), feedback=compiled)
        return record
    except Exception as error:
        record.update(status='infrastructure_error', error=str(error).replace(key, '[REDACTED]') if key else str(error))
        return record
    finally:
        record.update(elapsed_seconds=round(time.monotonic() - started, 3), finished_at=baseline.now())
        baseline.write_json(folder / 'result.json', record)

