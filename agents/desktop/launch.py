"""Retain startup/import failures even when the MCP connection has closed."""
from __future__ import annotations

from pathlib import Path
import re
import sys
import traceback

from runtime import ensure_runtime


def launch(work):
    from jobs import TERMINAL, phase, read
    try:
        import worker
        worker.main(work)
    except BaseException as error:
        traceback.print_exc()
        phase(work, 'failed', error=re.sub(r'sk-[A-Za-z0-9_-]+', '[REDACTED]',
              'Worker startup/execution failed: ' + str(error)))
        return 1
    if read(work / 'status.json')['phase'] not in TERMINAL:
        phase(work, 'failed', error='The worker returned without a terminal result; inspect worker.log')
        return 1
    return 0


if __name__ == '__main__':
    ensure_runtime()
    from jobs import folder
    selected = Path(sys.argv[1]).resolve()
    if selected != folder(selected.name):
        raise ValueError('Invalid job directory')
    raise SystemExit(launch(selected))
