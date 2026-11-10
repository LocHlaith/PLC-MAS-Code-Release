"""Run six TIA compiler-context conditions using the existing queue engine."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import shutil
import sys

TIA = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('_compile_v1_tia_runner', TIA / 'runner.py')
runner = sys.modules.get(spec.name)
if runner is None:
    runner = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = runner
    spec.loader.exec_module(runner)
ROOT, AGENT_ID = runner.ROOT, runner.AGENT_ID
shared = runner.load_parent('experiment')
_shared_summarize = shared.summarize
_shared_verify_inputs = shared.verify_inputs
native = runner.baseline
read_json, write_json, sha256 = native.read_json, native.write_json, native.sha256
MODELS = shared.MODELS


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def prepare(batch_id, qualification_root, bridge, credentials_file):
    import re
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*[A-Za-z0-9]', batch_id):
        raise ValueError('Use a descriptive alphanumeric batch ID')
    folder = ROOT / 'evaluation/batches' / batch_id
    if folder.exists():
        raise FileExistsError('Choose an unused batch ID')
    bridge, credentials_file = Path(bridge).resolve(), Path(credentials_file).resolve()
    if not credentials_file.is_file() or not credentials_file.stat().st_size:
        raise ValueError('A private runtime credential file is required')
    if credentials_file.is_relative_to(ROOT.resolve()):
        raise ValueError('Keep runtime credentials outside the publishable project')
    qualifications = {}
    for name in ('compiler', 'functional', 'dialect'):
        path = ROOT / qualification_root / name / 'qualification.json'
        record = read_json(path)
        if record['status'] != 'pass':
            raise ValueError('Native TIA qualification failed: ' + name)
        qualifications[name] = dict(path=relative(path), sha256=sha256(path))
        if name != 'functional':
            qualifications[name]['template_sha256'] = record['template_sha256']
        elif (record['bridge_sha256'] != sha256(bridge) or
              record['bridge_source_sha256'] != sha256(ROOT / 'evaluation/tia/StandardBridge.cs')):
            raise ValueError('Functional qualification does not match the native TIA bridge')
    files = runner.agent_files()
    for pattern in ('evaluation/*.py', 'evaluation/tia/*.py', 'evaluation/tia/*.cs', 'datasets/curation/*.py'):
        files.update({relative(path): sha256(path) for path in ROOT.glob(pattern)})
    jobs = []
    for visible in (False, True):
        visibility = 'visible' if visible else 'hidden'
        for model in MODELS:
            original = TIA / 'configs' / (model + '.json')
            config = read_json(original)
            config.update(formal_specification_visible=visible, agent_files=runner.agent_files())
            config['results_directory'] = ('evaluation/results/' + AGENT_ID + '/' + model +
                                           '/reasoning-' + config['reasoning_effort'] +
                                           '/formal-specification-' + visibility)
            runner.check_config(config)
            template_hash = sha256(ROOT / config['tia_template'])
            if any(item.get('template_sha256', template_hash) != template_hash for item in qualifications.values()):
                raise ValueError('The selected TIA template differs from its qualification')
            source = ROOT / config['results_directory'] / 'tia-portal/generation'
            functional = source.with_name('functional')
            if source.exists() or functional.exists():
                raise FileExistsError('TIA result directory exists: ' + str(source))
            ids = [task['id'] for collection in config['collections']
                   for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')]
            if len(ids) != 50 or len(set(ids)) != 50:
                raise ValueError('Expected 50 distinct tasks per condition')
            config_path = folder / 'configs' / (visibility + '-' + model + '.json')
            jobs.append(dict(id=visibility + '-' + model, model=model, task_ids=ids,
                             formal_specification_visible=visible, config=relative(config_path),
                             source=relative(source), functional=relative(functional), settings=config, stages={}))
            names = [native.provider_config(config), 'evaluation/solution.schema.json',
                     'datasets/EXECUTION_CONTRACT.md', 'datasets/FORMAL_SPECIFICATIONS.md']
            names += ['datasets/' + collection + '/tasks.json' for collection in config['collections']]
            names += [relative(p) for p in (ROOT / config['tia_template']).parent.rglob('*') if p.is_file()]
            if config.get('authentication') != 'chatgpt':
                names.append(native.model_catalog(config))
            files.update({name: sha256(ROOT / name) for name in names})
    folder.mkdir(parents=True)
    for job in jobs:
        write_json(ROOT / job['config'], job.pop('settings'))
        files[job['config']] = sha256(ROOT / job['config'])
    snapshots = []
    for name, digest in sorted(files.items()):
        target = folder / 'inputs' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        if sha256(target) != digest:
            raise ValueError('Input changed during snapshot: ' + name)
        snapshots.append(dict(original=name, sha256=digest, snapshot=relative(target)))
    manifest = dict(batch_id=batch_id, agent=AGENT_ID, platform='tia-portal', status='prepared',
                    prepared_at=native.now(), jobs=jobs, qualifications=qualifications,
                    files=files, snapshots=snapshots, test_cases_visible=False,
                    functional_contract_profile='current', generation_entrypoint=relative(TIA / 'runner.py'),
                    runtime=dict(bridge=str(bridge), bridge_sha256=sha256(bridge),
                                 credentials_file=str(credentials_file)),
                    first_attempt_policy='One model call and the first submitted artifact; no pre-compilation repair',
                    specification_note='Current contracts include E001/E002 for CP-008 and CP-009. Compare against TIA baseline inputs with matching hashes.')
    write_json(folder / 'manifest.json', manifest)
    summarize(folder, manifest)
    return folder


def verify_inputs(manifest):
    _shared_verify_inputs(manifest)
    if sha256(manifest['runtime']['bridge']) != manifest['runtime']['bridge_sha256']:
        raise ValueError('The qualified runtime bridge changed')


def summarize(folder, manifest):
    # Keep the registered metric definitions and table format from the shared
    # queue. Only the platform title and method description differ.
    _shared_summarize(folder, manifest)
    report = folder / 'report.md'
    text = report.read_text(encoding='utf-8')
    text = text.replace('# CODESYS compiler-context experiment', '# TIA Portal compiler-context experiment', 1)
    text = text.replace('The method was developed using baseline diagnostic categories; '
                        'the comparison is an in-sample optimization experiment.',
                        'This comparison measures public TIA dialect guidance on the same task suite. '
                        'Improvement requires matched baseline evidence.')
    if manifest.get('transport_transitions'):
        from layout import artifact_dir
        timings = []
        for job in manifest['jobs']:
            if not job['model'].startswith('gpt'):
                continue
            segments = {}
            for path in sorted((ROOT / job['source']).glob('*/result.json')):
                record = read_json(path)
                for attempt in record['attempts']:
                    transport = 'https' if (artifact_dir(path.parent, attempt) / 'transport.json').exists() else 'default'
                    row = segments.setdefault(transport, dict(condition=job['id'], transport=transport,
                        attempts=0, generation_seconds=0.0, compilation_seconds=0.0))
                    row['attempts'] += 1
                    row['generation_seconds'] += attempt['generation'].get('process', {}).get('elapsed_seconds', 0)
                    row['compilation_seconds'] += attempt.get('compile', {}).get('process', {}).get('elapsed_seconds', 0)
            timings.extend(segments.values())
        summary = read_json(folder / 'summary.json')
        summary['transport_timing'] = timings
        write_json(folder / 'summary.json', summary)
        text += ('\n## Transport timing\n\n'
                 'An authorized GPT transport change is recorded in '
                 '[transport-transition.json](transport-transition.json). '
                 'Original manifests and input snapshots are retained. '
                 'Generation time includes connection retries. Compare latency within each transport segment.\n\n'
                 '| Condition | Transport | Calls | Generation seconds | Compilation seconds |\n'
                 '| --- | --- | ---: | ---: | ---: |\n')
        for row in timings:
            text += (f"| {row['condition']} | {row['transport']} | {row['attempts']} | "
                     f"{row['generation_seconds']:.3f} | {row['compilation_seconds']:.3f} |\n")
    report.write_text(text, encoding='utf-8')


def functional_phase(folder, manifest):
    for job in manifest['jobs']:
        try:
            verify_inputs(manifest)
            source = ROOT / job['source'] / 'manifest.json'
            if not source.exists():
                job['stages']['functional'] = dict(status='skipped', reason='No generation manifest')
            else:
                arguments = [sys.executable, '-B', str(ROOT / 'evaluation/tia/functional.py'),
                             '--run', job['source'], '--output', job['functional'], '--allow-partial', '--keep-going',
                             '--contract-profile', manifest['functional_contract_profile'],
                             '--bridge', manifest['runtime']['bridge'],
                             '--credentials-file', manifest['runtime']['credentials_file'],
                             '--qualification', manifest['qualifications']['functional']['path']]
                stage = shared.run_stage(folder, job, 'functional', arguments, 50 * 600 + 600)
                output_manifest = ROOT / job['functional'] / 'manifest.json'
                if stage['status'] == 'completed' and (not output_manifest.exists() or read_json(output_manifest)['status'] != 'completed'):
                    stage.update(status='failed', error='Native TIA execution did not complete')
                job['stages']['functional'] = stage
                if read_json(source)['status'] == 'completed' and stage['status'] == 'completed':
                    arguments = [sys.executable, '-B', str(ROOT / 'evaluation/report.py'), '--platform', 'tia-portal',
                                 '--agent-directory', job['source'], '--functional-directory', job['functional']]
                    job['stages']['report'] = shared.run_stage(folder, job, 'report', arguments, 300)
                    if job['stages']['report']['status'] == 'completed':
                        job['stages']['report_check'] = shared.run_stage(folder, job, 'report-check', arguments + ['--check'], 300)
        except Exception as error:
            job['stages']['functional_error'] = dict(status='failed', error=str(error))
        write_json(folder / 'manifest.json', manifest)
        summarize(folder, manifest)


@contextmanager
def tia_dispatch():
    original_stage = shared.run_stage

    def isolated_stage(folder, job, kind, arguments, timeout):
        arguments = [arguments[0], '-S', *arguments[1:]]
        if kind == 'generation' and job.get('resume_generation'):
            arguments.append('--resume')
        return original_stage(folder, job, kind, arguments, timeout)

    replacements = dict(AGENT=TIA, ROOT=ROOT, functional_phase=functional_phase, summarize=summarize,
                        verify_inputs=verify_inputs, run_stage=isolated_stage)
    previous = {key: getattr(shared, key) for key in replacements}
    try:
        for key, value in replacements.items():
            setattr(shared, key, value)
        yield
    finally:
        for key, value in previous.items():
            setattr(shared, key, value)


def run_batch(folder):
    qualification = runner.load_module('_compile_v1_tia_qualification', TIA / 'qualify.py')
    qualification.assert_tia_idle(ROOT, exclude=ROOT / folder)
    from tia.functional import keep_awake
    with tia_dispatch(), keep_awake():
        shared.run_batch(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare', action='store_true')
    action.add_argument('--batch', type=Path)
    action.add_argument('--check-idle', action='store_true')
    parser.add_argument('--batch-id', default=AGENT_ID + '-tia-specification-visibility')
    parser.add_argument('--qualification-root', default='evaluation/qualification/' + AGENT_ID + '/tia-portal')
    parser.add_argument('--bridge', type=Path)
    parser.add_argument('--credentials-file', type=Path)
    args = parser.parse_args()
    if args.check_idle:
        qualification = runner.load_module('_compile_v1_tia_qualification', TIA / 'qualify.py')
        qualification.assert_tia_idle(ROOT)
        print('TIA native resources are available')
    elif args.prepare:
        if not args.bridge or not args.credentials_file:
            parser.error('TIA preparation requires --bridge and --credentials-file')
        print(relative(prepare(args.batch_id, args.qualification_root, args.bridge, args.credentials_file)))
    else:
        run_batch(args.batch)


if __name__ == '__main__':
    main()
