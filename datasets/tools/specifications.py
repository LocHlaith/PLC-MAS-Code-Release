"""Specification rendering and structural checks (no ST model checking)."""
import hashlib
import re


def render_spec(row):
    spec = row['formal_specification']
    lines = ['## Interpretation', '', 'Evaluator-only material. Use the separate question as generation input.', '']
    for field, label in [('cue', 'Question basis'), ('preferred', 'Preferred interpretation'),
                         ('alternative', 'Competing reading'), ('basis', 'Engineering reason'),
                         ('residual', 'Remaining convention')]:
        lines += [label + ': ' + spec['interpretation'][field], '']
    lines += ['## Formal specification', '',
             'Read the shared [trace semantics](../../FORMAL_SPECIFICATIONS.md) together with this specification. '
             'Inputs and post-invocation outputs belong to the same trace record. '
             'The definitions below fix the meaning of every atomic proposition.', '',
             'Shared semantics SHA-256: `'+spec['semantics_sha256']+'`.', '',
             '### Conventions and observers', '', spec['conventions'], '',
             '### LTL contract', '', '```text', spec['contract'], '```', '',
             'The shared history axioms also apply. Each numbered property is part of the conjunction above.', '']
    for p in spec['properties']:
        lines += [f"**{p['id']}: {p['name']}**", '',
                  f"LTL: `{p['formula']}`. Requirement coverage: {p['covers']}.", '',
                  f"Predicate `{p['predicate']}`: {p['definition']}", '']
    lines += ['## Manual test cases', '',
              'Use the shared test conventions and compare outputs after each invocation.', '']
    for t in spec['test_cases']:
        lines += [f"**{t['id']}**", '', 'Procedure: '+t['procedure'], '', 'Expected: '+t['expected'], '']
    return '\n'.join(lines).rstrip()+'\n'


def attach_specs(records, specs, custom_tasks, semantics_text, reviews):
    examples = {t['id']: t['examples'] for t in custom_tasks}
    for row in records:
        key = row['id']
        spec = specs[key]
        spec['interpretation'] = reviews[key]
        spec['semantics_sha256'] = hashlib.sha256(semantics_text.encode()).hexdigest()
        for case in examples.get(key, []):
            spec['test_cases'].append(dict(id=f"T{len(spec['test_cases'])+1:02}",
                procedure='Execute this evaluator-only input sequence from a fresh instance: '+case,
                expected=case))
        spec['contract'] = ' & '.join(p['formula'] for p in spec['properties'])
        row['formal_specification'] = spec
        row['schema_version'] = '2.0'
        row['acceptance_case_count'] = len(spec['test_cases'])
        row['evaluation_prompt'] = row['prompt'].rstrip()+'\n\n'+render_spec(row)
        row['evaluation_prompt_sha256'] = hashlib.sha256(row['evaluation_prompt'].encode()).hexdigest()
        row['curation']['changes'].append('Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.')
        if key.startswith(('LP-', 'PC-')):
            row['curation']['changes'].append('Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.')
        row['curation']['review_scope'] = 'Model-assisted inspection of question, competing interpretations, predicate contract and test design; no independent human approval or formal proof is recorded.'


def parse_ltl(formula, atoms):
    """Parse Boolean/LTL expressions; reject unknown atoms and trailing text."""
    tokens = re.findall(r'<->|->|[()!&|]|[A-Za-z_][A-Za-z_0-9]*', formula)
    if ''.join(tokens) != re.sub(r'\s+', '', formula):
        raise ValueError('invalid LTL characters')
    pos = 0

    def expression(min_prec=0):
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError('missing operand')
        token = tokens[pos]
        pos += 1
        if token in {'G', 'F', 'X', '!'}:
            expression(6)
        elif token == '(':
            expression()
            if pos >= len(tokens) or tokens[pos] != ')':
                raise ValueError('missing closing parenthesis')
            pos += 1
        elif token not in atoms | {'true', 'false'}:
            raise ValueError('unknown atom or unexpected token: '+token)
        precedence = {'<->': 1, '->': 2, '|': 3, '&': 4, 'U': 5, 'R': 5}
        while pos < len(tokens) and tokens[pos] in precedence and precedence[tokens[pos]] >= min_prec:
            op = tokens[pos]
            pos += 1
            expression(precedence[op] + (0 if op == '->' else 1))

    expression()
    if pos != len(tokens):
        raise ValueError('trailing LTL tokens')


def validate_spec(row, requirement_count=None):
    errors = []
    key = row['id']
    spec = row.get('formal_specification', {})
    props = spec.get('properties', [])
    tests = spec.get('test_cases', [])
    if not all(spec.get('interpretation', {}).get(k) for k in ('cue', 'preferred', 'alternative', 'basis', 'residual')):
        errors.append(f'{key}: missing interpretation rationale')
    if any(marker in row.get('prompt', '') for marker in
           ('## Formal specification', '## Manual test cases', '## Illustrative acceptance cases', '## Interpretation')):
        errors.append(f'{key}: private material in generation prompt')
    atoms = {p.get('predicate', '') for p in props}
    if not spec.get('conventions') or len(props) < 3 or len(tests) != 10:
        errors.append(f'{key}: missing specification, conventions, properties or test cases')
    if len(atoms) != len(props) or len({p.get('id') for p in props}) != len(props):
        errors.append(f'{key}: duplicate proposition or property ID')
    for p in props:
        if not all(p.get(field) for field in ['id','name','formula','predicate','definition','covers']):
            errors.append(f'{key}: incomplete property')
        try:
            parse_ltl(p.get('formula', ''), atoms)
        except ValueError as e:
            errors.append(f'{key}/{p.get("id")}: {e}')
    try:
        parse_ltl(spec.get('contract',''), atoms)
    except ValueError as e:
        errors.append(f'{key}/contract: {e}')
    if spec.get('contract') != ' & '.join(p.get('formula','') for p in props):
        errors.append(f'{key}: contract omits or changes properties')
    if requirement_count:
        covered = {int(n) for p in props for n in re.findall(r'\bR(\d+)\b', p.get('covers',''))}
        missing = set(range(1,requirement_count+1))-covered
        if missing:
            errors.append(f'{key}: unmapped numbered requirements {sorted(missing)}')
    if len({t.get('id') for t in tests}) != len(tests):
        errors.append(f'{key}: duplicate test ID')
    for t in tests:
        if not t.get('procedure') or not t.get('expected'):
            errors.append(f'{key}: empty test procedure or expectation')
    if hashlib.sha256(row.get('evaluation_prompt','').encode()).hexdigest() != row.get('evaluation_prompt_sha256'):
        errors.append(f'{key}: evaluation prompt hash mismatch')
    return errors
