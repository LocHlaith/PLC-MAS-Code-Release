"""Find and verify a standalone CPython runtime, including from older launchers."""
from __future__ import annotations

from functools import lru_cache
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys


def supported(info):
    return (info.get('implementation') == 'CPython' and tuple(info.get('version', ())) >= (3, 12)
            and (os.name != 'nt' or info.get('compiler', '').startswith('MSC')))


def probe(executable):
    code = ('import json,platform,sys,tomllib; print(json.dumps(dict('
            'executable=sys.executable,version=list(sys.version_info[:3]),'
            'implementation=platform.python_implementation(),compiler=platform.python_compiler())))')
    try:
        result = subprocess.run([str(executable), '-I', '-B', '-c', code], capture_output=True,
                                text=True, encoding='utf-8', timeout=5,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        info = json.loads(result.stdout) if result.returncode == 0 else {}
        return info if supported(info) else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def candidates():
    yield sys.executable
    roaming = Path(os.environ.get('APPDATA', Path.home() / 'AppData/Roaming'))
    local = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local'))
    for directory, pattern in [(roaming / 'uv/python', 'cpython-*/python.exe'),
                               (local / 'Programs/Python', 'Python*/python.exe')]:
        yield from sorted(directory.glob(pattern), reverse=True)
    for name in ('python3', 'python'):
        executable = shutil.which(name)
        if executable:
            yield executable


@lru_cache(maxsize=1)
def select_runtime():
    """Inspect executable output, never trust a launcher label or directory name."""
    seen = set()
    for candidate in candidates():
        path = Path(candidate).resolve()
        # Store aliases can open an installer; versioned app runtimes disappear on updates.
        if 'windowsapps' in {part.lower() for part in path.parts} or str(path).lower() in seen:
            continue
        seen.add(str(path).lower())
        if path.is_file():
            info = probe(path)
            if info:
                return info
    raise RuntimeError('No standalone CPython 3.12+ with tomllib was found. Install CPython or uv Python, then rerun agents/desktop/install.py.')


def ensure_runtime():
    """Bootstrap entry points before importing modules unavailable in Python 3.10."""
    current = dict(implementation=platform.python_implementation(), version=list(sys.version_info[:3]),
                   compiler=platform.python_compiler())
    if supported(current):
        return
    selected = select_runtime()['executable']
    raise SystemExit(subprocess.call([selected, '-u', '-B', *sys.argv],
                     stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr,
                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
