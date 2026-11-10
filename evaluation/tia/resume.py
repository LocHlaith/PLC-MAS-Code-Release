"""Archive a functional run and retain assessed evidence without changing bytes."""
from __future__ import annotations

from pathlib import Path
import re
import shutil

from layout import artifact_dir
from run import read_json, sha256


def contained_file(folder, path):
    path = Path(path).resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise ValueError('Functional provenance file is missing or outside its run')
    return path


def snapshot(folder, root, entry):
    relative = Path(entry['snapshot'])
    if relative.anchor:
        raise ValueError('Functional provenance must use repository-relative paths')
    path = contained_file(folder, root / relative)
    if sha256(path) != entry['sha256']:
        raise ValueError('Functional provenance snapshot changed')
    return path


def versioned_copy(source, output, root, digest, name, *, qualification=False):
    relative = ('qualifications' if qualification else 'sources/versions')
    target = output / relative / digest[:12] / Path(name).name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if sha256(target) != digest:
            raise ValueError('Functional snapshot hash-prefix collision')
    else:
        shutil.copyfile(source, target)
    if sha256(target) != digest:
        raise ValueError('Functional snapshot changed during copying')
    return dict(snapshot=target.relative_to(root).as_posix(), sha256=digest)


def retain(root, output, archive, source, generation, records, ids, profile, bridge_hash):
    """Validate both absolute paths before the single directory rename."""
    root, output, archive = Path(root).resolve(), Path(output).resolve(), Path(archive).resolve()
    if any(not isinstance(task_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', task_id) for task_id in ids):
        raise ValueError('Task IDs must remain safe directory names')
    results, logs = root / 'evaluation/results', root.parent / 'log'
    if (output == results or not output.is_relative_to(results) or output.name != 'functional'
            or not output.is_dir()):
        raise ValueError('Resume requires an existing normal functional directory under evaluation/results')
    if archive == logs or not archive.is_relative_to(logs) or archive.exists():
        raise ValueError('Use an unused archive directory below the workspace log directory')
    previous = read_json(output / 'manifest.json')
    if previous.get('status') in ('running', 'prepared'):
        raise ValueError('Do not resume an active functional run')
    if (previous.get('generation_manifest_sha256') != sha256(source / 'manifest.json')
            or previous.get('task_ids') != ids or previous.get('config') != generation['config']
            or previous.get('contract_profile', 'current') != profile
            or previous.get('bridge_sha256') != bridge_hash):
        raise ValueError('Resume requires the original generation, task list, contract and bridge')
    # This is read-only and checks old requests, plans and native snapshots as
    # well as source hashes before any directory is renamed.
    from tia.functional_report import audit
    audit(output)
    retained, source_files, qualification_files, previous_statuses = {}, {}, {}, {}
    bridge_name = 'evaluation/tia/StandardBridge.cs'
    for task_id in ids:
        path = output / task_id / 'result.json'
        if not path.exists():
            continue
        result = read_json(path)
        previous_statuses[task_id] = result['status']
        if result['status'] not in ('completed', 'no_compiled_candidate'):
            continue
        expected_ids = [case['id'] for case in records[task_id]['tests']]
        if [case['id'] for case in result['cases']] != expected_ids:
            raise ValueError('Retained case IDs differ from the generation record: ' + task_id)
        attempts = [a for a in records[task_id]['attempts'] if a.get('compile', {}).get('status') == 'pass']
        if result['status'] == 'completed':
            if not attempts or any(c['status'] not in ('pass', 'fail') for c in result['cases']):
                raise ValueError('Completed functional evidence is not fully assessed: ' + task_id)
            candidate = artifact_dir(source / task_id, attempts[-1]) / 'solution.json'
            if (sha256(candidate) != attempts[-1]['compile']['solution_sha256']
                    or result.get('solution_sha256') != sha256(candidate)):
                raise ValueError('Retained candidate changed: ' + task_id)
        elif attempts or any(c['status'] != 'not_assessed' for c in result['cases']):
            raise ValueError('No-candidate evidence differs from the generation record: ' + task_id)
        source_files[task_id] = {}
        if 'task_sources' in previous:
            for name, entry in previous['task_sources'][task_id].items():
                old = snapshot(output, root, entry)
                source_files[task_id][name] = (old.relative_to(output), entry['sha256'])
            qualification_entry = previous['task_qualifications'][task_id]
            old_qualification = snapshot(output, root, qualification_entry)
            qualification_hash = qualification_entry['sha256']
        else:
            for name, digest in previous['files'].items():
                old = contained_file(output, output / 'sources' / name)
                if sha256(old) != digest:
                    raise ValueError('Original evaluator source changed: ' + name)
                source_files[task_id][name] = (old.relative_to(output), digest)
            old_qualification = contained_file(output, output / 'qualification.json')
            qualification_hash = previous['qualification_sha256']
            if sha256(old_qualification) != qualification_hash:
                raise ValueError('Original qualification changed')
        qualification = read_json(old_qualification)
        if (qualification.get('status') != 'pass' or qualification.get('bridge_sha256') != bridge_hash
                or bridge_name not in source_files[task_id]
                or qualification.get('bridge_source_sha256') != source_files[task_id][bridge_name][1]):
            raise ValueError('Retained task uses an unqualified bridge: ' + task_id)
        qualification_files[task_id] = (old_qualification.relative_to(output), qualification_hash)
        retained[task_id] = result
    previous_hash = sha256(output / 'manifest.json')
    archive.parent.mkdir(parents=True, exist_ok=True)
    output.rename(archive)
    output.mkdir()
    sources, qualifications, retained_hashes = {}, {}, {}
    for task_id in retained:
        shutil.copytree(archive / task_id, output / task_id)
        if sha256(output / task_id / 'result.json') != sha256(archive / task_id / 'result.json'):
            raise ValueError('Retained result changed during copying')
        retained_hashes[task_id] = sha256(output / task_id / 'result.json')
        sources[task_id] = {
            name: versioned_copy(archive / relative, output, root, digest, name)
            for name, (relative, digest) in source_files[task_id].items()
        }
        relative, digest = qualification_files[task_id]
        qualifications[task_id] = versioned_copy(archive / relative, output, root, digest,
                                                'qualification.json', qualification=True)
    rank = lambda task_id: (0 if task_id not in previous_statuses else
                            2 if previous_statuses[task_id] == 'infrastructure_error' else 1)
    pending = sorted((task_id for task_id in ids if task_id not in retained), key=rank)
    return dict(results=retained, pending_task_ids=pending, task_sources=sources, task_qualifications=qualifications,
                retained_result_hashes=retained_hashes, previous_manifest_sha256=previous_hash,
                archive=str(archive), started_at=previous.get('started_at'))
