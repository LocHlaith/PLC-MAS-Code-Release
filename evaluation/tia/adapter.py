"""TIA Portal V21 backend for the shared baseline runner (offline compilation)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]

INSTRUCTION = '''Implement the supplied PLC task using Siemens TIA Portal V21 SCL.
The original benchmark mentions CODESYS; this experimental condition targets the
configured S7-1500 CPU 1511-1 PN V2.9. Preserve all requested public names, types,
directions and behavior, including the shared 10 ms synthetic scan semantics.
Return JSON conforming to solution.schema.json. Prefer FUNCTION_BLOCK objects.
Each POU declaration contains the SCL block header, optional attributes and VERSION,
and all VAR sections. Its implementation contains only the body, without BEGIN or
END_FUNCTION_BLOCK/END_FUNCTION/END_ORGANIZATION_BLOCK. Use kind program only for
an ORGANIZATION_BLOCK. Each DUT declaration is a complete TIA TYPE ... END_TYPE.
Use valid TIA external-source syntax, including quoted block/type names and #local
references where appropriate. Use VAR for persistent FB variables, VAR_TEMP for
temporary variables, and Siemens SCL expressions and built-ins. The host adds BEGIN
and the matching block terminator, imports all objects, and compiles the PLC software.
The template contains no CODESYS/OSCAT/LGF libraries. Implement helpers when needed.
Do not silently narrow interfaces or substitute incompatible types to obtain a pass.
Report unsupported features in notes. If no entry name is specified, use FB_<task ID
with hyphens replaced by underscores>. Do not name a POU PLC_PRG.
Use only the supplied question, invocation environment and compiler feedback.
Return the artifact without calling tools. The external harness owns compilation.
Do not use web search, plugins or other agents.
Do not claim compilation or behavioral test success. Return the complete JSON artifact.
'''


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_bridge(config):
    """Reuse the trusted executable unless source or its installed binary changed."""
    source = ROOT / 'evaluation/tia/Bridge.cs'
    cache = Path(os.environ['LOCALAPPDATA']) / 'PLC-MAS/tia-bridge-v21'
    cache.mkdir(parents=True, exist_ok=True)
    executable = cache / 'Bridge.exe'
    stamp = cache / 'build.json'
    if executable.exists() and stamp.exists():
        recorded = json.loads(stamp.read_text(encoding='utf-8'))
        if recorded == {'source_sha256': digest(source), 'executable_sha256': digest(executable)}:
            return executable
    api = Path(config['tia_api_directory'])
    compiler = config['tia_csharp_compiler']
    subprocess.run([compiler, '/nologo', '/target:exe', '/platform:x64',
                    '/out:' + str(executable), '/reference:' + str(api / 'Siemens.Engineering.Base.dll'),
                    '/reference:' + str(api / 'Siemens.Engineering.Step7.dll'),
                    '/reference:System.Web.Extensions.dll', str(source)], check=True,
                   capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    stamp.write_text(json.dumps({'source_sha256': digest(source),
                                'executable_sha256': digest(executable)}), encoding='utf-8')
    return executable


def render_solution(solution):
    """Serialize explicit declarations; never guess splits or rewrite task types."""
    endings = {'function_block': 'END_FUNCTION_BLOCK', 'function': 'END_FUNCTION',
               'program': 'END_ORGANIZATION_BLOCK'}
    headers = {'function_block': 'FUNCTION_BLOCK', 'function': 'FUNCTION',
               'program': 'ORGANIZATION_BLOCK'}
    sections = []
    for dut in solution['duts']:
        sections.append(dut['declaration'].strip())
    for pou in solution['pous']:
        expected = headers[pou['kind']]
        match = re.match(r'\s*' + expected + r'\s+(?:"([^"]+)"|([A-Za-z_]\w*))',
                         pou['declaration'], flags=re.I)
        if not match or (match.group(1) or match.group(2)).lower() != pou['name'].lower():
            raise ValueError('SCL header must match kind and object name: ' + pou['name'])
        sections.append(pou['declaration'].strip() + '\nBEGIN\n' +
                        pou['implementation'].strip() + '\n' + endings[pou['kind']])
    return '\n\n'.join(sections) + '\n'


def screen_interface(task, solution):
    """Screen explicit curated interfaces; this does not establish behavior."""
    if task.get('interface') is None:
        return {'status': 'not_assessed', 'reason': 'Course task has no structured interface record'}
    entry = next((p for p in solution['pous'] if p['name'].lower() == solution['entry_point'].lower()), None)
    if entry is None:
        return {'status': 'violation', 'differences': ['Entry point missing']}
    normalize = lambda value: re.sub(r'\s+|"', '', value).upper()
    declaration = re.sub(r'\(\*.*?\*\)|//[^\n]*', '', entry['declaration'], flags=re.S)
    actual = {}
    for kind, body in re.findall(r'\bVAR_(INPUT|OUTPUT|IN_OUT)\b(.*?)\bEND_VAR\b', declaration, re.I | re.S):
        direction = {'INPUT': 'input', 'OUTPUT': 'output', 'IN_OUT': 'inout'}[kind.upper()]
        for statement in body.split(';'):
            match = re.fullmatch(r'\s*((?:"[^"]+"|\w+)(?:\s*,\s*(?:"[^"]+"|\w+))*)\s*:\s*(.+?)\s*', statement, re.S)
            if match:
                datatype = normalize(match.group(2).split(':=', 1)[0])
                for name in match.group(1).split(','):
                    actual[name.strip().strip('"').lower()] = (direction, datatype)
    expected = {p['name'].lower(): (p['direction'], normalize(p['type'])) for p in task['interface']}
    differences = [name for name in sorted(actual.keys() | expected.keys()) if actual.get(name) != expected.get(name)]
    if entry['name'].lower() != task['entry_point'].lower():
        differences.append('entry_point')
    return {'status': 'violation' if differences else 'pass', 'differences': differences,
            'scope': 'Names, directions and literal type spellings; no behavioral assessment'}


def compile_solution(solution_path, output, config):
    # Import here to avoid a cycle when the shared runner dispatches to this module.
    from run import execute, read_json, runtime_directory, write_json
    output.mkdir(parents=True, exist_ok=True)
    result_path = output / 'result.json'
    result_path.unlink(missing_ok=True)
    solution = read_json(solution_path)
    try:
        source = render_solution(solution)
    except ValueError as error:
        result = {'status': 'compile_error', 'error_count': 1, 'messages': [
            {'severity': 'Error', 'text': str(error), 'category': 'SCL artifact layout'}],
            'solution_sha256': digest(solution_path)}
        write_json(result_path, result)
        return result
    source_path = output / 'candidate.scl'
    source_path.write_text(source, encoding='utf-8-sig')
    env = os.environ.copy()
    env.pop('DEEPSEEK_API_KEY', None)
    env.pop('KIMI_API_KEY', None)
    bridge = build_bridge(config)
    # TIA project paths must stay below its 143-character limit. Archive the
    # native project with the condition after running it in a short workspace.
    cache = ROOT.parent / 'log/tia-runtime'
    cache.mkdir(parents=True, exist_ok=True)
    with runtime_directory(cache) as working:
        shutil.copyfile(source_path, working / 'candidate.scl')
        request = {'mode': 'compile', 'template': str((ROOT / config['tia_template']).resolve()),
                   'project_directory': str(working / 'project'),
                   'source': str(working / 'candidate.scl')}
        write_json(output / 'request.json', request)
        process = execute([str(bridge), config['tia_api_directory'], str((output / 'request.json').resolve()),
                           str(result_path.resolve())], ROOT, env, output / 'stdout.log',
                          output / 'stderr.log', config['compiler_timeout_seconds'])
        if (working / 'project').exists():
            shutil.copytree(working / 'project', output / 'project')
    if process['status'] == 'completed' and result_path.exists():
        result = read_json(result_path)
        # Refuse a false pass if the importer silently omitted an object.
        expected = len(solution['pous']) + len(solution['duts'])
        if result['status'] == 'pass' and result.get('generated_objects') != expected:
            result['status'] = 'compile_error'
            result['error_count'] = max(1, result.get('error_count', 0))
            result['messages'].append({'severity': 'Error',
                'text': 'Generated object count does not match the supplied artifact.'})
    else:
        partial = read_json(result_path) if result_path.exists() else {}
        result = {'status': 'infrastructure_error', 'error': 'TIA did not return a completed result',
                  'last_observed_phase': partial.get('phase'), 'portal_pid': partial.get('portal_pid')}
    result.update(process=process, solution_sha256=digest(solution_path),
                  source_sha256=digest(source_path), bridge_sha256=digest(bridge))
    write_json(result_path, result)
    return result
