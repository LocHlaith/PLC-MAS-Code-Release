"""Build, validate, inspect and export the PLC task collections using the standard library.

Run from any directory: python path/to/datasets/tools/dataset.py build
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys
from urllib.parse import unquote, urlsplit
if __package__:
    from .specifications import attach_specs, render_spec, validate_spec
else:
    from specifications import attach_specs, render_spec, validate_spec

ROOT = Path(__file__).resolve().parents[1]
DATE = '2026-10-28'
RELEASE_DATE = '2026-11-03'
REVISION = 'be641cad8d3f8780497e0b540787b322d7b9ce53'
UPSTREAM = f'https://github.com/cangkui/AutoPLC/blob/{REVISION}/data/benchmarks'
COLLECTIONS = {
    'course_public': ('CP', 'Course Public Tasks', 'Supplied course requirements, preserved without semantic edits.'),
    'library_primitives': ('LP', 'PLC Library Primitives', 'Reusable computation, encoding, data processing and signal transformation blocks.'),
    'process_control': ('PC', 'PLC Process Coordination', 'Equipment interaction, operator commands, shared resources and plant-facing control sequences.'),
}
COMMON = '''Implement one CODESYS V3 Structured Text FUNCTION_BLOCK with the name and interface below. Do not require OSCAT, LGF, Siemens system functions, hardware addresses, network access or external files. Internal helper variables are allowed; do not add public interface parameters.

The block is invoked exactly once every 10 ms. Inputs are sampled once and outputs are observed after that invocation. State persists between calls; a fresh instance has no retained history. Numeric inputs are finite. Input arrays are read-only and array bounds are inclusive. Status literals such as 8001 mean hexadecimal 16#8001.'''


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode('utf-8'))


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def snapshot_sources():
    result = []
    for name in ['oscat', 'lgf', 'competition', 'agents4plc']:
        path = ROOT / 'sources' / 'autoplc' / f'{name}.jsonl'
        result.append(dict(id=f'autoplc_{name}', path=path.relative_to(ROOT).as_posix(),
                           url=f'{UPSTREAM}/{name}.jsonl', revision=REVISION,
                           sha256=sha(path.read_bytes()), records=len(path.read_text(encoding='utf-8').splitlines()),
                           accessed=DATE, role='Source snapshot, not an evaluation collection'))
    for path in sorted(ROOT.glob('*')):
        if path.suffix in ('.pdf', '.json') and path.is_file():
            result.append(dict(id='course_' + path.suffix[1:], path=path.name, sha256=sha(path.read_bytes()),
                               role='Supplied original', accessed=DATE))
    license_path = ROOT / 'sources/autoplc/LICENSE'
    result.append(dict(id='autoplc_license', path='sources/autoplc/LICENSE',
                       url=f'https://github.com/cangkui/AutoPLC/blob/{REVISION}/LICENSE',
                       sha256=sha(license_path.read_bytes()), accessed=DATE, role='Upstream repository license notice'))
    return result


def source_ref(name, line):
    path = ROOT / 'sources/autoplc' / f'{name}.jsonl'
    raw = path.read_bytes().splitlines()[line - 1]
    row = json.loads(raw)
    return dict(source_id=f'autoplc_{name}', source_name=row['name'], line=line,
                url=f'{UPSTREAM}/{name}.jsonl#L{line}', record_sha256=sha(raw))


def custom_record(task):
    collection = 'library_primitives' if task['id'].startswith('LP-') else 'process_control'
    interface = [dict(direction=direction, name=name, type=typ, description=desc)
                 for direction, field in [('input', 'inputs'), ('output', 'outputs')]
                 for name, typ, desc in task[field]]
    block = 'FB_' + task['id'].replace('-', '_')
    prompt = f"# {task['title']}\n\n{task['context']}\n\n## Execution contract\n\n{COMMON}\n\n## Interface\n\nFunction block: `{block}`\n\n| Direction | Name | Type | Meaning |\n| --- | --- | --- | --- |\n"
    for port in interface:
        prompt += f"| {port['direction']} | `{port['name']}` | `{port['type']}` | {port['description']} |\n"
    prompt += '\n## Requirements\n\n' + '\n'.join(f'{i}. {text}' for i, text in enumerate(task['requirements'], 1))
    prompt += '\n'
    return dict(schema_version='1.0', id=task['id'], collection=collection, title=task['title'],
                difficulty=task['difficulty'], difficulty_origin='curated_rubric', family=task['family'], tags=task['tags'],
                language='en', target='CODESYS V3 ST', artifact_type='FUNCTION_BLOCK', entry_point=block,
                interface=interface, prompt=prompt, prompt_sha256=sha(prompt.encode('utf-8')),
                source_refs=[source_ref(name, line) for name, line in task['sources']],
                curation=dict(source_type=task['source_type'], changes=task['changes'], review=task['review'],
                              review_scope='Requirements and illustrative-case inspection; no compiled implementation or formal proof.',
                              status='curated', date=RELEASE_DATE),
                acceptance_case_count=len(task['examples']), evaluation_role='evaluation_task',
                compiled=False, formally_verified=False)


def expected_records(include_errata=True):
    bank_path = next(ROOT.glob('*.json'))
    bank = read(bank_path)
    notes = read(ROOT / 'curation/course_review.json')
    reconciliation = read(ROOT / 'reports/source_reconciliation.json')['records']
    records = []
    index = 0
    for difficulty, questions in bank.items():
        for item_index, row in enumerate(questions):
            note = notes[index]
            key = f'CP-{index + 1:03}'
            assert note['id'] == key
            prompt = row['en']
            records.append(dict(schema_version='1.0', id=key, collection='course_public',
                title=prompt.splitlines()[0][2:], difficulty=difficulty, difficulty_origin='course_source',
                family=note['family'], tags=note['tags'], language='en', target='CODESYS V3 ST',
                artifact_type='as_supplied', entry_point=None, interface=None, prompt=prompt,
                prompt_sha256=sha(prompt.encode('utf-8')),
                source_refs=[dict(source_id='course_json', json_pointer=f'/{difficulty}/{item_index}/en'),
                             dict(source_id='course_pdf', pages=reconciliation[index]['pdf_pages'])],
                curation=dict(source_type='supplied', changes=['No changes to the supplied prompt. Added only external indexing and review metadata.'],
                              review=note['review'], status='preserved_with_review_notes', date=RELEASE_DATE,
                              review_scope='Source preservation and requirements inspection; unresolved source details are not silently repaired.'),
                acceptance_case_count=0, evaluation_role='evaluation_task', compiled=False, formally_verified=False))
            index += 1
    tasks = runpy.run_path(str(ROOT / 'curation/custom_tasks.py'))['TASKS']
    records += [custom_record(task) for task in tasks]
    specs = runpy.run_path(str(ROOT / 'curation/formal_specs.py'))['SPECS']
    if include_errata:
        specs = runpy.run_path(str(ROOT / 'curation/formal_errata.py'))['apply_errata'](specs)
    reviews = runpy.run_path(str(ROOT / 'curation/interpretations.py'))['REVIEWS']
    additional = runpy.run_path(str(ROOT / 'curation/additional_cases.py'))
    cases = (additional['with_numeric_errata'](additional['CASES'])
             if include_errata else additional['CASES'])
    if set(specs) != {r['id'] for r in records}:
        raise ValueError('Specification IDs must match all task IDs exactly')
    if set(reviews) != set(specs):
        raise ValueError('Interpretation IDs must match all task IDs exactly')
    attach_specs(records, specs, tasks, (ROOT / 'FORMAL_SPECIFICATIONS.md').read_text(encoding='utf-8'), reviews)
    for row in records:
        row['formal_specification']['test_cases'] += [additional['manual_case'](case)
                                                     for case in cases[row['id']]]
        row['acceptance_case_count'] = 10
        row['evaluation_prompt'] = row['prompt'].rstrip()+'\n\n'+render_spec(row)
        row['evaluation_prompt_sha256'] = sha(row['evaluation_prompt'].encode('utf-8'))
    return records


def generated_views(records):
    outputs = {}
    inventory = ['# Task inventory', '', 'Question links contain generation inputs. Evaluator packages contain the corresponding LTL, interpretation notes and private tests.', '', '| ID | Collection | Difficulty | Family | Title |', '| --- | --- | --- | --- | --- |']
    reviews = ['# Curation and requirements review', '',
               'This evaluator-only review records the preferred interpretation, competing reading and engineering basis for each question. Residual design choices are identified where the supplied text does not determine them.', '']
    coverage = {}
    for collection, (prefix, name, description) in COLLECTIONS.items():
        subset = [row for row in records if row['collection'] == collection]
        outputs[f'{collection}/tasks.json'] = dump(subset)
        outputs[f'{collection}/tasks.jsonl'] = ''.join(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n' for row in subset)
        outputs[f'{collection}/agent.jsonl'] = ''.join(json.dumps(
            {key: row[key] for key in ('id', 'prompt', 'prompt_sha256')},
            ensure_ascii=False, separators=(',', ':')) + '\n' for row in subset)
        counts = Counter(row['difficulty'] for row in subset)
        coverage[collection] = dict(count=len(subset), difficulty=dict(sorted(counts.items())),
                                   families=dict(sorted(Counter(r['family'] for r in subset).items())),
                                   tags=dict(sorted(Counter(t for r in subset for t in r['tags']).items())))
        lines = [f'# {name}', '', description, '',
                 f"{len(subset)} tasks: {counts['easy']} easy, {counts['medium']} medium, {counts['hard']} hard.", '',
                 'Give the agent tasks/<ID>.md or the prompt field in agent.jsonl, together with the [execution profile](../EXECUTION_CONTRACT.md). The tasks.json and tasks.jsonl archives, evaluation/ packages and [LTL semantics](../FORMAL_SPECIFICATIONS.md) are evaluator-only.', '',
                 '| ID | Difficulty | Task |', '| --- | --- | --- |']
        for row in subset:
            path = f"{collection}/tasks/{row['id']}.md"
            outputs[path] = row['prompt']
            package = f"{collection}/evaluation/{row['id']}.md"
            outputs[package] = row['evaluation_prompt']
            lines.append(f"| {row['id']} | {row['difficulty']} | [{row['title']}](tasks/{row['id']}.md) |")
            inventory.append(f"| [{row['id']}]({path}) | {collection} | {row['difficulty']} | {row['family']} | {row['title']} |")
            reviews += [f"## {row['id']}: {row['title']}", '', row['curation']['review'], '',
                        'Changes: ' + ' '.join(row['curation']['changes']), '']
            reviews += [f"Evaluation conventions and formal properties: [task package](../{package}).", '']
            for field, label in [('cue', 'Question basis'), ('preferred', 'Preferred interpretation'),
                                 ('alternative', 'Competing reading'), ('basis', 'Engineering reason'),
                                 ('residual', 'Remaining convention')]:
                reviews += [label + ': ' + row['formal_specification']['interpretation'][field], '']
            for ref in row['source_refs']:
                if 'url' in ref:
                    reviews.append(f"Source: [{ref['source_id']} / {ref['source_name']} / line {ref['line']}]({ref['url']}).")
                else:
                    reviews.append(f"Source: `{ref['source_id']}`; locator: `{ref.get('json_pointer', ref.get('pages'))}`.")
            reviews.append('')
        outputs[f'{collection}/README.md'] = '\n'.join(lines) + '\n'
    outputs['inventory.md'] = '\n'.join(inventory) + '\n'
    outputs['reports/curation_review.md'] = '\n'.join(reviews).rstrip() + '\n'
    outputs['reports/coverage.json'] = dump(coverage)
    return outputs


def build():
    records = expected_records()
    for path, content in generated_views(records).items():
        write(ROOT / path, content)
    write(ROOT / 'sources/manifest.json', dump(dict(snapshot_date=DATE, sources=snapshot_sources())))
    print(f'Built {len(records)} tasks in {len(COLLECTIONS)} collections.')


def schema_check(value, schema, path='$'):
    """Enforce the JSON Schema keywords used by schema/task.schema.json."""
    errors = []
    types = {'object': dict, 'array': list, 'string': str, 'boolean': bool, 'null': type(None), 'integer': int}
    expected = schema.get('type')
    if expected:
        kinds = [expected] if isinstance(expected, str) else expected
        if not any(type(value) is types[kind] for kind in kinds):
            return [f'{path}: invalid type']
    if 'const' in schema and value != schema['const']:
        errors.append(f'{path}: const mismatch')
    if 'enum' in schema and value not in schema['enum']:
        errors.append(f'{path}: invalid enum value')
    if isinstance(value, dict):
        errors += [f'{path}: missing {key}' for key in schema.get('required', []) if key not in value]
        props = schema.get('properties', {})
        if schema.get('additionalProperties') is False:
            errors += [f'{path}: unknown property {key}' for key in value if key not in props]
        for key, item in value.items():
            if key in props:
                errors += schema_check(item, props[key], f'{path}.{key}')
    if isinstance(value, list):
        if len(value) < schema.get('minItems', 0):
            errors.append(f'{path}: too few items')
        if 'items' in schema:
            for i, item in enumerate(value):
                errors += schema_check(item, schema['items'], f'{path}[{i}]')
    if isinstance(value, str):
        if len(value) < schema.get('minLength', 0):
            errors.append(f'{path}: too short')
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            errors.append(f'{path}: pattern mismatch')
    if type(value) is int and value < schema.get('minimum', value):
        errors.append(f'{path}: below minimum')
    return errors


def validate():
    errors = []
    expected = expected_records()
    schema = read(ROOT / 'schema/task.schema.json')
    records = []
    custom = runpy.run_path(str(ROOT / 'curation/custom_tasks.py'))['TASKS']
    requirement_counts = {t['id']: len(t['requirements']) for t in custom}
    for collection in COLLECTIONS:
        records += read(ROOT / collection / 'tasks.json')
    for path, content in generated_views(expected).items():
        actual = ROOT / path
        if not actual.exists() or actual.read_bytes() != content.encode('utf-8'):
            errors.append(f'Stale or missing generated view: {path}')
    ids = [row['id'] for row in records]
    if len(ids) != len(set(ids)):
        errors.append('Duplicate task IDs')
    if Counter(r['collection'] for r in records) != {'course_public': 20, 'library_primitives': 15, 'process_control': 15}:
        errors.append('Unexpected collection sizes')
    hashes = [r['prompt_sha256'] for r in records]
    if len(hashes) != len(set(hashes)):
        errors.append('Duplicate prompts')
    manifest = read(ROOT / 'sources/manifest.json')['sources']
    if manifest != snapshot_sources():
        errors.append('Source manifest does not match local snapshots')
    source_ids = {x['id'] for x in manifest}
    for row in records:
        errors += schema_check(row, schema, row['id'])
        errors += validate_spec(row, requirement_counts.get(row['id']))
        if row['acceptance_case_count'] != len(row.get('formal_specification', {}).get('test_cases', [])):
            errors.append(f"Test count mismatch: {row['id']}")
        if re.search(r'[\u4e00-\u9fff]', row['prompt']):
            errors.append(f"Non-English prompt: {row['id']}")
        if row['prompt_sha256'] != sha(row['prompt'].encode('utf-8')):
            errors.append(f"Prompt hash mismatch: {row['id']}")
        for ref in row['source_refs']:
            if ref['source_id'] not in source_ids:
                errors.append(f"Unknown source: {row['id']}")
            if 'line' in ref:
                name = ref['source_id'].removeprefix('autoplc_')
                if ref != source_ref(name, ref['line']):
                    errors.append(f"Source locator/hash mismatch: {row['id']}")
        if row['interface']:
            names = [port['name'].casefold() for port in row['interface']]
            if len(names) != len(set(names)):
                errors.append(f"Duplicate interface identifier: {row['id']}")
            for port in row['interface']:
                if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', port['name']):
                    errors.append(f"Invalid identifier: {row['id']}/{port['name']}")
    # Similarity is a review aid, not a claim of semantic independence.
    def content_tokens(row):
        text = row['prompt'].replace(COMMON, '')
        return set(re.findall(r'[a-z][a-z0-9_]+', text.casefold()))
    similarities = []
    tokens = [content_tokens(r) for r in records]
    for i, left in enumerate(records):
        for j in range(i + 1, len(records)):
            right = records[j]
            if left['collection'] == right['collection'] == 'course_public':
                continue
            score = len(tokens[i] & tokens[j]) / len(tokens[i] | tokens[j])
            similarities.append(dict(left=left['id'], right=right['id'], token_jaccard=round(score, 4)))
    top = sorted(similarities, key=lambda r: -r['token_jaccard'])[:15]
    source_report = read(ROOT / 'reports/source_reconciliation.json')
    if len(source_report['records']) != 20 or not all(x['character_inventory_equal'] for x in source_report['records']):
        errors.append('Public source reconciliation needs review')
    # Confirm originals still match the independently captured pre-conversion fingerprints.
    for source in source_report['sources']:
        if sha((ROOT / source['path']).read_bytes()) != source['sha256']:
            errors.append(f"Supplied original changed: {source['path']}")
    for document in sorted(ROOT.rglob('*.md')):
        for target in re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)', document.read_text(encoding='utf-8')):
            parsed = urlsplit(target)
            if parsed.scheme or not parsed.path:
                continue
            if not (document.parent / unquote(parsed.path)).resolve().exists():
                errors.append(f'Broken local link in {document.relative_to(ROOT)}: {target}')
    report = dict(status='pass' if not errors else 'fail', task_count=len(records), custom_task_count=30,
                  checks=['schema fields', 'stable unique IDs', 'source fingerprints and locators', 'public prompt preservation',
                          'generated-view byte equality', 'English prompt content', 'interface identifier uniqueness',
                          'exact prompt uniqueness', 'PDF character-inventory reconciliation', 'local Markdown link targets',
                          'per-task LTL syntax and predicate dictionaries', 'curated numbered-requirement references',
                          'manual test procedures and counts', 'evaluation prompt hashes',
                          'public export allowlist and private-context separation', 'per-task interpretation records'],
                  specification_count=len(records),
                  property_count=sum(len(r.get('formal_specification', {}).get('properties', [])) for r in records),
                  test_case_count=sum(r['acceptance_case_count'] for r in records),
                  errors=errors, most_similar_pairs=top,
                  limits=['No compilation, execution or formal verification was performed.',
                          'Lexical uniqueness does not establish semantic independence or absence of pretraining exposure.',
                          'Manual test cases are designs and have not been executed against ST.',
                          'LTL syntax and coverage checks do not prove predicate correctness, satisfiability or controller correctness.'])
    write(ROOT / 'reports/validation.json', dump(report))
    print(json.dumps(dict(status=report['status'], tasks=len(records), errors=errors), indent=2))
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build', 'validate', 'show'])
    parser.add_argument('id', nargs='?')
    parser.add_argument('--evaluator', action='store_true', help='Show the private specification and test package')
    args = parser.parse_args()
    if args.command == 'build':
        build()
        return 0
    if args.command == 'validate':
        return validate()
    for row in expected_records():
        if row['id'] == args.id:
            print(row['evaluation_prompt'] if args.evaluator else row['prompt'])
            return 0
    parser.error('show requires an existing task ID, such as LP-008')


if __name__ == '__main__':
    sys.exit(main())
