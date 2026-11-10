"""Select Siemens SCL notes using only the public question text."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

TIA = Path(__file__).resolve().parent
AGENT = TIA.parent
ROOT = AGENT.parents[1]
AGENT_ID = 'codex-st-compile-v1'


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def select_context(question: str):
    """Select fixed platform notes without task IDs, contracts or candidates."""
    if not isinstance(question, str):
        raise TypeError('Context selection requires the public question text')
    catalog_path = TIA / 'knowledge/cards.json'
    common_path = TIA / 'knowledge/common.md'
    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
    selected = []
    for card in catalog:
        matches = [pattern for pattern in card['patterns'] if re.search(pattern, question, re.I)]
        if matches:
            selected.append(dict(id=card['id'], matches=matches, text=card['text'],
                                 sources=card['sources'], probes=card['probes']))
    content = common_path.read_text(encoding='utf-8')
    for card in selected:
        content += '\n## ' + card['id'].replace('_', ' ').capitalize() + '\n\n' + card['text'] + '\n'
    content += ('\n## Submission check\n\n'
                'Before submitting, check the public interface, SCL external-source syntax, '
                'persistent and temporary declarations, local references, instruction parameter names, '
                'array and string bounds, numeric types, and JSON escaping. '
                'Correct issues within this response. Return only the complete JSON artifact.\n')
    if len(content) > 14000:
        raise ValueError('The fixed context budget was exceeded')
    record = dict(agent=AGENT_ID, platform='tia', selector='public-question-regex-v1',
                  question_sha256=digest(question), context_sha256=digest(content),
                  context_characters=len(content),
                  cards=[{key: value for key, value in card.items() if key != 'text'} for card in selected],
                  files={path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (Path(__file__), common_path, catalog_path)})
    return content, record
