"""Execute one selected agent, keeping the native desktop request responsive."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from runtime import ensure_runtime
if __name__ == '__main__':
    ensure_runtime()
import tomllib

from catalog import ROOT, read
from jobs import phase, write


class Cancelled(BaseException):
    pass


def check_cancel(work):
    if (work / 'cancel.json').exists():
        raise Cancelled()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def execution(work, overrides=()):
    """Keep the inherited command contract and add cancellation of owned children."""
    def execute(args, cwd, env, stdout, stderr, timeout, input_text=None):
        check_cancel(work)
        if overrides and isinstance(args, list) and len(args) > 1 and args[1] == 'exec':
            args = args[:2] + [piece for item in overrides for piece in ('-c', item)] + args[2:]
        started = time.monotonic()
        # A file-backed stdin avoids pipe deadlock with long proof prompts.
        with tempfile.TemporaryFile() as source, open(stdout, 'wb') as out, open(stderr, 'wb') as err:
            if input_text is not None:
                source.write(input_text.encode('utf-8'))
                source.seek(0)
            process = subprocess.Popen(args, cwd=cwd, env=env, stdin=source if input_text is not None else subprocess.DEVNULL,
                                       stdout=out, stderr=err, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            timed_out = False
            try:
                while process.poll() is None:
                    check_cancel(work)
                    if time.monotonic() - started > timeout:
                        timed_out = True
                        break
                    time.sleep(.15)
            finally:
                if process.poll() is None:
                    if os.name == 'nt':
                        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
                    else:
                        process.terminate()
                    process.wait(timeout=30)
        return dict(status='timeout' if timed_out else ('completed' if process.returncode == 0 else 'process_error'),
                    exit_code=process.returncode, pid=process.pid, elapsed_seconds=round(time.monotonic() - started, 3))
    return execute


@contextmanager
def compiler_slot(work, platform):
    lock_path = Path(tempfile.gettempdir()) / ('plc-mas-desktop-' + platform + '.lock')
    with lock_path.open('a+b') as lock:
        if lock.tell() == 0:
            lock.write(b'0')
            lock.flush()
        phase(work, 'compiler_wait')
        while True:
            check_cancel(work)
            lock.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(.25)
        try:
            yield
        finally:
            lock.seek(0)
            if os.name == 'nt':
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def responder(work, selected, original):
    def respond(task, questions, policy):
        check_cancel(work)
        if selected != 'interactive' or not questions:
            return original(task, questions, selected if selected != 'interactive' else 'no_answer')
        write(work / 'questions.json', questions)
        phase(work, 'clarification', question_count=len(questions))
        while not (work / 'answers.json').exists():
            check_cancel(work)
            time.sleep(.25)
        answers = read(work / 'answers.json')
        dialog = original(task, questions, 'no_answer')
        dialog['policy'] = 'interactive'
        for row, route in zip(dialog['transcript'], dialog['routing']):
            value = answers[row['id']].strip()
            if value:
                row.update(status='answered', answer=value)
                route.update(disposition='answered', answer_sha256=hashlib.sha256(value.encode()).hexdigest(),
                             answer_characters=len(value))
        dialog['answered'] = sum(r['status'] == 'answered' for r in dialog['transcript'])
        dialog['answer_characters'] = sum(r['answer_characters'] for r in dialog['routing'])
        dialog['information_class'] = 'user_clarification' if dialog['answered'] else 'public_context_only'
        return dialog
    return respond


def desktop_auth(base, config):
    """Use the current account without copying tokens or rewriting its config."""
    if config.get('authentication') != 'chatgpt':
        return []
    home = Path(os.environ.get('PLC_MAS_CHATGPT_HOME') or os.environ.get('CODEX_HOME') or Path.home() / '.codex').resolve()
    provider = tomllib.loads((ROOT / base.provider_config(config)).read_text(encoding='utf-8'))
    provider.setdefault('features', {}).update(apps=False, plugins=False, memories=False)
    existing = home / 'config.toml'
    if existing.exists():
        for name in tomllib.loads(existing.read_text(encoding='utf-8')).get('mcp_servers', {}):
            provider.setdefault('mcp_servers', {})[name] = dict(enabled=False)
    overrides = []
    def flatten(value, path=()):
        for name, item in value.items():
            current = (*path, json.dumps(name))
            if isinstance(item, dict):
                flatten(item, current)
            else:
                overrides.append('.'.join(current) + '=' + json.dumps(item, ensure_ascii=False))
    flatten(provider)
    def environment(config, runtime=None, key=None):
        return dict(os.environ, CODEX_HOME=str(home), NO_COLOR='1')
    base.codex_environment = environment
    return overrides


def instrument(base, work, overrides=()):
    original_generate, original_compile = base.generate, base.compile_solution
    base.execute = execution(work, overrides)

    def generate(task, attempt_dir, previous, config, key, runtime):
        check_cancel(work)
        phase(work, 'repair' if previous else 'generation', attempt=attempt_dir.name)
        return original_generate(task, attempt_dir, previous, config, key, runtime)

    def compile_solution(solution, output, config):
        with compiler_slot(work, config.get('platform', 'codesys')):
            phase(work, 'compilation', attempt=output.parent.name)
            return original_compile(solution, output, config)
    base.generate, base.compile_solution = generate, compile_solution


def compile_task(runner, task, folder, config, key, runtime_root):
    base = runner.baseline
    folder.mkdir()
    generate = runner.make_generator(base.generate)
    record = dict(task_id=task['id'], status='failed', attempts=[])
    previous = None
    for attempt in range(config['max_repairs'] + 1):
        dest = folder / ('attempt-%02d' % attempt)
        dest.mkdir()
        with base.runtime_directory(runtime_root) as runtime:
            generated = generate(task, dest, previous, config, key, runtime)
        entry = dict(attempt=attempt, generation=generated)
        record['attempts'].append(entry)
        if generated['status'] in ('generation_error', 'context_violation'):
            record['status'] = generated['status']
            break
        if generated['status'] == 'artifact_error':
            previous = dict(response=(dest / 'response.json').read_text(encoding='utf-8') if (dest / 'response.json').exists() else '',
                            feedback=generated['error'])
            continue
        compiled = base.compile_solution(dest / 'solution.json', dest / config.get('platform', 'codesys'), config)
        entry['compile'] = compiled
        if compiled['status'] == 'pass':
            record['status'] = 'compiled'
            break
        if compiled['status'] == 'infrastructure_error':
            record['status'] = 'infrastructure_error'
            break
        previous = dict(solution=read(dest / 'solution.json'), feedback=compiled)
    base.write_json(folder / 'result.json', record)
    return record


def model_key(base, config):
    if config.get('authentication') == 'chatgpt':
        return None
    provider, variable, filename = base.API_CREDENTIALS[config.get('authentication', 'deepseek_api_key')]
    raw = os.environ.get(variable)
    if not raw:
        path = ROOT / filename
        if not path.is_file():
            raise ValueError('Supply ' + variable + ' or the local credential file described in secrets/README.md')
        raw = path.read_text(encoding='utf-8-sig')
    keys = [line.strip() for line in raw.splitlines() if line.strip()]
    if not keys or any(not re.fullmatch(r'sk-[A-Za-z0-9_-]+', value) for value in keys):
        raise ValueError('Supply valid local ' + provider + ' credentials')
    return keys[0]


def main(work):
    payload = read(work / 'request.json')
    agent, config, task = payload['agent'], payload['config'], payload['task']
    key = None
    try:
        phase(work, 'preflight')
        source = ROOT / 'agents' / payload['agent_id']
        if agent == 'compile':
            if payload['platform'] == 'tia':
                source /= 'tia'
            sys.path.insert(0, str(source))
            runner = load('desktop_compile_runner', source / 'runner.py')
            base = runner.baseline
            runner.check_config(config)
        else:
            sys.path.insert(0, str(ROOT / 'agents/codex-st-intent-v1'))
            runner = load('desktop_intent_runner', ROOT / 'agents/codex-st-intent-v1/runner.py')
            base = runner.baseline
            if agent == 'formal':
                sys.path.insert(0, str(source))
                from conditions import install
                install()
                runner = load('desktop_formal_generation', source / 'generation.py')
                from capability import load_profile
                profile = load_profile(config)
            else:
                profile = runner.check_config(config)
            original_plan = runner.generate_plan

            def plan(*args, **kwargs):
                check_cancel(work)
                phase(work, 'planning')
                return original_plan(*args, **kwargs)
            runner.generate_plan = plan
            runner.respond = responder(work, payload['clarification'], runner.respond)
        key = model_key(base, config)
        instrument(base, work, desktop_auth(base, config))
        base.preflight(config)
        runtime_root = Path(os.environ.get('LOCALAPPDATA', tempfile.gettempdir())) / 'PLC-MAS/desktop-runtime'
        runtime_root.mkdir(parents=True, exist_ok=True)
        candidate = work / 'candidate'
        if agent == 'compile':
            record = compile_task(runner, task, candidate, config, key, runtime_root)
        else:
            record = runner.run_task(task, candidate, config, key, runtime_root, profile)
        check_cancel(work)
        outcome = dict(status=record['status'], attempts=len(record['attempts']), result=str(candidate / 'result.json'))
        if record['status'] != 'compiled':
            if record.get('error'):
                outcome['error'] = record['error']
            calls = [record.get('planning', {})] + [a.get('generation', {}) for a in record['attempts']]
            outcome['diagnostics'] = [dict(status=c.get('status'), error=c.get('error'), errors=c.get('errors', []))
                                      for c in calls if c.get('error') or c.get('errors')]
            write(work / 'outcome.json', outcome)
            phase(work, 'failed', reason=record['status'])
            return
        accepted = next(a for a in record['attempts'] if a.get('compile', {}).get('status') == 'pass')
        artifact = candidate / ('attempt-%02d' % accepted['attempt']) / 'solution.json'
        # The common renderer is independent of proof construction and model calls.
        sys.path.insert(0, str(ROOT / 'agents/codex-st-formal-v1'))
        import verification
        source_text = verification.render(read(artifact), payload['platform'])
        code = work / ('candidate.scl' if payload['platform'] == 'tia' else 'candidate.st')
        code.write_text(source_text, encoding='utf-8', newline='\n')
        outcome.update(solution=str(artifact), source=str(code), source_text=source_text,
                       solution_sha256=accepted['compile']['solution_sha256'], compiler=accepted['compile']['status'])
        write(work / 'outcome.json', outcome)
        if agent == 'formal':
            phase(work, 'proof')
            job = verification.prepare(task, artifact, candidate / 'formal', payload['platform'],
                                       accepted['compile']['solution_sha256'], config['formal_specification_visible'])
            verifier = load('desktop_proof_worker', ROOT / 'agents/codex-st-formal-v1/worker.py')
            original_call, original_native = verifier.call_model, verifier.native_command

            def call(*args, **kwargs):
                phase(work, 'review' if Path(args[0]).name == 'review' else 'proof')
                return original_call(*args, **kwargs)

            def native(*args, **kwargs):
                phase(work, 'native_verification')
                return original_native(*args, **kwargs)
            verifier.call_model, verifier.native_command = call, native
            # The desktop browser performs a fresh observation. A historical
            # preflight must never be reported as a new website attempt.
            verifier.record_web_blocker = lambda job: None
            outcome['formal'] = verifier.verify_candidate(job, config, key, runtime_root)
            write(work / 'outcome.json', outcome)
            phase(work, 'awaiting_web')
        else:
            phase(work, 'completed')
    except Cancelled:
        phase(work, 'cancelled')
    except Exception as error:
        message = str(error)
        if key:
            message = message.replace(key, '[REDACTED]')
        message = re.sub(r'sk-[A-Za-z0-9_-]+', '[REDACTED]', message)
        phase(work, 'failed', error=message)


if __name__ == '__main__':
    from jobs import folder
    selected = Path(sys.argv[1]).resolve()
    if selected != folder(selected.name):
        raise ValueError('Invalid job directory')
    main(selected)
