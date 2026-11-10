"""Execute explicit case lemmas and preserve the reviewed source composition."""
from pathlib import Path

from .__main__ import bind_fifo, digest, read, write
from .native import execute as native_execute


def execute(work, tools, manifest, plan):
    result = dict(task_id=manifest['task_id'], verdict='UNKNOWN', native_result=None, lemmas=[])
    if not plan.get('lemmas') or not plan.get('termination_argument'):
        return dict(result, reason='Nonempty native obligations and a complete termination argument are required')
    source_matches = manifest['candidate_sha256'] == plan['reviewed_source_sha256']
    binding = manifest.get('bindings', {})
    if binding.get('kind') == 'typed-fifo' and (work/'template.scl').exists() and digest(work/'template.scl') == plan['reviewed_source_sha256']:
        expected = bind_fifo((work/'template.scl').read_text(encoding='utf-8-sig'), binding['element_type'])
        source_matches = (work/'candidate.scl').read_text(encoding='utf-8') == expected
    if not source_matches:
        return dict(result, reason='The replacement source requires a new decomposition argument')
    if manifest['evaluation_prompt_sha256'] != plan['evaluation_prompt_sha256'] or digest(work/'proof.md') != plan['proof_sha256']:
        return dict(result, reason='Contract or source-composition argument changed')
    for lemma in plan['lemmas']:
        source = work/'lemmas'/lemma['file']
        if digest(source) != lemma['sha256']:
            return dict(result, verdict='ERROR', reason='Lemma input changed: '+lemma['file'])
        case = work/'native'/source.stem
        case.mkdir(parents=True, exist_ok=False)
        raw = source.read_bytes()
        (case/'candidate.scl').write_bytes(raw)
        (case/'harness.scl').write_text('', encoding='utf-8')
        (case/'input.scl').write_bytes(raw)
        (case/'proof.md').write_text('Loop-free finite Boolean/word lemma; see parent source-composition proof.\n', encoding='utf-8')
        local_plan = dict(kind='whole-program-invariant', covered_properties=['LEMMA'], native_semantics_complete=True,
                          reviewed_source_sha256=digest(source), harness_sha256=digest(case/'harness.scl'),
                          evaluation_prompt_sha256=manifest['evaluation_prompt_sha256'],
                          proof_sha256=digest(case/'proof.md'), termination_argument='Loop-free finite lemma.')
        for key in ('solver', 'max_k', 'sat_timeout_seconds'):
            if key in lemma:
                local_plan[key] = lemma[key]
        local_manifest = dict(task_id=manifest['task_id'], candidate_sha256=digest(source),
                              evaluation_prompt_sha256=manifest['evaluation_prompt_sha256'], required_properties=['LEMMA'],
                              inputs={p.name: digest(p) for p in case.iterdir() if p.is_file()})
        write(case/'manifest.json', local_manifest)
        settings = dict(tools, backend_timeout_seconds=lemma.get('timeout', 60), process_timeout_seconds=lemma.get('timeout',60)+30)
        outcome = native_execute(case, settings, local_manifest, local_plan)
        outcome['scope'] = 'lemma'
        write(case/'result.json', outcome)
        result['lemmas'].append(dict(name=source.stem, verdict=outcome['verdict'], native_result=outcome['native_result'],
                                     result_sha256=digest(case/'result.json')))
    if all(r['verdict'] == 'PROVED' for r in result['lemmas']) and set(plan['covered_properties']) == set(manifest['required_properties']):
        result.update(verdict='PROVED', native_result='all_lemmas_satisfied',
                      reason='All explicit native lemmas and the pinned complete-source composition argument passed')
    else:
        result['reason'] = 'At least one native lemma or source-composition coverage obligation is open'
    return result
