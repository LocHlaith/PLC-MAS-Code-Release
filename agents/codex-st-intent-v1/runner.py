"""Run bounded clarification with the inherited CODESYS or TIA generator."""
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
from context import build_view, coding_context, project_task
from interface import screen
from planning import generate_plan, reuse_plan


def check_config(config):
    if config.get('agent') != AGENT_ID or config.get('platform', 'codesys') not in ('codesys', 'tia'):
        raise ValueError('Select a supported platform configuration for ' + AGENT_ID)
    if config.get('planning_mode') not in ('evidence', 'outline', 'off'):
        raise ValueError('Unknown planning mode')
    if config.get('capability_policy') not in ('stop_known', 'observe'):
        raise ValueError('Unknown capability policy')
    if config.get('max_repairs') != 2 or config.get('repetitions') != 1:
        raise ValueError('Use one repetition and at most two compiler repairs')
    if config.get('formal_specification_visible') is not False:
        raise ValueError('Only hidden formal specifications are supported')
    if config.get('clarification_policy') not in ('no_answer', 'answered'):
        raise ValueError('Select an explicit clarification condition')
    if config['planning_mode'] != 'evidence':
        raise ValueError('The clarification comparison requires evidence planning')
    destination = (ROOT / config['results_directory']).resolve()
    if not destination.is_relative_to((ROOT / 'evaluation/results' / AGENT_ID).resolve()):
        raise ValueError('Results must use the new agent namespace')
    for name, expected in baseline.read_json(AGENT / 'parent-lock.json').items():
        if baseline.sha256(ROOT / name) != expected:
            raise ValueError('An inherited source changed: ' + name)
    if config['clarification_policy'] == 'answered':
        load_bank()
    return load_profile(config)


def summarize(records, planned):
    result = baseline.summarize(records, planned)
    code_calls = [a['generation'] for r in records for a in r['attempts']]
    plans = [r['planning'] for r in records if 'planning' in r]
    fresh_plans = [p for p in plans if not p.get('reused_from')]
    executed = [c['usage'] for c in code_calls + fresh_plans if c.get('usage') is not None]
    dialogs = [r['clarification'] for r in records if 'clarification' in r]
    usages = [call['usage'] for call in code_calls + plans if call.get('usage') is not None]
    result.update(code_token_usage=result['token_usage'], planning_calls=len(plans),
                  planning_invocations=len(fresh_plans), reused_plans=len(plans) - len(fresh_plans),
                  model_invocations=len(code_calls) + len(fresh_plans),
                  logical_model_calls=len(code_calls) + len(plans),
                  clarification_tasks=sum(bool(d['routing']) for d in dialogs),
                  clarification_questions=sum(len(d['routing']) for d in dialogs),
                  clarification_answers=sum(d['answered'] for d in dialogs),
                  clarification_unmatched=sum(r['disposition'] == 'unmatched' for d in dialogs for r in d['routing']),
                  clarification_answer_characters=sum(d['answer_characters'] for d in dialogs),
                  calls_with_token_usage=len(usages),
                  executed_calls_with_token_usage=len(executed),
                  valid_plans=sum(p['status'] == 'pass' for p in plans),
                  interface_rejections=sum(c.get('interface_screen') == 'fail' for c in code_calls),
                  native_compile_attempts=sum('compile' in a for r in records for a in r['attempts']),
                  unsupported_platform=sum(r['status'] == 'unsupported_platform' for r in records),
                  invalid_plans=sum(p['status'] == 'invalid_plan' for p in plans),
                  context_violations=sum(r['status'] == 'context_violation' for r in records),
                  first_attempt_definition='Attempt-00 native pass after shared planning and bounded clarification; known unsupported interfaces stop before generation.',
                  functional_evaluation='not_run')
    result['token_usage'] = {k: sum(u[k] for u in usages) for k in ('input_tokens', 'cached_input_tokens', 'output_tokens')} if usages else None
    result['executed_token_usage'] = {k: sum(u[k] for u in executed) for k in ('input_tokens', 'cached_input_tokens', 'output_tokens')} if executed else None
    result['token_accounting'] = 'token_usage allocates the full shared planner to each arm; executed_token_usage counts only newly executed calls.'
    return result


