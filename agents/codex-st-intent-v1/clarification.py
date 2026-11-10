"""One bounded, deterministic clarification round outside the model workspace."""
from __future__ import annotations

import re

from common import AGENT, ROOT, baseline, canonical, digest

TOPICS = ('initialization', 'request_sampling', 'reset_priority', 'simultaneous_requests',
          'configuration_capture', 'mode_transfer', 'completion_event', 'timer_boundary',
          'output_retention', 'invalid_input', 'numeric_boundary', 'array_bounds',
          'queue_order', 'platform_compatibility', 'other')
MAX_QUESTIONS = 3
MAX_ANSWER_CHARS = 600
NO_ANSWER = 'No answer is available. Continue using the public requirements and state your assumption.'
BANK = ROOT / 'evaluation/clarifications/plc-intent-v1.json'


def validate_questions(questions, view):
    if len(questions) > MAX_QUESTIONS:
        raise ValueError('At most three clarification questions are allowed')
    if len({q['topic'] for q in questions}) != len(questions):
        raise ValueError('Ask at most one question per topic')
    for index, question in enumerate(questions, 1):
        if question['id'] != 'Q' + str(index) or question['topic'] not in TOPICS:
            raise ValueError('Question IDs must be consecutive and topics must be known')
        for key, limit in (('question', 400), ('default_assumption', 300)):
            if not question[key].strip() or len(question[key]) > limit:
                raise ValueError('Invalid question field: ' + key)
        options = question['alternatives']
        if not 2 <= len(options) <= 3 or len(set(options)) != len(options):
            raise ValueError('A question needs two or three distinct alternatives')
        if any(not x.strip() or len(x) > 240 for x in options):
            raise ValueError('Invalid clarification alternative')
        anchor = question['anchor']
        if anchor['source'] not in ('question', 'environment', 'platform'):
            raise ValueError('A question must cite public context')
        if len(anchor['quote'].strip()) < 12 or anchor['quote'] not in view.sources()[anchor['source']]:
            raise ValueError('Question anchor is absent from public context')


def contract_projection(task):
    """Authoritative responder evidence, never passed to the planner or coder."""
    spec = task['formal_specification']
    return {k: spec[k] for k in ('version', 'semantics', 'conventions', 'properties', 'interpretation')}


def load_bank():
    policy = baseline.read_json(AGENT / 'clarification-policy.json')
    if policy['protocol'] != 'single-round-paired-plans-v1' or policy['bank'] != BANK.relative_to(ROOT).as_posix():
        raise ValueError('Unknown clarification policy')
    if policy['max_questions'] != MAX_QUESTIONS or policy['max_answer_characters'] != MAX_ANSWER_CHARS:
        raise ValueError('Clarification budget differs from the frozen policy')
    if policy['bank_sha256'] != baseline.sha256(BANK):
        raise ValueError('Clarification bank changed after the comparison policy was frozen')
    bank = baseline.read_json(BANK)
    if bank['version'] != 'plc-intent-clarifications-v1':
        raise ValueError('Unknown clarification bank version')
    keys = set()
    for entry in bank['entries']:
        key = (entry['task_id'], entry['topic'])
        if key in keys or entry['topic'] not in TOPICS or entry['topic'] == 'other':
            raise ValueError('Duplicate or unsupported answer scope')
        keys.add(key)
        if not 0 < len(entry['answer']) <= MAX_ANSWER_CHARS:
            raise ValueError('Answer exceeds the disclosure budget')
        if not entry['match_terms'] or any(not group or any(not term.strip() for term in group)
                                           for group in entry['match_terms']):
            raise ValueError('Answers require nonempty lexical scope groups')
        if entry['information_class'] != 'selected_contract_clause':
            raise ValueError('Answer provenance must declare selective contract disclosure')
    return bank


def term_present(term, text):
    # Identifier boundaries prevent, for example, Reset from matching ResetCount.
    return re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text, re.IGNORECASE) is not None


def respond(task, questions, policy, bank=None):
    """Return a private routing record and its strictly allowlisted public transcript."""
    if policy not in ('no_answer', 'answered'):
        raise ValueError('Unknown clarification condition')
    # The no-answer branch never opens the bank or reads any task contract.
    entries = []
    if policy == 'answered' and questions:
        bank = load_bank() if bank is None else bank
        entries = [e for e in bank['entries'] if e['task_id'] == task['id']]
        for entry in entries:
            if entry['prompt_sha256'] != task['prompt_sha256'] or entry['contract_sha256'] != digest(canonical(contract_projection(task))):
                raise ValueError('Clarification bank does not match the frozen task contract')
    public, routing = [], []
    for question in questions:
        matches = [entry for entry in entries if entry['topic'] == question['topic'] and
                   all(any(term_present(term, question['question']) for term in group)
                       for group in entry['match_terms'])]
        answered = len(matches) == 1
        answer = matches[0]['answer'] if answered else NO_ANSWER
        public.append(dict(id=question['id'], question=question['question'],
                           status='answered' if answered else 'unavailable', answer=answer))
        routing.append(dict(id=question['id'], topic=question['topic'],
                            disposition='answered' if answered else ('withheld' if policy == 'no_answer' else 'unmatched'),
                            entry_id=matches[0]['id'] if answered else None,
                            answer_sha256=digest(answer), answer_characters=len(answer) if answered else 0))
    return dict(policy=policy, questions_sha256=digest(canonical(questions)), transcript=public,
                routing=routing, answered=sum(r['disposition'] == 'answered' for r in routing),
                answer_characters=sum(r['answer_characters'] for r in routing),
                information_class='selected_natural_language_contract_clauses' if any(r['disposition'] == 'answered' for r in routing) else 'public_context_only')
