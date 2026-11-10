"""Add public dialect context to the unchanged Codex 0.166.0 evaluator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from context import AGENT, AGENT_ID, ROOT, select_context

sys.path.insert(0, str(ROOT / 'evaluation'))
import run as baseline


def agent_files():
    return {path.relative_to(ROOT).as_posix(): baseline.sha256(path)
            for path in sorted(AGENT.rglob('*'))
            if path.is_file() and (path.suffix in ('.py', '.md', '.json', '.ps1'))}


def check_config(config):
    if config.get('agent') != AGENT_ID:
        raise ValueError('Select a configuration for ' + AGENT_ID)
    if config.get('platform', 'codesys') != 'codesys':
        raise ValueError('This agent targets the qualified CODESYS template')
    if config.get('max_repairs') != 2 or config.get('repetitions') != 1:
        raise ValueError('The registered experiment uses one run and at most two repairs')
    result_root = (ROOT / config['results_directory']).resolve()
    if not result_root.is_relative_to((ROOT / 'evaluation/results' / AGENT_ID).resolve()):
        raise ValueError('Optimized runs require their own result directory')
    for name, expected in config.get('agent_files', {}).items():
        if baseline.sha256(ROOT / name) != expected:
            raise ValueError('Agent input changed: ' + name)


def tool_events(path):
    result = []
    kinds = {'command_execution', 'mcp_tool_call', 'web_search', 'file_change', 'collab_tool_call'}
    for line in path.read_text(encoding='utf-8', errors='replace').split('\n'):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('type') in ('item.started', 'item.updated', 'item.completed'):
            if event.get('item', {}).get('type') in kinds:
                result.append(event)
    return result


def make_generator(original):
    def generate(task, attempt_dir, previous, config, key, runtime):
        context, record = select_context(task['prompt'])
        context_path = attempt_dir / 'context.md'
        context_path.write_text(context, encoding='utf-8')
        baseline.write_json(attempt_dir / 'context.json', record)
        # Only the context path changes for this invocation. Model, schema,
        # timeouts, question, formal visibility and repair payload stay intact.
        call_config = dict(config, platform_context=context_path.resolve().as_posix())
        result = original(task, attempt_dir, previous, call_config, key, runtime)
        observed = tool_events(attempt_dir / 'events.jsonl')
        if observed:
            result.update(status='generation_error', error='Tool activity violates the supplied-context condition')
        result.update(agent=AGENT_ID, context_sha256=record['context_sha256'],
                      context_cards=[card['id'] for card in record['cards']],
                      tool_event_count=len(observed))
        baseline.write_json(attempt_dir / 'generation.json', result)
        return result
    return generate


def run(args):
    config = baseline.read_json(ROOT / args.config)
    check_config(config)
    files = agent_files()
    output = ROOT / config['results_directory'] / 'codesys' / (args.run_id or 'generation')
    if output.exists():
        raise FileExistsError('Choose an unused result directory: ' + str(output))
    original = baseline.generate
    # A process-local strategy adapter preserves the baseline source and loop.
    # The original function is restored even when a provider or compiler fails.
    baseline.generate = make_generator(original)
    try:
        baseline.run(args)
    finally:
        baseline.generate = original
        manifest_path = output / 'manifest.json'
        if manifest_path.exists():
            manifest = baseline.read_json(manifest_path)
            manifest['files'].update(files)
            manifest['agent'] = AGENT_ID
            manifest['context_policy'] += '; fixed dialect guidance selected using public question text only'
            manifest['first_attempt_policy'] = ('One model call before the initial native compile; '
                                                 'no hidden candidate compilation, rewriting, review call or selection')
            baseline.write_json(manifest_path, manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--tasks')
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    if args.preflight:
        config = baseline.read_json(ROOT / args.config)
        check_config(config)
        baseline.preflight(config)
        print('Preflight passed: agent, pinned Codex and CODESYS inputs checked')
    else:
        run(args)


if __name__ == '__main__':
    main()
