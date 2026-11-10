"""Reconstruct every optimized prompt and inspect all tool-event phases."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from context import ROOT, select_context
from runner import tool_events

sys.path.insert(0, str(ROOT / 'evaluation'))
from closeout import expected_prompt
from run import read_json, sha256, write_json


def audit(source):
    source = (ROOT / source).resolve()
    manifest = read_json(source / 'manifest.json')
    for name, expected in manifest['files'].items():
        if sha256(ROOT / name) != expected:
            raise ValueError('Recorded source changed: ' + name)
    config = manifest['config']
    tasks = {t['id']: t for c in config['collections'] for t in read_json(ROOT / 'datasets' / c / 'tasks.json')}
    attempts, findings, threads = [], [], []
    for directory in sorted(source.glob('*/attempt-*')):
        task = tasks[directory.parent.name]
        context, selection = select_context(task['prompt'])
        local_findings = []
        if (directory / 'context.md').read_text(encoding='utf-8') != context:
            local_findings.append('Context text differs from public-question selection')
        if read_json(directory / 'context.json') != selection:
            local_findings.append('Context selection record differs')
        local_config = dict(config, platform_context=(directory / 'context.md').as_posix())
        expected, spec = expected_prompt(directory, task, local_config, lambda name: ROOT / name)
        instruction = directory / 'instruction.txt'
        if not instruction.exists():
            local_findings.append('Invocation was interrupted before prompt persistence')
        elif instruction.read_text(encoding='utf-8') != expected:
            local_findings.append('Prompt differs from permitted inputs')
        spec_path = directory / 'specification.md'
        if (spec is None and spec_path.exists()) or (spec is not None and
                (not spec_path.exists() or spec_path.read_text(encoding='utf-8') != spec)):
            local_findings.append('Formal visibility mismatch')
        events = directory / 'events.jsonl'
        if events.exists():
            if tool_events(events):
                local_findings.append('Tool activity was recorded')
            for line in events.read_text(encoding='utf-8', errors='replace').split('\n'):
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get('type') == 'thread.started':
                    threads.append(event['thread_id'])
        compiled = directory / 'codesys/result.json'
        if compiled.exists() and read_json(compiled)['solution_sha256'] != sha256(directory / 'solution.json'):
            local_findings.append('Compiled artifact hash mismatch')
        relative = directory.relative_to(ROOT).as_posix()
        findings.extend(dict(attempt=relative, message=message) for message in local_findings)
        attempts.append(dict(path=relative, prompt_sha256=sha256(instruction) if instruction.exists() else None,
                             context_sha256=selection['context_sha256'], matched=not local_findings))
    if len(set(threads)) != len(threads):
        findings.append(dict(message='A conversation identifier was reused'))
    result = dict(status='pass' if not findings else 'fail', attempts=attempts, findings=findings,
                  conversation_ids=threads, matched_prompts=sum(row['matched'] for row in attempts))
    write_json(source / 'context-audit.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    result = audit(args.run)
    print(json.dumps({k: result[k] for k in ('status', 'matched_prompts', 'findings')}, indent=2))
    raise SystemExit(0 if result['status'] == 'pass' else 1)
