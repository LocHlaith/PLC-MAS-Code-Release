"""Register the native plugins and local MCP tools for this checkout."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import time
from runtime import ensure_runtime, select_runtime
if __name__ == '__main__':
    ensure_runtime()
import tomllib

from catalog import ROOT, AGENTS, config_path, read
from build_plugins import build

BEGIN = '# BEGIN PLC-MAS native integration'
END = '# END PLC-MAS native integration'


def configuration(original, root=ROOT, python=sys.executable):
    if (BEGIN in original) != (END in original) or original.count(BEGIN) > 1 or original.count(END) > 1:
        raise ValueError('The managed desktop configuration markers are inconsistent')
    if BEGIN in original:
        start, end = original.index(BEGIN), original.index(END) + len(END)
        original = original[:start] + original[end:]
    parsed = tomllib.loads(original)
    if 'plc_mas' in parsed.get('mcp_servers', {}):
        raise ValueError('An unmanaged plc_mas server already exists; preserve it and resolve the conflict')
    for info in AGENTS.values():
        if info['id'] + '@plc-mas' in parsed.get('plugins', {}):
            raise ValueError('An unmanaged PLC plugin setting already exists')
    lines = [BEGIN, '[mcp_servers.plc_mas]', 'command = ' + json.dumps(str(python)),
             'args = ' + json.dumps(['-u', '-B', str(root / 'agents/desktop/server.py')]),
             'startup_timeout_sec = 20', 'tool_timeout_sec = 90']
    for info in AGENTS.values():
        lines += ['', '[plugins.' + json.dumps(info['id'] + '@plc-mas') + ']', 'enabled = true']
    lines += [END, '']
    text = original.rstrip() + '\n\n' + '\n'.join(lines)
    tomllib.loads(text)
    return text.lstrip()


def register_plugins(codex):
    """Let the official client maintain its own installed plugin cache."""
    process = subprocess.Popen([codex, 'app-server'], cwd=ROOT, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8',
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    inbox = queue.Queue()
    def collect():
        for line in process.stdout:
            inbox.put(json.loads(line))
    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    serial = 0
    def call(method, params):
        nonlocal serial
        serial += 1
        process.stdin.write(json.dumps(dict(id=serial, method=method, params=params)) + '\n')
        process.stdin.flush()
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            message = inbox.get(timeout=max(.01, deadline - time.monotonic()))
            if message.get('id') == serial:
                if 'error' in message:
                    raise RuntimeError(message['error'])
                return message['result']
        raise TimeoutError(method)
    try:
        call('initialize', dict(clientInfo=dict(name='plc-plugin-installer', version='1.0.0')))
        for info in AGENTS.values():
            call('plugin/install', dict(marketplacePath=str(ROOT / '.agents/plugins/marketplace.json'), pluginName=info['id']))
    finally:
        process.terminate()
        process.wait(timeout=10)
        reader.join(timeout=2)
        process.stdin.close()
        process.stdout.close()


def install(check=False, codex=None):
    build(check=True)
    runtime = select_runtime()
    path = ROOT / '.codex/config.toml'
    current = path.read_text(encoding='utf-8') if path.exists() else ''
    expected = configuration(current, python=runtime['executable'])
    if check:
        if current != expected:
            raise ValueError('Run install.py to register this checkout')
    else:
        path.parent.mkdir(exist_ok=True)
        path.write_text(expected, encoding='utf-8', newline='\n')
        codex = codex or shutil.which('codex') or read(config_path('compile', 'gpt-6.1-sol', 'codesys'))['codex_executable']
        if not Path(codex).is_file():
            raise ValueError('Configuration registered. Supply --codex with the installed Codex executable to install the plugins.')
        register_plugins(codex)
    return dict(status='pass', config=str(path), runtime=runtime, plugins=list(info['id'] for info in AGENTS.values()),
                models=['gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro'],
                next_action='Open a fresh chat or reload Codex to discover the registered plugins and tools.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--codex', help='Official Codex executable; defaults to PATH or the configured CLI')
    args = parser.parse_args()
    print(json.dumps(install(args.check, args.codex), indent=2))
