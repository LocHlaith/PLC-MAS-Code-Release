"""Account-level pacing for tool-free model calls, outside experiment outcomes."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time

from common import baseline as base

COMPILER_SLOTS = threading.BoundedSemaphore(2)


class TransportPending(RuntimeError):
    """No model response was obtained; keep the task in the execution queue."""


MARKERS = ('429', 'too many requests', 'rate limit', 'usage limit', 'credits exhausted',
           'insufficient balance', 'insufficient quota', 'payment required', 'reconnecting...', 'connection reset',
           'connection closed', 'stream disconnected', 'timed out', 'timeout',
           'service unavailable', '502 bad gateway', '503', '504')


def transient(text):
    return any(word in text.lower() for word in MARKERS)


def clean_events(text):
    lines = []
    for line in text.split('\n'):
        try:
            event = json.loads(line)
        except ValueError:
            lines.append(line)
            continue
        if event.get('type') in ('error', 'turn.failed') and transient(line):
            continue
        lines.append(line)
    return '\n'.join(lines)


def load_keys(config):
    """Read one secret per nonempty line without exposing values in diagnostics."""
    provider, variable, filename = base.API_CREDENTIALS[config.get('authentication', 'deepseek_api_key')]
    path = base.ROOT / filename
    content = path.read_text(encoding='utf-8-sig') if path.exists() else os.environ.get(variable, '')
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines or any(not re.fullmatch(r'sk-[A-Za-z0-9_-]+', line) for line in lines):
        raise ValueError('Expected one ' + provider + ' API key per nonempty line; credential contents are suppressed')
    return tuple(dict.fromkeys(lines))


class AccountPool:
    """Share cooldowns and one in-flight request per account across both arms."""
    def __init__(self, keys, variable, interval):
        self.keys = tuple(keys)
        self.variable = variable
        self.interval = interval
        self.next_start = [0.0] * len(keys)
        self.cooldown = [0.0] * len(keys)
        self.active = [False] * len(keys)
        self.preferred = 0
        self.lock = threading.Lock()

    def reserve(self):
        while True:
            with self.lock:
                now = time.monotonic()
                order = [(self.preferred + n) % len(self.keys) for n in range(len(self.keys))]
                eligible = [i for i in order if self.cooldown[i] <= now and not self.active[i]]
                available = [i for i in eligible if self.next_start[i] <= now]
                if available:
                    index = available[0]
                    self.active[index] = True
                    self.next_start[index] = now + self.interval
                    return index
                if all(value > now for value in self.cooldown):
                    raise TransportPending('Model response pending')
                delay = min((self.next_start[i] - now for i in eligible), default=1)
            time.sleep(max(0.01, min(delay, 1)))

    def release(self, index):
        with self.lock:
            self.active[index] = False

    def defer_account(self, index, seconds):
        with self.lock:
            self.cooldown[index] = max(self.cooldown[index], time.monotonic() + seconds)
            self.preferred = (index + 1) % len(self.keys)

    def ready(self):
        with self.lock:
            return any(value <= time.monotonic() and not self.active[i] for i, value in enumerate(self.cooldown))

    def redact(self, text):
        for key in self.keys:
            text = text.replace(key, '[REDACTED]')
        return text


class Gate:
    def __init__(self, interval):
        self.interval = interval
        self.next_start = 0.0
        self.cooldown = 0.0
        self.lock = threading.Lock()

    def wait(self):
        while True:
            with self.lock:
                delay = max(self.next_start, self.cooldown) - time.monotonic()
                if delay <= 0:
                    self.next_start = time.monotonic() + self.interval
                    return
            time.sleep(min(delay, 1))

    def defer(self, seconds):
        with self.lock:
            self.cooldown = max(self.cooldown, time.monotonic() + seconds)

    def ready(self):
        return time.monotonic() >= self.cooldown


def invoke(execute, gate, args, cwd, env, stdout, stderr, timeout, input_text=None):
    """Publish only a completed invocation; do not consume a model repair slot."""
    response = Path(args[args.index('--output-last-message') + 1])
    pool = gate if isinstance(gate, AccountPool) else None
    for attempt in range(max(2, len(pool.keys)) if pool else 2):
        account = pool.reserve() if pool else None
        call_env = env.copy()
        if pool:
            call_env[pool.variable] = pool.keys[account]
        else:
            gate.wait()
        try:
            with tempfile.TemporaryDirectory(prefix='plc-model-') as temporary:
                outcome = invoke_once(execute, args, cwd, call_env, timeout, input_text, Path(temporary),
                                      stdout, stderr, response, pool)
            return outcome
        except AccountUnavailable as error:
            # Other accounts can serve the identical request without consuming
            # a repair slot. Cooldowns belong only to the affected account.
            quota = error.quota
            if pool:
                pool.defer_account(account, 300 if quota else min(300, 60 * (2 ** attempt)))
            else:
                gate.defer(300 if quota else min(300, 60 * (2 ** attempt)))
                if quota:
                    break
        finally:
            if pool:
                pool.release(account)
    raise TransportPending('Model response pending')


class AccountUnavailable(RuntimeError):
    def __init__(self, quota):
        super().__init__('Model response pending')
        self.quota = quota


def invoke_once(execute, args, cwd, env, timeout, input_text, folder, stdout, stderr, response, pool):
    call = list(args)
    call[call.index('--output-last-message') + 1] = str(folder / 'response.json')
    try:
        result = execute(call, cwd, env, folder/'events.jsonl', folder/'stderr.log', timeout,
                         input_text=input_text)
    except Exception:
        # Process-start diagnostics must never include credentials or their environment.
        raise AccountUnavailable(False) from None
    events = (folder/'events.jsonl').read_text(encoding='utf-8', errors='replace')
    errors = (folder/'stderr.log').read_text(encoding='utf-8', errors='replace')
    parsed = base.parse_events(folder/'events.jsonl')
    # Forbidden tool use remains an observable model outcome.
    if (result['status'] == 'completed' and parsed['turn_completed']) or parsed['tool_calls']:
        redact = pool.redact if pool else lambda value: value
        Path(stdout).write_text(redact(clean_events(events) if parsed['turn_completed'] else events), encoding='utf-8')
        Path(stderr).write_text(redact('\n'.join(line for line in errors.split('\n') if not transient(line))), encoding='utf-8')
        if (folder/'response.json').exists():
            response.write_text(redact((folder/'response.json').read_text(encoding='utf-8',errors='replace')), encoding='utf-8')
        return result
    message = (events + '\n' + errors).lower()
    quota = any(s in message for s in ('usage limit', 'credits exhausted', 'insufficient balance', 'insufficient quota', 'payment required'))
    raise AccountUnavailable(quota)


@contextmanager
def services(configs, compiler_workers=2):
    """Share pacing, the login cache and compiler slots across all conditions."""
    original_execute, original_env, original_compile = base.execute, base.codex_environment, base.compile_solution
    gates = {}
    for config in configs:
        if config['model'] in gates:
            continue
        interval = config.get('request_interval_seconds', 0)
        gates[config['model']] = (Gate(interval) if config.get('authentication') == 'chatgpt' else
            AccountPool(load_keys(config), base.API_CREDENTIALS[config.get('authentication', 'deepseek_api_key')][1], interval))
    chatgpt = next((c for c in configs if c.get('authentication') == 'chatgpt'), None)
    prepared = original_env(chatgpt) if chatgpt else None
    slots = COMPILER_SLOTS if compiler_workers == 2 else threading.BoundedSemaphore(compiler_workers)

    def environment(config, runtime=None, key=None):
        env = (prepared.copy() if config.get('authentication') == 'chatgpt' else
               original_env(config, runtime, gates[config['model']].keys[0]))
        env['PLC_MAS_MODEL'] = config['model']
        return env

    def execute(args, cwd, env, stdout, stderr, timeout, input_text=None):
        model = env.get('PLC_MAS_MODEL')
        if model in gates and '--output-last-message' in args and 'exec' in args:
            return invoke(original_execute, gates[model], args, cwd, env, stdout, stderr, timeout, input_text)
        return original_execute(args, cwd, env, stdout, stderr, timeout, input_text)

    def compile_solution(*args, **kwargs):
        with slots:
            return original_compile(*args, **kwargs)

    base.execute, base.codex_environment, base.compile_solution = execute, environment, compile_solution
    try:
        yield gates
    finally:
        base.execute, base.codex_environment, base.compile_solution = original_execute, original_env, original_compile