def run_task(task, folder, config, key, runtime_root, profile, planning_source=None):
    started = time.monotonic()
    folder.mkdir()
    record = dict(task_id=task['id'], collection=task['collection'], difficulty=task['difficulty'],
                  prompt_sha256=task['prompt_sha256'], evaluation_prompt_sha256=task['evaluation_prompt_sha256'],
                  attempts=[], status='failed',
                  tests=[dict(t, status='pending', evidence=None) for t in task['formal_specification']['test_cases']])
    try:
        visible = config['formal_specification_visible']
        projected = project_task(task, visible)
        platform = config.get('platform', 'codesys')
        view, dialect_record = build_view(projected, visible, platform)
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
        if (config['clarification_policy'] == 'answered') != (planning_source is not None):
            raise ValueError('Answer availability and paired planner source disagree')
        if mode != 'off':
            if planning_source is not None:
                plan, planning = reuse_plan(planning_source / task['id'] / 'planning', folder / 'planning', view, mode)
                if platform == 'tia':
                    tia_backend().audit_transport(folder / 'planning', config)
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
            attempt_dir.mkdir()
            context_path = attempt_dir / 'context.md'
            write_text(context_path, content)
            baseline.write_json(attempt_dir / 'context.json', dict(agent=AGENT_ID, mode=effective_mode,
                                source_hashes=view.hashes(), dialect=dialect_record,
                                context_sha256=digest(content), plan_sha256=record.get('planning', {}).get('plan_sha256'),
                                transcript_sha256=digest(canonical(dialog['transcript']))))
            baseline.write_json(attempt_dir / 'previous.json', previous)
            call_config = dict(config, platform_context=context_path.resolve().as_posix())
            # Only the projected fields reach the inherited model-call function.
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
            compiled = baseline.compile_solution(attempt_dir / 'solution.json', attempt_dir / platform, config)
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


def paired_source(config, source):
    if config['clarification_policy'] == 'no_answer':
        if source:
            raise ValueError('The no-answer arm must generate its own questions')
        return None
    if not source:
        raise ValueError('The answered arm requires --planning-source from the matching no-answer run')
    source = (ROOT / source).resolve()
    namespace = (ROOT / 'evaluation/results' / AGENT_ID).resolve()
    if not source.is_relative_to(namespace):
        raise ValueError('Paired planning must come from this agent namespace')
    manifest = baseline.read_json(source / 'manifest.json')
    if manifest['status'] != 'completed' or manifest['agent'] != AGENT_ID:
        raise ValueError('Use a completed no-answer run as the paired source')
    other = manifest['config']
    if other.get('clarification_policy') != 'no_answer':
        raise ValueError('Paired source is not a no-answer run')
    exclusions = {'clarification_policy', 'results_directory'}
    if {k: v for k, v in config.items() if k not in exclusions} != {k: v for k, v in other.items() if k not in exclusions}:
        raise ValueError('Paired conditions differ beyond answer availability')
    for name, expected in manifest['files'].items():
        if baseline.sha256(ROOT / name) != expected:
            raise ValueError('Paired source input changed: ' + name)
    return source


