"""Persisted desktop jobs. Model and compiler processes run outside the MCP loop."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone

from catalog import ROOT, PHASES, read, request
from runtime import select_runtime

RUNS = ROOT / 'evaluation/desktop-runs'
TERMINAL = {'completed', 'failed', 'cancelled', 'awaiting_web'}


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    try:
        for attempt in range(20):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(.05)
    finally:
        tmp.unlink(missing_ok=True)


def folder(run_id):
    if not isinstance(run_id, str) or not re.fullmatch(r'[a-f0-9]{32}', run_id):
        raise ValueError('Invalid run ID')
    result = (RUNS / run_id).resolve()
    if not result.is_relative_to(RUNS.resolve()) or not (result / 'request.json').is_file():
        raise ValueError('Unknown desktop run')
    return result


def phase(work, name, **fields):
    previous = read(work / 'status.json') if (work / 'status.json').exists() else {}
    row = dict(run_id=work.name, phase=name, title=PHASES[name][0], icon=PHASES[name][1],
               updated_at=now(), revision=previous.get('revision', 0) + 1, **fields)
    write(work / 'status.json', row)
    with (work / 'events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def start(args):
    args = dict(args)
    request_id = args.pop('request_id', None)
    if request_id is not None and (not isinstance(request_id, str) or not re.fullmatch(r'[a-f0-9]{32}', request_id)):
        raise ValueError('request_id must be a fresh 32-character lowercase UUID hex string')
    payload = request(args)
    work = RUNS / (request_id or uuid.uuid4().hex)
    def existing():
        until = time.monotonic() + 3
        while not (work / 'status.json').exists() and time.monotonic() < until:
            time.sleep(.05)
        if not (work / 'status.json').exists():
            raise ValueError('This request is still being registered. Retain its request_id and inspect it before retrying.')
        if read(work / 'request.json') != payload:
            raise ValueError('request_id already belongs to different inputs; use read_run to inspect it')
        return status(work.name)
    if work.exists():
        return existing()
    runtime = select_runtime()
    try:
        work.mkdir(parents=True)
    except FileExistsError:
        return existing()
    write(work / 'request.json', payload)
    phase(work, 'queued', agent=payload['agent_id'], model=payload['model'], platform=payload['platform'])
    try:
        with (work / 'worker.log').open('wb') as log:
            child = subprocess.Popen([runtime['executable'], '-u', '-B', str(Path(__file__).with_name('launch.py')), str(work)],
                                     cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        write(work / 'process.json', dict(pid=child.pid, started_at=now(), runtime=runtime))
    except Exception:
        phase(work, 'failed', error='The desktop worker could not be started')
    return status(work.name)


def status(run_id, after_revision=0, wait_seconds=0):
    if type(after_revision) is not int or after_revision < 0 or not isinstance(wait_seconds, (int, float)) or not 0 <= wait_seconds <= 25:
        raise ValueError('Use a nonnegative revision and a wait of at most 25 seconds')
    work = folder(run_id)
    until = time.monotonic() + wait_seconds
    while True:
        state = read(work / 'status.json')
        if state['revision'] > after_revision or state['phase'] in TERMINAL or state['phase'] == 'clarification' or time.monotonic() >= until:
            break
        time.sleep(.15)
    payload = read(work / 'request.json')
    result = dict(state, agent=payload['agent_id'], model=payload['model'], platform=payload['platform'],
                  output_directory=str(work), task_id=payload['task']['id'])
    if state['phase'] == 'clarification':
        result['questions'] = read(work / 'questions.json')
    if (work / 'outcome.json').exists():
        result['outcome'] = read(work / 'outcome.json')
    if (work / 'events.jsonl').exists():
        result['events'] = [json.loads(line) for line in (work / 'events.jsonl').read_text(encoding='utf-8').split('\n')
                            if line.strip()][-12:]
    if state['phase'] == 'awaiting_web':
        job = work / 'candidate/formal'
        handoff = read(job / 'handoff.json')
        result['web_handoff'] = dict(directory=str(job), output_directory=str(job / handoff['output_directory']),
                                    skill=str(ROOT / '.agents/skills/plcmodelchecker-web/SKILL.md'))
    return result


def answer(run_id, answers):
    work = folder(run_id)
    if read(work / 'status.json')['phase'] != 'clarification':
        raise ValueError('This run is not waiting for clarification')
    questions = read(work / 'questions.json')
    ids = {q['id'] for q in questions}
    if not isinstance(answers, dict) or set(answers) != ids:
        raise ValueError('Reply once to every question ID; use an empty string to decline')
    if any(not isinstance(a, str) or len(a) > 600 for a in answers.values()):
        raise ValueError('Each answer must be a string of at most 600 characters')
    if (work / 'answers.json').exists():
        if read(work / 'answers.json') != answers:
            raise ValueError('The clarification round already has replies')
    else:
        write(work / 'answers.json', answers)
    return dict(run_id=run_id, accepted=True)


def cancel(run_id):
    work = folder(run_id)
    state = read(work / 'status.json')
    if state['phase'] == 'awaiting_web':
        phase(work, 'cancelled')
        return dict(run_id=run_id, phase='cancelled', cancellation_requested=True)
    if state['phase'] in TERMINAL:
        return dict(run_id=run_id, phase=state['phase'], cancellation_requested=False)
    write(work / 'cancel.json', dict(requested_at=now()))
    return dict(run_id=run_id, cancellation_requested=True)


def finalize(run_id):
    work = folder(run_id)
    if read(work / 'status.json')['phase'] not in ('awaiting_web', 'completed'):
        raise ValueError('Wait for local verification before collecting the website result')
    job = work / 'candidate/formal'
    handoff = read(job / 'handoff.json')
    output = (job / handoff['output_directory']).resolve()
    if not output.is_relative_to(job.resolve()) or not (output / 'web-result.json').is_file():
        raise ValueError('Complete the browser skill and save its observed web-result.json first')
    process = subprocess.run([sys.executable, '-B', str(ROOT / 'agents/codex-st-formal-v1/runner.py'),
                              '--formal-report', str(job)], cwd=ROOT, capture_output=True, timeout=60,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if process.returncode:
        raise ValueError('Formal evidence validation failed; inspect the retained verification files')
    summary = read(job / 'formal-summary.json')
    if summary.get('jobs') != 1 or not summary['results'][0]['web'].get('evidence'):
        raise ValueError('The website evidence did not pass candidate and contract validation')
    outcome = read(work / 'outcome.json')
    outcome['formal'] = summary
    write(work / 'outcome.json', outcome)
    phase(work, 'completed')
    return status(run_id)
