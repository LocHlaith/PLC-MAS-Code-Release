"""Run the compiler-context agent on TIA without changing CODESYS files."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys

TIA = Path(__file__).resolve().parent
AGENT = TIA.parent
ROOT = AGENT.parents[1]
AGENT_ID = 'codex-st-compile-v1'


def load_module(name, path):
    """Keep platform modules out of the shared context/runner import names."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name]


def load_parent(name):
    """Load the unchanged CODESYS implementation with isolated dependencies."""
    aliases = {'context': load_module('_compile_v1_codesys_context', AGENT / 'context.py')}
    if name != 'runner':
        aliases['runner'] = load_parent('runner')
    if name in ('parallel', 'recovery'):
        aliases['experiment'] = load_parent('experiment')
    if name == 'recovery':
        aliases['parallel'] = load_parent('parallel')
    missing = object()
    previous = {key: sys.modules.get(key, missing) for key in aliases}
    try:
        sys.modules.update(aliases)
        return load_module('_compile_v1_codesys_' + name, AGENT / (name + '.py'))
    finally:
        for key, value in previous.items():
            if value is missing:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value


shared = load_parent('runner')
baseline = shared.baseline
tool_events = shared.tool_events
agent_files = shared.agent_files


def check_config(config):
    if config.get('agent') != AGENT_ID or config.get('platform') != 'tia':
        raise ValueError('Select a TIA configuration for ' + AGENT_ID)
    if config.get('max_repairs') != 2 or config.get('repetitions') != 1:
        raise ValueError('Use one run and at most two compiler-guided repairs')
    if config.get('tia_transport', 'default') not in ('default', 'https'):
        raise ValueError('Unknown TIA model transport')
    if config.get('tia_transport') == 'https' and config.get('authentication') != 'chatgpt':
        raise ValueError('The HTTPS override requires OpenAI ChatGPT authentication')
    result_root = (ROOT / config['results_directory']).resolve()
    if not result_root.is_relative_to((ROOT / 'evaluation/results' / AGENT_ID).resolve()):
        raise ValueError('Optimized TIA results require their own agent namespace')
    for name, expected in config.get('agent_files', {}).items():
        if baseline.sha256(ROOT / name) != expected:
            raise ValueError('Agent input changed: ' + name)


def make_generator(original):
    context = load_module('_compile_v1_tia_context', TIA / 'context.py')
    transport = load_module('_compile_v1_tia_transport', TIA / 'transport.py')

    def generate(task, attempt_dir, previous_artifact, config, key, runtime):
        content, record = context.select_context(task['prompt'])
        context_path = attempt_dir / 'context.md'
        context_path.write_text(content, encoding='utf-8')
        baseline.write_json(attempt_dir / 'context.json', record)
        call_config = dict(config, platform_context=context_path.resolve().as_posix())
        result = transport.invoke(original, baseline, attempt_dir, call_config,
                                  task, attempt_dir, previous_artifact, call_config, key, runtime)
        observed = tool_events(attempt_dir / 'events.jsonl')
        if observed:
            result.update(status='generation_error', error='Tool activity violates the supplied-context condition')
        result.update(agent=AGENT_ID, context_sha256=record['context_sha256'],
                      context_cards=[card['id'] for card in record['cards']], tool_event_count=len(observed))
        baseline.write_json(attempt_dir / 'generation.json', result)
        return result
    return generate


def run(args):
    from layout import condition_dir
    config = baseline.read_json(ROOT / args.config)
    check_config(config)
    output = condition_dir('tia', config['results_directory']) / (args.run_id or 'generation')
    resume = getattr(args, 'resume', False)
    if output.exists() and not resume:
        raise FileExistsError('Choose an unused TIA result directory: ' + str(output))
    files = agent_files()
    original = baseline.generate
    original_read = baseline.read_json
    manifest_path = output / 'manifest.json'
    preserved = {}
    if resume:
        saved = original_read(manifest_path)
        for name, digest in saved['files'].items():
            if baseline.sha256(ROOT / name) != digest:
                raise ValueError('Resume input changed: ' + name)
        preserved = {name: saved[name] for name in ('transport_transitions',) if name in saved}

        def read_for_resume(path):
            record = original_read(path)
            if Path(path).resolve() == manifest_path.resolve():
                # The shared evaluator validates its own inputs. Agent inputs
                # were checked above and are restored in the final manifest.
                record['files'] = {name: digest for name, digest in record['files'].items()
                                   if name not in files or name == config.get('platform_context')}
            return record

        baseline.read_json = read_for_resume
    baseline.generate = make_generator(original)
    try:
        baseline.run(args)
    finally:
        baseline.generate = original
        baseline.read_json = original_read
        if manifest_path.exists():
            manifest = baseline.read_json(manifest_path)
            manifest.update(preserved)
            manifest['files'].update(files)
            manifest['agent'] = AGENT_ID
            manifest['context_policy'] += '; TIA dialect guidance selected using public question text only'
            manifest['first_attempt_policy'] = ('One model call before the initial native compile; '
                                               'no hidden candidate compilation, rewriting, review call or selection')
            baseline.write_json(manifest_path, manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', default='generation')
    parser.add_argument('--tasks')
    parser.add_argument('--resume', action='store_true', help='Continue a stopped condition using retained task results')
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    if args.preflight:
        config = baseline.read_json(ROOT / args.config)
        check_config(config)
        baseline.preflight(config)
        print('Preflight passed: TIA agent, pinned Codex and authentication checked')
    else:
        run(args)


if __name__ == '__main__':
    main()
