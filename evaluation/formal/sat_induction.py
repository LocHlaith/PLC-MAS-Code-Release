"""Run NuSMV's unbounded SAT k-induction on the exact PLCverif model."""
from pathlib import Path
import re
import subprocess
import time

from .__main__ import digest


def check(work, executable, bound=80, timeout=60):
    models = list((work/'output').glob('*.smv'))
    if len(models) != 1:
        return dict(result='Unknown', reason='Expected one generated native model')
    model = models[0]
    text = model.read_text(encoding='utf-8')
    if len(re.findall(r'^INVARSPEC\b', text, re.M)) != 1 or re.search(r'^CTLSPEC\b', text, re.M):
        return dict(result='Unknown', reason='Expected the single unchanged invariant model')
    folder = work/'sat-induction'
    folder.mkdir()
    commands = f'read_model -i ../output/{model.name}\ngo_bmc\ncheck_invar_bmc -a een-sorensson -k {int(bound)}\nquit\n'
    (folder/'commands.txt').write_text(commands, encoding='utf-8', newline='\n')
    record = dict(model_sha256=digest(model), executable_sha256=digest(executable),
                  method='NuSMV een-sorensson unbounded invariant induction', max_k=bound)
    started = time.monotonic()
    with (folder/'stdout.log').open('wb') as stdout, (folder/'stderr.log').open('wb') as stderr:
        try:
            record['returncode'] = subprocess.run([str(executable), '-source', 'commands.txt'], cwd=folder,
                stdout=stdout, stderr=stderr, timeout=timeout,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).returncode
        except subprocess.TimeoutExpired:
            record['timeout'] = True
    record['elapsed_seconds'] = round(time.monotonic()-started, 3)
    output = (folder/'stdout.log').read_text(encoding='utf-8', errors='replace')
    record['result'] = 'Unknown'
    if digest(model) != record['model_sha256']:
        record.update(result='Error', reason='Generated native model changed during checking')
    elif record.get('returncode') == 0:
        # A bound reached without a proof is never success. The tool must emit
        # its explicit unbounded invariant conclusion after base/step checking.
        if re.search(r'^-- invariant .*\bis true\s*$', output, re.M):
            record['result'] = 'Satisfied'
        elif re.search(r'^-- invariant .*\bis false\s*$', output, re.M):
            record['result'] = 'Violated'
    return record