def run(args):
    config_path = (ROOT / args.config).resolve()
    if not config_path.is_relative_to(AGENT):
        raise ValueError('Keep configuration inputs inside the new agent directory')
    config = baseline.read_json(config_path)
    if args.capability_policy:
        config['capability_policy'] = args.capability_policy
    profile = check_config(config)
    planning_source = paired_source(config, args.planning_source)
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.run_id):
        raise ValueError('Run ID must use letters, digits, underscores or hyphens')
    platform = config.get('platform', 'codesys')
    output = ROOT / config['results_directory'] / ('tia-portal' if platform == 'tia' else 'codesys') / args.run_id
    if output.exists():
        raise FileExistsError('Choose an unused result directory: ' + str(output))
    if platform == 'tia' and not args.preflight:
        tia_backend().assert_idle()
    # Validate paths before authentication or any external process is started.
    authentication = baseline.preflight(config)
    if args.preflight:
        print('Pinned source, platform and provider checks passed; no generation started')
        return
    tasks = [t for c in config['collections'] for t in baseline.read_json(ROOT / 'datasets' / c / 'tasks.json')]
    if args.tasks:
        selected = args.tasks.split(',')
        if len(selected) != len(set(selected)):
            raise ValueError('Task selection contains duplicates')
        by_id = {t['id']: t for t in tasks}
        tasks = [by_id[i] for i in selected]
    if not tasks:
        raise ValueError('No tasks selected')
    if planning_source is not None:
        selected_ids = [t['id'] for t in tasks]
        if selected_ids != baseline.read_json(planning_source / 'manifest.json')['task_ids']:
            raise ValueError('Paired task selection and order must match exactly')
    files = dependency_files(platform)
    tracked = [config_path, ROOT / baseline.provider_config(config), ROOT / config[platform + '_template']]
    if platform == 'tia':
        tracked += [p for p in (ROOT / config['tia_template']).parent.rglob('*') if p.is_file()]
    if config.get('authentication') != 'chatgpt':
        tracked.append(ROOT / baseline.model_catalog(config))
    tracked += [ROOT / 'datasets' / c / 'tasks.json' for c in config['collections']]
    if config['clarification_policy'] == 'answered':
        tracked.append(BANK)
        tracked.append(BANK.with_name('build_bank.py'))
        tracked.append(planning_source / 'manifest.json')
        # Freeze only planner files, never code or functional outcomes from the other arm.
        tracked += [p for p in planning_source.glob('*/planning/*') if p.is_file()]
    files.update({p.relative_to(ROOT).as_posix(): baseline.sha256(p) for p in tracked})
    key = None if config.get('authentication') == 'chatgpt' else baseline.load_key(config)
    output.mkdir(parents=True)
    metadata = dict(agent=AGENT_ID, status='running', started_at=baseline.now(), pid=os.getpid(), config=config,
                    task_ids=[t['id'] for t in tasks], files=files, platform=platform, authentication_method=authentication,
                    codex_version=config['codex_version'], codex_source_revision=config['source_revision'],
                    codex_sha256=baseline.sha256(config['codex_executable']),
                    project_revision=baseline.command_output(['git', 'rev-parse', 'HEAD']), python_version=sys.version,
                    formal_specification_visible=config['formal_specification_visible'], test_cases_visible=False,
                    planning_source=planning_source.relative_to(ROOT).as_posix() if planning_source else None,
                    clarification_policy=config['clarification_policy'],
                    context_policy='Public question, invocation environment, inherited dialect notes, validated pre-answer plan, selected natural-language answers if available, and same-task compiler feedback.',
                    budget=dict(planner_calls=0 if config['planning_mode'] == 'off' else 1, code_calls=3, native_compiles=3,
                                planner_retry=0, clarification_rounds=1, questions=3, answer_characters_per_question=600,
                                functional_feedback=False), repetitions=1)
    if platform == 'tia':
        metadata.update(tia_backend().native_identity(config))
    records = []
    baseline.write_json(output / 'manifest.json', metadata)
    baseline.write_json(output / 'summary.json', summarize(records, len(tasks)))
    try:
        runtime_root = Path(os.environ['LOCALAPPDATA']) / 'PLC-MAS/runtime'
        runtime_root.mkdir(parents=True, exist_ok=True)
        consecutive_errors = 0
        for task in tasks:
            for name, expected in files.items():
                if baseline.sha256(ROOT / name) != expected:
                    raise RuntimeError('Experiment input changed: ' + name)
            baseline.write_json(output / 'status.json', dict(status='running', task_id=task['id'], completed_tasks=len(records), updated_at=baseline.now()))
            record = run_task(task, output / task['id'], config, key, runtime_root, profile, planning_source)
            records.append(record)
            baseline.write_json(output / 'summary.json', summarize(records, len(tasks)))
            print(task['id'] + ': ' + record['status'], flush=True)
            consecutive_errors = consecutive_errors + 1 if record['status'] == 'infrastructure_error' else 0
            if consecutive_errors >= 3:
                raise RuntimeError('Stopped after three consecutive infrastructure errors')
        metadata['status'] = 'completed'
    except Exception as error:
        metadata.update(status='failed', error=str(error).replace(key, '[REDACTED]') if key else str(error))
        raise
    finally:
        metadata['finished_at'] = baseline.now()
        baseline.write_json(output / 'manifest.json', metadata)
        baseline.write_json(output / 'status.json', dict(status=metadata['status'], completed_tasks=len(records),
                                                       planned_tasks=len(tasks), updated_at=baseline.now(), error=metadata.get('error')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--tasks')
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--planning-source', type=Path, help='Completed matching no-answer run; required for the answered arm')
    parser.add_argument('--capability-policy', choices=('stop_known', 'observe'))
    run(parser.parse_args())
