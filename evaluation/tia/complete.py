"""Complete saved TIA functional runs and refresh their existing reports."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import batch as shared
from run import ROOT, now, read_json, sha256, write_json
from tia.functional import keep_awake


def _inside_project(value):
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError('Batch result paths must remain inside the project')
    return path


def _validate(folder, manifest, bridge, credentials, qualification, archive):
    if manifest.get('platform') != 'tia-portal':
        raise ValueError('Select a TIA Portal batch')
    if manifest.get('status') not in ('completed', 'completed_with_errors', 'failed', 'interrupted'):
        raise ValueError('Stop the original batch before completing functional evaluation')
    models = ('gpt-6.1-sol', 'deepseek-v4-pro', 'kimi-k3.1-pro')
    expected = [visibility + '-' + model for visibility in ('hidden', 'visible') for model in models]
    if [job['id'] for job in manifest['jobs']] != expected:
        raise ValueError('The completion queue requires the six ordered baseline conditions')
    logs = (ROOT.parent / 'log').resolve()
    if archive == logs or not archive.is_relative_to(logs):
        raise ValueError('Keep the completion archive in a subdirectory of the workspace log folder')
    if (archive / 'batch').exists() or any((archive / job['id']).exists() for job in manifest['jobs']):
        raise FileExistsError('Choose an unused completion archive')
    if not credentials.is_file() or not credentials.stat().st_size or credentials.is_relative_to(ROOT.resolve()):
        raise ValueError('Use a nonempty private credential file outside the project')
    record = read_json(qualification)
    if record.get('status') != 'pass' or record.get('bridge_sha256') != sha256(bridge):
        raise ValueError('Qualify this exact native bridge before completion')
    if record.get('bridge_source_sha256') != sha256(ROOT / 'evaluation/tia/StandardBridge.cs'):
        raise ValueError('Qualified bridge source differs from the current native bridge')
    fingerprints = {}
    for job in manifest['jobs']:
        source, functional = _inside_project(job['source']), _inside_project(job['functional'])
        if (source.name != 'generation' or source.parent.name != 'tia-portal'
                or functional != source.with_name('functional')):
            raise ValueError('TIA completion requires separate generation and functional directories')
        generation = read_json(source / 'manifest.json')
        if generation.get('status') not in ('completed', 'failed') or generation['config'].get('platform') != 'tia':
            raise ValueError('Every condition must have a stopped TIA generation run')
        if generation['task_ids'] != job['task_ids']:
            raise ValueError('Batch and generation task selections differ')
        if len(job['task_ids']) != 50 or len(set(job['task_ids'])) != 50:
            raise ValueError('Every condition must retain all 50 distinct tasks')
        original = read_json(functional / 'manifest.json')
        fingerprint = sha256(source / 'manifest.json')
        if original['generation_manifest_sha256'] != fingerprint:
            raise ValueError('Generation manifest differs from the original functional input')
        fingerprints[job['id']] = fingerprint
    return fingerprints


def _functional_stage(folder, job, bridge, credentials, qualification, archive):
    arguments = [sys.executable, '-S', '-B', str(ROOT / 'evaluation/tia/functional.py'),
                 '--run', job['source'], '--output', job['functional'], '--allow-partial',
                 '--bridge', str(bridge), '--credentials-file', str(credentials),
                 '--qualification', str(qualification), '--resume', '--archive',
                 str(archive / job['id'] / 'functional'), '--keep-going']
    stage = shared.run_stage(folder, job, 'functional', arguments)
    output = ROOT / job['functional']
    native_manifest = output / 'manifest.json'
    if stage['status'] == 'completed' and (not native_manifest.exists()
            or read_json(native_manifest).get('status') != 'completed'):
        stage.update(status='failed', error='Native TIA functional evaluation did not complete')
    if (output / 'summary.json').exists():
        summary = read_json(output / 'summary.json')
        stage['coverage'] = {name: summary.get(name) for name in (
            'planned_tasks', 'completed_tasks', 'tests_planned', 'tests_assessed',
            'tests_passed', 'infrastructure_errors', 'harness_compile_errors')}
    return stage


def complete(batch, bridge, credentials, qualification, archive):
    folder = (ROOT / batch).resolve()
    if not folder.is_relative_to((ROOT / 'evaluation/batches').resolve()):
        raise ValueError('Select a batch inside evaluation/batches')
    bridge, credentials, qualification, archive = (
        Path(value).resolve() for value in (bridge, credentials, qualification, archive))
    manifest = read_json(folder / 'manifest.json')
    original_hash = sha256(folder / 'manifest.json')
    generations = _validate(folder, manifest, bridge, credentials, qualification, archive)
    archive.mkdir(parents=True, exist_ok=True)
    # Copy before obtaining worker.lock: its Windows byte-range lock can prevent
    # the original lock file from being copied while held by this process.
    shutil.copytree(folder, archive / 'batch')
    with shared.worker_lock(folder), keep_awake():
        if sha256(folder / 'manifest.json') != original_hash:
            raise ValueError('Batch changed while its original state was being archived')
        history = dict(started_at=now(), status='running', pid=os.getpid(),
                       archive=str(archive), previous_manifest_sha256=original_hash,
                       generation_manifests=generations, bridge_sha256=sha256(bridge),
                       qualification=str(qualification), qualification_sha256=sha256(qualification),
                       evaluator_files={name: sha256(ROOT / name) for name in (
                           'evaluation/tia/complete.py', 'evaluation/tia/functional.py',
                           'evaluation/tia/harness.py', 'evaluation/tia/functional_report.py',
                           'evaluation/tia/snapshot.py', 'evaluation/report.py')})
        manifest.setdefault('functional_completions', []).append(history)
        manifest.update(status='running', pid=os.getpid())
        manifest.pop('finished_at', None)
        manifest.pop('error', None)
        write_json(folder / 'manifest.json', manifest)
        try:
            for job in manifest['jobs']:
                if sha256(ROOT / job['source'] / 'manifest.json') != generations[job['id']]:
                    raise ValueError('Generation changed during functional completion: ' + job['id'])
                stages = job.setdefault('stages', {})
                stages['functional'] = _functional_stage(folder, job, bridge, credentials, qualification, archive)
                # Earlier report outcomes describe archived evidence. Replace
                # them with outcomes for the completed functional directory.
                for name in ('report', 'report_check'):
                    stages.pop(name, None)
                generation = read_json(ROOT / job['source'] / 'manifest.json')
                if stages['functional']['status'] == 'completed' and generation['status'] == 'completed':
                    arguments = [sys.executable, '-S', '-B', str(ROOT / 'evaluation/report.py'),
                                 '--platform', 'tia-portal', '--group', 'functional',
                                 '--agent-directory', job['source'], '--functional-directory', job['functional']]
                    stages['report'] = shared.run_stage(folder, job, 'report', arguments)
                    if stages['report']['status'] == 'completed':
                        stages['report_check'] = shared.run_stage(folder, job, 'report-check', arguments + ['--check'])
                print(job['id'], stages['functional']['status'], stages['functional'].get('coverage'), flush=True)
                write_json(folder / 'manifest.json', manifest)
                shared.summarize_batch(folder, manifest)
            failed = any(stage['status'] != 'completed' for job in manifest['jobs'] for stage in job['stages'].values())
            missing = any((job['stages']['functional'].get('coverage', {}).get('tests_assessed') or 0)
                          < 10 * len(job['task_ids']) for job in manifest['jobs'])
            manifest['status'] = 'completed_with_errors' if failed or missing else 'completed'
        except Exception as error:
            manifest.update(status='failed', error=str(error))
            raise
        finally:
            history.update(status=manifest['status'], finished_at=now())
            manifest['finished_at'] = history['finished_at']
            write_json(folder / 'manifest.json', manifest)
            shared.summarize_batch(folder, manifest)
            write_json(folder / 'status.json', dict(status=manifest['status'], pid=os.getpid(),
                       updated_at=now(), error=manifest.get('error')))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--bridge', required=True, type=Path)
    parser.add_argument('--credentials-file', required=True, type=Path)
    parser.add_argument('--qualification', required=True, type=Path)
    parser.add_argument('--archive-root', required=True, type=Path)
    args = parser.parse_args()
    complete(args.batch, args.bridge, args.credentials_file, args.qualification, args.archive_root)


if __name__ == '__main__':
    main()
